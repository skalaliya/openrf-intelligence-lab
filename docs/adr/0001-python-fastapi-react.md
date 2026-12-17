# ADR 0001 · Python core with FastAPI, React + TypeScript front end

**Status:** Accepted

## Context

The project spans numerical DSP, data engineering, ML and an interactive UI. I need fast array
maths, a mature ML ecosystem, a way to stream frames to a browser, and a UI that can draw spectra
and waterfalls at interactive rates.

## Decision

- **Python 3.12** for everything numerical: NumPy, SciPy, scikit-learn, pandas, PyArrow.
- **FastAPI** for the API: typed request models (Pydantic), WebSockets built in, OpenAPI docs free.
- **React 19 + TypeScript + Vite** for the lab. Real-time views (spectrum, waterfall, time,
  constellation) use `<canvas>` directly; static charts are hand-written SVG. No charting library.
- **uv** for Python environments and a lock file; **npm** for the web app.

## Consequences

- One language for all science code, and the API is a thin layer over the same functions the
  tests check.
- Writing my own canvas/SVG charts costs time but keeps the bundle small (about 100 kB gzipped)
  and lets the waterfall push one row per frame without re-rendering React.
- Python is not a real-time DSP language. At the sample rates in this project (≤ 2.4 MS/s
  simulated) NumPy keeps up; a wideband live receiver would need GNU Radio, C++ or FPGA
  decimation in front of it (hardware stage H4).
