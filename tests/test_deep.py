"""Tests for the deep-learning experiment (EXP-007). Skipped without PyTorch."""

from __future__ import annotations

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytestmark = pytest.mark.dl

from openrf.ml import deep  # noqa: E402
from openrf.pipeline import features  # noqa: E402
from openrf.sim.signals import generate  # noqa: E402


def _iq(mod: str, n: int = 16_384, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    x = generate(mod, n, 1e6, sps=8, rng=rng).iq
    noise = (rng.standard_normal(n) + 1j * rng.standard_normal(n)) * 0.05
    return (x + noise).astype(np.complex64)


def test_windows_align_with_feature_extraction() -> None:
    iq = _iq("QPSK")
    w = deep.recording_windows(iq, 4096, 2048)
    rows = features.extract(iq, 1e6, 4096, 2048)
    assert w.shape == (len(rows), 2, 4096)
    assert w.dtype == np.float32
    # Each window is scaled to unit RMS power.
    power = (w[:, 0] ** 2 + w[:, 1] ** 2).mean(axis=1)
    np.testing.assert_allclose(power, 1.0, rtol=1e-4)
    # Window i starts where the feature row says it does.
    x, _ = features.clean(iq)
    start = int(rows[3]["start_sample"])
    ref = x[start : start + 4096]
    ref = ref / np.sqrt(np.mean(np.abs(ref) ** 2))
    np.testing.assert_allclose(w[3, 0], ref.real, atol=1e-5)


def test_phase_rotation_preserves_power_and_changes_phase() -> None:
    gen = torch.Generator().manual_seed(1)
    x = torch.from_numpy(deep.recording_windows(_iq("BPSK"))[:4])
    y = deep.rotate_phase(x, gen)
    p = lambda t: (t[:, 0] ** 2 + t[:, 1] ** 2).mean(dim=1)  # noqa: E731
    torch.testing.assert_close(p(y), p(x), rtol=1e-5, atol=1e-5)
    assert not torch.allclose(x, y)


def test_spectrogram_shape_and_standardisation() -> None:
    x = torch.from_numpy(deep.recording_windows(_iq("FSK2"))[:3])
    s = deep.log_spectrogram(x)
    assert s.shape == (3, 1, deep.SPEC_NFFT, (4096 - deep.SPEC_NFFT) // deep.SPEC_HOP + 1)
    torch.testing.assert_close(s.mean(dim=(1, 2, 3)), torch.zeros(3), atol=1e-4, rtol=0)


@pytest.mark.parametrize("name", sorted(deep.MODELS))
def test_models_accept_any_window_length(name: str) -> None:
    model = deep.MODELS[name](7).eval()
    for length in (1024, 4096):
        out = model(torch.zeros(2, 2, length))
        assert out.shape == (2, 7)


def test_iq_resnet_learns_a_separable_toy_problem() -> None:
    """BPSK vs 2-FSK at high SNR must be learnt within a few epochs."""
    threads = torch.get_num_threads()
    torch.set_num_threads(1)  # deterministic kernels for a stable test
    xs, ys = [], []
    for label, mod in enumerate(("BPSK", "FSK2")):
        for seed in range(6):
            w = deep.recording_windows(_iq(mod, 8192, seed), 1024, 512)
            xs.append(w)
            ys.append(np.full(len(w), label, dtype=np.int64))
    x, y = np.concatenate(xs), np.concatenate(ys)
    rng = np.random.default_rng(0)
    idx = rng.permutation(len(x))
    tr, va = idx[: int(0.75 * len(x))], idx[int(0.75 * len(x)) :]
    cfg = deep.TrainConfig(epochs=8, batch_size=16, lr=3e-3, patience=8)
    try:
        res = deep.train(deep.IQResNet(2, width=8), x[tr], y[tr], x[va], y[va], cfg)
    finally:
        torch.set_num_threads(threads)
    assert res.best_val_accuracy >= 0.9
    assert 1 <= res.best_epoch <= len(res.history) <= cfg.epochs
