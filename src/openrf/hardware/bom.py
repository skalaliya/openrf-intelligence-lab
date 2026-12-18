"""Bill of materials for hardware stages H0–H5, read from ``docs/hardware/bom.csv``.

The CSV is the single source of truth. This module parses it, checks it, and renders the
totals block in ``docs/hardware/05-bill-of-materials.md`` (``openrf bom`` rewrites the block;
a test fails if the committed block is stale).

The checks encode two rules from the roadmap:

* every price is an estimate tied to a date and a source URL;
* every row that has a frequency range covers the RF band of each stage it is assigned to,
  so an instrument that cannot reach a stage's band cannot be bought for that stage. This is
  the check that catches an RTL-SDR (to about 1.7 GHz) assigned to the 2.4 GHz front end.

Prices in other currencies are converted with the dated RBA rates in ``FX_PER_AUD``.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BOM_CSV = ROOT / "docs" / "hardware" / "bom.csv"
BOM_DOC = ROOT / "docs" / "hardware" / "05-bill-of-materials.md"

STAGES = ("H0", "H1", "H2", "H3", "H4", "H5")
KINDS = ("receiver", "instrument", "accessory", "rf-part", "board", "compute", "station")

# RF band each stage must work in, in Hz. H4 is digital only and has no RF band.
#   H0: work around 433 MHz with a commercial SDR, where the roadmap keeps H0. This is a
#       nominal measurement window, not a statement about any licensing band.
#   H1: the LC filter is at 433 MHz, but the 50-ohm coupon confirms the trace width used on
#       H2, so H1 measurements must also reach the top of the 2.4 GHz band.
#   H2, H3, H5: the 2400-2483.5 MHz band of the front end, the down-converter and the station.
STAGE_BANDS: dict[str, tuple[float, float]] = {
    "H0": (433e6, 435e6),
    "H1": (433e6, 2483.5e6),
    "H2": (2400e6, 2483.5e6),
    "H3": (2400e6, 2483.5e6),
    "H5": (2400e6, 2483.5e6),
}

# Stages for which no receiver or instrument on the BOM has a *verified* range covering the
# band. Declared here so the gap is visible and a test fails when it changes.
KNOWN_GAPS: dict[str, str] = {
    "H3": "the only 2.4 GHz tone source, the ADF4351 board, has no verified frequency range",
}

# Receivers and instruments listed without a frequency range, because none could be read from
# a primary source. They are never evidence that a stage can be measured, and a test fails if
# another one appears without being declared here.
UNVERIFIED_RANGES: dict[str, str] = {
    "adf4351-eval": "lower limit not readable from the manufacturer (tone source for H0, H2, H3)",
    "noise-source": "no part chosen",
}


def measurable_stages(rows: list[Row]) -> set[str]:
    """RF stages with a receiver or instrument whose stated range covers the stage band."""
    out = set()
    for stage, (lo, hi) in STAGE_BANDS.items():
        for r in rows:
            if (
                stage in r.stages
                and r.kind in ("receiver", "instrument")
                and r.freq_min_hz is not None
                and r.freq_max_hz is not None
                and r.freq_min_hz <= lo
                and r.freq_max_hz >= hi
            ):
                out.add(stage)
    return out


# Currency -> (units of the currency per AUD, rate date, source), as the RBA publishes them.
RBA_RATES = "https://www.rba.gov.au/statistics/frequency/exchange-rates.html"
FX_PER_AUD: dict[str, tuple[float, str, str]] = {
    "AUD": (1.0, "", ""),
    "USD": (0.6466, "2026-12-18", RBA_RATES),
    "GBP": (0.5055, "2026-12-18", RBA_RATES),
}

COLUMNS = (
    "id",
    "item",
    "kind",
    "stages",
    "freq_min_hz",
    "freq_max_hz",
    "qty",
    "supplier",
    "currency",
    "unit_price",
    "price_date",
    "source_url",
    "spec_source_url",
    "notes",
)

START = "<!-- BOM:START -->"
END = "<!-- BOM:END -->"


class BomError(ValueError):
    """A row breaks one of the BOM rules."""


@dataclass(frozen=True)
class Row:
    id: str
    item: str
    kind: str
    stages: tuple[str, ...]
    freq_min_hz: float | None
    freq_max_hz: float | None
    qty: int
    supplier: str
    currency: str
    unit_price: float | None
    price_date: str
    source_url: str
    spec_source_url: str
    notes: str

    @property
    def priced(self) -> bool:
        return self.unit_price is not None

    def unit_aud(self) -> float:
        if self.unit_price is None:
            raise BomError(f"{self.id}: no price")
        return self.unit_price / FX_PER_AUD[self.currency][0]

    def line_aud(self) -> float:
        return self.unit_aud() * self.qty


def _opt_float(v: str) -> float | None:
    v = v.strip()
    return float(v) if v else None


def parse_row(raw: dict[str, str]) -> Row:
    rid = raw.get("id", "").strip() or "<no id>"
    missing = [c for c in COLUMNS if c not in raw]
    if missing:
        raise BomError(f"{rid}: missing columns {missing}")
    stages = tuple(s.strip() for s in raw["stages"].split(";") if s.strip())
    try:
        row = Row(
            id=rid,
            item=raw["item"].strip(),
            kind=raw["kind"].strip(),
            stages=stages,
            freq_min_hz=_opt_float(raw["freq_min_hz"]),
            freq_max_hz=_opt_float(raw["freq_max_hz"]),
            qty=int(raw["qty"]),
            supplier=raw["supplier"].strip(),
            currency=raw["currency"].strip(),
            unit_price=_opt_float(raw["unit_price"]),
            price_date=raw["price_date"].strip(),
            source_url=raw["source_url"].strip(),
            spec_source_url=raw["spec_source_url"].strip(),
            notes=raw["notes"].strip(),
        )
    except ValueError as e:
        raise BomError(f"{rid}: {e}") from e
    check_row(row)
    return row


def check_row(row: Row) -> None:
    """Field-level rules; raises :class:`BomError` naming the row."""
    if not row.item:
        raise BomError(f"{row.id}: empty item")
    if row.kind not in KINDS:
        raise BomError(f"{row.id}: kind {row.kind!r} not in {KINDS}")
    if not row.stages or any(s not in STAGES for s in row.stages):
        raise BomError(f"{row.id}: stages {row.stages!r} must be from {STAGES}")
    if row.qty < 1:
        raise BomError(f"{row.id}: qty must be at least 1")
    if (row.freq_min_hz is None) != (row.freq_max_hz is None):
        raise BomError(f"{row.id}: give both frequency limits or neither")
    if row.freq_min_hz is not None and row.freq_max_hz is not None:
        if not 0 <= row.freq_min_hz < row.freq_max_hz:
            raise BomError(f"{row.id}: frequency range must satisfy 0 <= min < max")
        if not row.spec_source_url.startswith("https://"):
            raise BomError(f"{row.id}: a frequency range needs an https spec_source_url")
    if row.priced:
        assert row.unit_price is not None
        if row.unit_price <= 0:
            raise BomError(f"{row.id}: price must be positive")
        if row.currency not in FX_PER_AUD:
            raise BomError(f"{row.id}: no dated rate for currency {row.currency!r}")
        if not row.source_url.startswith("https://"):
            raise BomError(f"{row.id}: a price needs an https source_url")
        try:
            date.fromisoformat(row.price_date)
        except ValueError as e:
            raise BomError(f"{row.id}: a price needs an ISO price_date") from e
    elif not row.notes:
        raise BomError(f"{row.id}: an unpriced row must say why in notes")


def coverage_problems(rows: list[Row]) -> list[str]:
    """Rows whose stated frequency range does not cover an assigned stage's band."""
    problems = []
    for r in rows:
        if r.freq_min_hz is None or r.freq_max_hz is None:
            continue
        for s in r.stages:
            band = STAGE_BANDS.get(s)
            if band is None:
                continue
            lo, hi = band
            if r.freq_min_hz > lo or r.freq_max_hz < hi:
                problems.append(
                    f"{r.id} ({r.item}) covers {_mhz(r.freq_min_hz)}–{_mhz(r.freq_max_hz)} MHz "
                    f"but {s} needs {_mhz(lo)}–{_mhz(hi)} MHz"
                )
    return problems


def load(path: Path = BOM_CSV) -> list[Row]:
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise BomError(f"header must be {','.join(COLUMNS)}")
        rows = [parse_row(r) for r in reader]
    ids = [r.id for r in rows]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise BomError(f"duplicate ids {dupes}")
    problems = coverage_problems(rows)
    if problems:
        raise BomError("frequency coverage: " + "; ".join(problems))
    return rows


# ---- totals -------------------------------------------------------------------------------

TOTALS: tuple[tuple[str, str], ...] = (
    ("starter", "Starter kit: H0 and the test gear"),
    ("receiver", "Receiver H0–H3"),
    ("everything", "Everything, including the H4 FPGA and the H5 station"),
)


def in_total(row: Row, total: str) -> bool:
    if total == "starter":
        return "H0" in row.stages or row.kind == "instrument"
    if total == "receiver":
        return any(s in ("H0", "H1", "H2", "H3") for s in row.stages)
    if total == "everything":
        return True
    raise KeyError(total)


def totals(rows: list[Row]) -> dict[str, tuple[float, int]]:
    """Total AUD of priced rows, and how many rows in the group are unpriced."""
    out = {}
    for key, _ in TOTALS:
        group = [r for r in rows if in_total(r, key)]
        out[key] = (
            round(sum(r.line_aud() for r in group if r.priced), 2),
            sum(1 for r in group if not r.priced),
        )
    return out


def _mhz(hz: float) -> str:
    return f"{hz / 1e6:g}"


def _money(v: float) -> str:
    return f"{v:,.2f}"


def render_block(rows: list[Row]) -> str:
    lines = [START, "", "<!-- Generated from bom.csv by `openrf bom`. Do not edit by hand. -->", ""]
    dates = sorted({r.price_date for r in rows if r.priced})
    when = f"on {dates[0]}" if len(dates) == 1 else f"between {dates[0]} and {dates[-1]}"
    lines.append(
        f"Prices are **estimates** read from supplier pages {when}, in AUD including GST where "
        "the supplier shows it. Nothing on this list has been bought."
        if dates
        else "No prices yet."
    )
    used = sorted({r.currency for r in rows if r.priced} - {"AUD"})
    if used:
        rates = ", ".join(f"{FX_PER_AUD[c][0]:g} {c}" for c in used)
        whens = sorted({FX_PER_AUD[c][1] for c in used})
        lines.append(
            f"Prices in other currencies are converted at the [RBA]({RBA_RATES}) rate per AUD "
            f"of {', '.join(whens)} ({rates}), before shipping and import GST."
        )
    lines += ["", "| Total | AUD | Unpriced items |", "|---|---:|---:|"]
    for key, label in TOTALS:
        aud, unpriced = totals(rows)[key]
        lines.append(f"| {label} | {_money(aud)} | {unpriced} |")
    lines += [
        "",
        "| Stage | Item | Kind | Range (MHz) | Qty | Unit (AUD) | Supplier, date |",
        "|---|---|---|---|---:|---:|---|",
    ]
    for s in STAGES:
        for r in (r for r in rows if r.stages[0] == s):
            rng = (
                f"{_mhz(r.freq_min_hz)}–{_mhz(r.freq_max_hz)}"
                if r.freq_min_hz is not None and r.freq_max_hz is not None
                else "—"
            )
            unit = _money(r.unit_aud()) if r.priced else "not priced"
            src = f"[{r.supplier}]({r.source_url}), {r.price_date}" if r.priced else r.supplier
            stages = ", ".join(r.stages)
            lines.append(f"| {stages} | {r.item} | {r.kind} | {rng} | {r.qty} | {unit} | {src} |")
    lines += ["", END]
    return "\n".join(lines)


def update_doc(path: Path = BOM_DOC, rows: list[Row] | None = None) -> bool:
    """Rewrite the generated block in place. Returns True if the file changed."""
    text = path.read_text(encoding="utf-8")
    block = render_block(rows if rows is not None else load())
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    if not pattern.search(text):
        raise BomError(f"{path.name} has no {START} … {END} block")
    new = pattern.sub(lambda _: block, text)
    if new != text:
        path.write_text(new, encoding="utf-8")
        return True
    return False


def doc_block(path: Path = BOM_DOC) -> str:
    m = re.search(
        re.escape(START) + r".*?" + re.escape(END), path.read_text(encoding="utf-8"), re.S
    )
    if not m:
        raise BomError(f"{path.name} has no generated block")
    return m.group(0)
