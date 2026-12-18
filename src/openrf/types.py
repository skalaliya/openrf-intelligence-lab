"""Shared numeric type aliases."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

type ComplexArray = NDArray[np.complex128]
"""Complex baseband samples x[n] = I[n] + jQ[n] (float64 precision in memory)."""

type FloatArray = NDArray[np.float64]
type IntArray = NDArray[np.int64]
type BitArray = NDArray[np.uint8]
