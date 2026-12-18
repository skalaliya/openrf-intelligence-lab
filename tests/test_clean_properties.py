"""Property-based tests for ``features.clean`` (docs/data-quality.md, "Cleaning").

Samples are drawn from the float32 range, which is what a ``cf32_le`` file can
hold, with NaN and infinities mixed in. The properties:

* output is finite, always;
* output is zero-mean and unit-power whenever the input is non-degenerate;
* degenerate input (empty, silent, constant) comes back as all zeros, flagged;
* cleaning is idempotent: cleaning a cleaned signal changes nothing;
* the lineage counts the replaced samples exactly.
"""

from __future__ import annotations

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from openrf.pipeline.features import DEGENERATE_POWER_RATIO, clean

F32 = st.floats(width=32, allow_nan=False, allow_infinity=False, min_value=-1e6, max_value=1e6)
ANY32 = st.one_of(F32, st.sampled_from([np.nan, np.inf, -np.inf]))


def _iq(elements: st.SearchStrategy[float], min_size: int = 0) -> st.SearchStrategy[np.ndarray]:
    parts = arrays(np.float64, st.tuples(st.integers(min_size, 300), st.just(2)), elements=elements)
    return parts.map(_to_complex)


def _to_complex(a: np.ndarray) -> np.ndarray:
    z = np.empty(a.shape[0], dtype=np.complex128)
    z.real, z.imag = a[:, 0], a[:, 1]
    return z


def _non_degenerate(x: np.ndarray) -> bool:
    ok = np.isfinite(x.real) & np.isfinite(x.imag)
    y = np.where(ok, x, 0)
    if y.size == 0:
        return False
    total = float(np.mean(np.abs(y) ** 2))
    ac = float(np.mean(np.abs(y - np.mean(y)) ** 2))
    return ac > total * DEGENERATE_POWER_RATIO


@settings(max_examples=300, deadline=None)
@given(_iq(ANY32))
def test_output_is_always_finite(x: np.ndarray) -> None:
    y, lineage = clean(x)
    assert y.shape == x.shape
    assert np.all(np.isfinite(y))
    assert np.isfinite(lineage["input_power_db"])


@settings(max_examples=300, deadline=None)
@given(_iq(ANY32, min_size=1))
def test_non_degenerate_output_is_zero_mean_unit_power(x: np.ndarray) -> None:
    y, lineage = clean(x)
    if _non_degenerate(x):
        assert not lineage["degenerate"]
        assert abs(complex(np.mean(y))) < 1e-6
        assert abs(float(np.mean(np.abs(y) ** 2)) - 1.0) < 1e-9
    else:
        assert lineage["degenerate"]
        assert not np.any(y)


@settings(max_examples=300, deadline=None)
@given(_iq(ANY32))
def test_idempotent(x: np.ndarray) -> None:
    once, _ = clean(x)
    twice, lineage = clean(once)
    assert np.allclose(once, twice, rtol=1e-9, atol=1e-9)
    assert lineage["replaced_non_finite"] == 0


@settings(max_examples=200, deadline=None)
@given(_iq(ANY32))
def test_lineage_counts_replaced_samples(x: np.ndarray) -> None:
    _, lineage = clean(x)
    bad = ~(np.isfinite(x.real) & np.isfinite(x.imag))
    assert lineage["replaced_non_finite"] == int(bad.sum())


@given(
    st.complex_numbers(max_magnitude=1e6, allow_nan=False, allow_infinity=False),
    st.integers(1, 500),
)
def test_constant_input_is_degenerate(c: complex, n: int) -> None:
    """The case that motivated the guard: x - mean(x) on a constant leaves an identical
    rounding residue on every sample, which normalising would blow up to unit power."""
    y, lineage = clean(np.full(n, c, dtype=np.complex128))
    assert lineage["degenerate"] and not np.any(y)


def test_empty_input() -> None:
    y, lineage = clean(np.array([], dtype=np.complex128))
    assert y.size == 0 and lineage["degenerate"] and lineage["input_power_db"] == -300.0


def test_input_is_not_modified() -> None:
    x = np.array([np.nan, 1 + 1j, 2 - 1j, 0.5j])
    before = x.copy()
    clean(x)
    assert np.array_equal(x, before, equal_nan=True)
