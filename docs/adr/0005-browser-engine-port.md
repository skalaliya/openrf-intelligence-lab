# ADR 0005 · Port the simulator to TypeScript for a static demo

**Status:** Accepted

## Context

A recruiter or reviewer should be able to open the lab from a link without installing Python.
GitHub Pages only serves static files.

## Decision

Port the parts of the simulator and DSP that the UI needs (signal generation, channel, ADC, FFT,
Welch PSD, measurements, link budget, BER theory, CRC and frames) to TypeScript in
`web/src/engine`. The UI checks `/api/health` at start-up and uses the Python engine when the
backend is there, the browser engine otherwise. The sidebar shows which engine is running.

## Consequences

- Two implementations of the same physics can drift. `scripts/gen_parity_fixtures.py` writes
  reference values from Python and the Vitest suite checks the TypeScript engine against them on
  every CI run.
- The browser engine shows simulated data only. Recorded files and the SoapySDR source need the
  Python backend.
- Experiment results are static JSON exported by `openrf export-web`, so the Research page shows
  exactly the numbers in the reports.
