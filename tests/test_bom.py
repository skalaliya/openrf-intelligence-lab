"""The hardware BOM is data with rules: dated, sourced prices and frequency coverage per stage."""

from __future__ import annotations

import csv
import dataclasses
from pathlib import Path

import pytest

from openrf.hardware import bom


@pytest.fixture(scope="module")
def rows() -> list[bom.Row]:
    return bom.load()


def _raw(**over: str) -> dict[str, str]:
    base = {
        "id": "x",
        "item": "Test item",
        "kind": "instrument",
        "stages": "H0",
        "freq_min_hz": "1e6",
        "freq_max_hz": "6e9",
        "qty": "1",
        "supplier": "Supplier",
        "currency": "AUD",
        "unit_price": "10",
        "price_date": "2026-12-19",
        "source_url": "https://example.com/p",
        "spec_source_url": "https://example.com/s",
        "notes": "",
    }
    base.update(over)
    return base


# ---- the committed BOM -------------------------------------------------------------------


def test_every_row_parses_and_ids_are_unique(rows: list[bom.Row]) -> None:
    assert rows, "bom.csv is empty"
    assert len({r.id for r in rows}) == len(rows)


def test_every_price_has_a_date_and_a_source(rows: list[bom.Row]) -> None:
    for r in rows:
        if r.priced:
            assert r.price_date and r.source_url.startswith("https://"), r.id
        else:
            assert r.notes, f"{r.id}: unpriced rows must say why"


def test_every_instrument_covers_its_stage_bands(rows: list[bom.Row]) -> None:
    assert bom.coverage_problems(rows) == []


def test_every_rf_stage_is_measurable_except_declared_gaps(rows: list[bom.Row]) -> None:
    unmeasurable = set(bom.STAGE_BANDS) - bom.measurable_stages(rows)
    assert unmeasurable == set(bom.KNOWN_GAPS), "update KNOWN_GAPS and the doc's Known gaps"


def test_declared_gaps_are_in_the_doc() -> None:
    text = bom.BOM_DOC.read_text(encoding="utf-8")
    bullet = next(line for line in text.splitlines() if line.startswith("- **Tone source"))
    for stage in bom.KNOWN_GAPS:
        assert stage in bullet


def test_only_declared_instruments_lack_a_frequency_range(rows: list[bom.Row]) -> None:
    # A receiver or instrument with a blank range is skipped by the coverage check, so a blank
    # range must be a declared exception rather than a way round the check.
    blank = {r.id for r in rows if r.kind in ("receiver", "instrument") and r.freq_min_hz is None}
    assert blank == set(bom.UNVERIFIED_RANGES)


def test_h2_has_a_receiver_and_a_vna_that_reach_3_ghz(rows: list[bom.Row]) -> None:
    h2 = [r for r in rows if "H2" in r.stages and r.freq_max_hz is not None]
    assert any(r.kind == "receiver" and r.freq_max_hz >= 3e9 for r in h2)  # type: ignore[operator]
    assert any("VNA" in r.item and r.freq_max_hz >= 3e9 for r in h2)  # type: ignore[operator]


def test_rtl_sdr_stays_on_h0_only(rows: list[bom.Row]) -> None:
    rtl = [r for r in rows if "RTL-SDR" in r.item]
    assert rtl and all(r.stages == ("H0",) for r in rtl)


def test_every_receiver_is_documented_as_receive_only(rows: list[bom.Row]) -> None:
    # ADR 0004: every stage is receive-only. Receivers must be RX-only hardware.
    for r in rows:
        if r.kind == "receiver":
            assert "receive-only" in r.notes.lower(), r.id


# ---- the check that would have caught the 2.4 GHz mismatch --------------------------------


def test_coverage_catches_the_rtl_sdr_on_the_2g4_front_end(rows: list[bom.Row]) -> None:
    rtl = next(r for r in rows if "RTL-SDR" in r.item)
    moved = dataclasses.replace(rtl, stages=("H2",))
    problems = bom.coverage_problems([moved])
    assert len(problems) == 1 and "H2 needs 2400–2483.5 MHz" in problems[0]


def test_coverage_catches_a_1g5_vna_on_h1_and_h2() -> None:
    # A NanoVNA-H/H4 measures to about 1.5 GHz (the roadmap's figure).
    vna = bom.parse_row(
        _raw(
            id="nanovna",
            item="VNA to 1.5 GHz",
            freq_min_hz="50e3",
            freq_max_hz="1.5e9",
            stages="H1;H2",
        )
    )
    problems = bom.coverage_problems([vna])
    assert [p.split(" needs")[0][-2:] for p in problems] == ["H1", "H2"]


def test_load_refuses_a_bom_with_a_coverage_gap(tmp_path: Path) -> None:
    p = tmp_path / "bom.csv"
    with p.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=bom.COLUMNS)
        w.writeheader()
        w.writerow(_raw(stages="H2", freq_max_hz="1.766e9"))
    with pytest.raises(bom.BomError, match="frequency coverage"):
        bom.load(p)


# ---- row rules ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("over", "message"),
    [
        ({"kind": "gadget"}, "kind"),
        ({"stages": "H9"}, "stages"),
        ({"stages": ""}, "stages"),
        ({"qty": "0"}, "qty"),
        ({"freq_max_hz": ""}, "both frequency limits"),
        ({"freq_min_hz": "5e9", "freq_max_hz": "1e9"}, "min < max"),
        ({"spec_source_url": ""}, "spec_source_url"),
        ({"unit_price": "-1"}, "positive"),
        ({"currency": "XYZ"}, "no dated rate"),
        ({"source_url": "http://example.com"}, "https source_url"),
        ({"price_date": "Dec 2026"}, "ISO price_date"),
        ({"unit_price": "", "notes": ""}, "say why"),
        ({"item": ""}, "empty item"),
        ({"qty": "two"}, "invalid literal"),
    ],
)
def test_row_rules(over: dict[str, str], message: str) -> None:
    with pytest.raises(bom.BomError, match=message):
        bom.parse_row(_raw(**over))


def test_unpriced_row_with_a_reason_is_allowed_and_left_out_of_totals() -> None:
    r = bom.parse_row(_raw(unit_price="", notes="quote only"))
    priced = bom.parse_row(_raw(id="y", unit_price="25", qty="2"))
    assert bom.totals([r, priced])["everything"] == (50.0, 1)


def test_load_rejects_a_wrong_header_and_duplicates(tmp_path: Path) -> None:
    p = tmp_path / "bom.csv"
    p.write_text("id,item\nx,y\n")
    with pytest.raises(bom.BomError, match="header"):
        bom.load(p)
    with p.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=bom.COLUMNS)
        w.writeheader()
        w.writerow(_raw())
        w.writerow(_raw())
    with pytest.raises(bom.BomError, match="duplicate"):
        bom.load(p)


# ---- totals and the document ----------------------------------------------------------------


def test_totals_groups_nest(rows: list[bom.Row]) -> None:
    t = bom.totals(rows)
    assert 0 < t["starter"][0] <= t["everything"][0]
    assert t["receiver"][0] <= t["everything"][0]
    expected = round(sum(r.line_aud() for r in rows if r.priced), 2)
    assert t["everything"][0] == expected


def test_doc_totals_are_generated_from_the_csv(rows: list[bom.Row]) -> None:
    assert bom.doc_block() == bom.render_block(rows), "run `openrf bom` to regenerate"


def test_update_doc_rewrites_only_the_block(tmp_path: Path, rows: list[bom.Row]) -> None:
    p = tmp_path / "doc.md"
    p.write_text(f"intro\n\n{bom.START}\nstale\n{bom.END}\n\noutro\n")
    assert bom.update_doc(p, rows) is True
    text = p.read_text()
    assert text.startswith("intro\n") and text.endswith("\noutro\n") and "stale" not in text
    assert bom.update_doc(p, rows) is False
    p.write_text("no block")
    with pytest.raises(bom.BomError):
        bom.update_doc(p, rows)
