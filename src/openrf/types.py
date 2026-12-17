"""Shared numeric type aliases."""

from __future__ import annotations

from typing import TypeAlias

import numpy as np
from numpy.typing import NDArray

ComplexArray: TypeAlias = NDArray[np.complex128]
"""Complex baseband samples x[n] = I[n] + jQ[n] (float64 precision in memory)."""

FloatArray: TypeAlias = NDArray[np.float64]
IntArray: TypeAlias = NDArray[np.int64]
BitArray: TypeAlias = NDArray[np.uint8]
