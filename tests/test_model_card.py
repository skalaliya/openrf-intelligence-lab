"""Every figure in docs/model-card.md must match EXP-010's committed results."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARD = (ROOT / "docs" / "model-card.md").read_text()
R = json.loads((ROOT / "experiments" / "EXP-010-closing-the-gaps" / "results.json").read_text())
ARM = "iq_resnet_shift"


def pct(v: float) -> str:
    return f"{v * 100:.1f} %"


def test_card_names_the_best_model_of_exp010() -> None:
    conf = R["confirmation"]["arms"]
    assert max(conf, key=lambda a: conf[a]["accuracy"]) == ARM
    assert max(R["accuracy"], key=lambda a: R["accuracy"][a]["mean"]) == ARM
    assert CARD.startswith("# Model card: raw-I/Q ResNet with frequency-shift augmentation")


def test_accuracy_figures_match_results() -> None:
    val = R["accuracy"][ARM]
    assert f"**{pct(val['mean'])}** ± {val['std'] * 100:.1f}" in CARD
    assert f"range {val['min'] * 100:.1f} – {val['max'] * 100:.1f} %" in CARD
    c = R["confirmation"]["arms"][ARM]
    lo, hi = c["ci95_recording_bootstrap"]
    assert f"**{pct(c['accuracy'])}** (95 % CI {lo * 100:.1f} – {hi * 100:.1f} %)" in CARD
    svm = R["confirmation"]["arms"]["svm_13"]
    lo, hi = svm["ci95_recording_bootstrap"]
    assert f"{pct(svm['accuracy'])} (95 % CI {lo * 100:.1f} – {hi * 100:.1f} %)" in CARD
    assert R["confirmation"]["corpus"]["recordings"] == 480 and "480" in CARD


def test_recall_and_snr_tables_match_results() -> None:
    rec = R["confirmation"]["arms"][ARM]["recall"]
    row = " | ".join(f"{rec[lab]:.2f}" for lab in R["labels"])
    assert f"| {row} |" in CARD
    snr = R["validation_diagnostics"]["accuracy_by_snr"][ARM]
    assert f"| Accuracy | {' | '.join(pct(b['accuracy']) for b in snr)} |" in CARD


def test_failure_mode_figures_match_the_confusion_matrix() -> None:
    labels = R["labels"]
    cm = R["validation_diagnostics"]["confusion_matrix"][ARM]

    def rate(true: str, pred: str) -> str:
        row = cm[labels.index(true)]
        return pct(row[labels.index(pred)] / sum(row))

    assert f"{rate('BPSK', 'QPSK')} of BPSK validation" in CARD
    assert f"{rate('QPSK', 'QAM16')} of QPSK validation windows are called 16-QAM" in CARD
    assert f"{rate('QPSK', 'BPSK')} are called BPSK" in CARD
    low = R["validation_diagnostics"]["accuracy_by_snr"][ARM][0]
    assert low["hi"] == 0.0 and f"accuracy falls to {pct(low['accuracy'])}" in CARD


def test_training_details_match_results() -> None:
    params = {m["parameters"] for m in R["training"][ARM].values()}
    assert len(params) == 1 and f"{params.pop():,} parameters" in CARD
    cfg = R["train_config"]
    assert f"learning rate {cfg['lr']:g}" in CARD and f"batch size {cfg['batch_size']}" in CARD
    assert f"at most {cfg['epochs']} epochs" in CARD
