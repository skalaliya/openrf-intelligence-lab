# OpenRF Intelligence Lab

[![CI](https://github.com/skalaliya/openrf-intelligence-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/skalaliya/openrf-intelligence-lab/actions/workflows/ci.yml)
[![Pages](https://github.com/skalaliya/openrf-intelligence-lab/actions/workflows/pages.yml/badge.svg)](https://skalaliya.github.io/openrf-intelligence-lab/)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)
![TypeScript](https://img.shields.io/badge/TypeScript-React%2019-3178C6)
![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-green)
![Receive only](https://img.shields.io/badge/transmit-none-lightgrey)

**From electromagnetic wave to machine-learning feature, in one open, tested codebase.**

I built this lab to understand the whole radio signal chain properly, not one layer at a time:
field physics, antennas and RF front ends, ADCs and I/Q sampling, DSP, a generic drone ↔
controller link, data engineering, and machine learning experiments that hold up to scrutiny.
Every stage is implemented in software, checked against theory in tests, and visible in an
interactive lab.

**▶ [Open the live lab](https://skalaliya.github.io/openrf-intelligence-lab/)** (runs entirely in
your browser, no install).

![Spectrum analyser page: live spectrum, waterfall and controls, labelled SIMULATED DATA](docs/screenshots/spectrum.png)

> **Honesty note.** Everything you see here runs on **simulated** data, and every screen says so.
> No hardware has been built or measured yet. The hardware programme below is design work, and I
> mark each item's status explicitly so design is never confused with a result.

## What is real today

| Capability | Status |
|---|---|
| Signal, channel, ADC and link simulation | **Software, tested** against closed-form theory |
| DSP library (FFT, PSD, filters, estimators, demodulators) | **Software, tested** |
| SigMF data pipeline → validated Parquet feature store | **Software, tested** |
| ML experiments EXP-001…005 | **Implemented**, on simulated data |
| Interactive lab (Python engine + in-browser engine) | **Implemented**, parity-tested |
| SoapySDR receive adapter | Code exists, **unvalidated** (never run on hardware) |
| Custom LNA front end, I/Q down-converter + ADC | **Designed** on paper; not built |
| Field measurements with real antennas | Not started |
| Any transmit capability | **None, by design** |

## The lab

Eight pages, each tied to code in this repository:

| | |
|---|---|
| ![Signal path](docs/screenshots/overview.png) | ![Drone link](docs/screenshots/link.png) |
| **Signal path.** Wave → antenna → filter/LNA → mixer → ADC → I/Q → DSP → features → ML, with what is real in this release. | **Drone ↔ controller link.** A 10-step walkthrough of a generic bidirectional link: stick input → frame → modulation → path loss → demodulation → CRC, with a live link budget. |
| ![ADC lab](docs/screenshots/adc.png) | ![Research](docs/screenshots/research.png) |
| **ADC & I/Q lab.** Aliasing, quantisation noise and SQNR, why SDRs sample complex I/Q, and what each storage format costs. | **Experiment register.** Five experiments with hypotheses, baselines, grouped splits and confidence intervals, including a negative result. |

Also: a **spectrum analyser** with impairments and blind estimates compared to ground truth, a
**monitoring station** page (RX-only architecture and the hardware abstraction layer), the
**data pipeline**, and the **hardware roadmap**.

## Architecture

```mermaid
flowchart LR
  subgraph HAL["Sample sources"]
    S1["Simulated"]
    S2["SigMF file"]
    S3["SoapySDR · RX only"]
  end
  HAL --> DSP["openrf.dsp<br/>spectrum · PSD · estimators · demod"]
  S1 --> SIGMF["SigMF recordings<br/>data/raw"] --> PIPE["openrf.pipeline<br/>validate · clean · features"] --> PQ["Parquet<br/>data/processed"] --> ML["openrf.ml<br/>EXP-001…005"]
  DSP --> API["FastAPI<br/>REST + WebSocket"] --> UI["React lab"]
  ML --> UI
  TS["TypeScript engine<br/>(parity-tested port)"] -.-> UI
```

- **Python 3.12** core: NumPy, SciPy, scikit-learn, pandas/PyArrow, Pydantic, FastAPI.
- **React 19 + TypeScript + Vite** lab; real-time views on `<canvas>`, charts in hand-written SVG.
- **Two engines.** With the backend running, every number comes from Python over a WebSocket.
  Without it (GitHub Pages), a TypeScript port of the simulator takes over, and CI checks it
  against Python reference values.
- **Provenance everywhere.** Each sample source declares `SIMULATED`, `RECORDED` or `LIVE`; the
  label travels through SigMF metadata, the feature table and the API to a badge on every screen.
  Unknown values fail closed to `SIMULATED`.

More detail: [architecture](docs/architecture.md) and the
[architecture decision records](docs/adr/).

## Experiments

All on the simulated corpus (480 SigMF recordings, 14,880 windows), split **by recording**, with
the model selected on validation and the test set used once. Each report is in
[`experiments/`](experiments/REGISTER.md); its results block is generated by the run.

| ID | Question | Result |
|---|---|---|
| [EXP-001](experiments/EXP-001-modulation-classification/) | Can 14 interpretable I/Q features classify 7 modulation families on unseen recordings? | SVM **85.3 %** (95 % CI 78.9–90.8 %), 86.5 % per recording, vs 67.6 % for an expert decision tree and 11.5 % majority class. My first version failed (27 %) because its features were destroyed by carrier offset; the report explains the fix. |
| [EXP-002](experiments/EXP-002-window-leakage/) | How much does a random window split overstate performance? | Random split **99.6 %** vs grouped **86.2 %**; SNR error understated about 10×. 100 % of test recordings leaked into training. |
| [EXP-003](experiments/EXP-003-snr-estimation/) | Does learned regression beat classical blind SNR estimators? | MAE **0.67 dB** (gradient boosting) vs 3.65 dB (PSD split) and 7.77 dB (M2M4, no better than the mean). |
| [EXP-004](experiments/EXP-004-interference-detection/) | Can an unsupervised model flag interference better than a heuristic? | **No.** Isolation forest ROC-AUC 0.70 vs 0.72 for a spectral-peak count. Reported as a negative result. |
| [EXP-005](experiments/EXP-005-link-validation/) | Does the simulator reproduce communication theory? | BER within 1.8–8.3 % of theory for BPSK/QPSK/16-QAM/FSK; frame error rate follows the predicted cliff (e.g. 0.46 simulated vs 0.48 predicted at 23 km). |

These numbers describe simulated data. They say nothing yet about over-the-air performance;
EXP-006 (the sim-to-real gap) is planned for when the first receiver is validated.

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/) and Node.js 22 (or 20.19+).

```bash
git clone https://github.com/skalaliya/openrf-intelligence-lab.git
cd openrf-intelligence-lab
make install          # uv sync + npm ci
make check            # ruff, mypy --strict, pytest, web typecheck/lint/tests/build
```

Run the lab with the Python engine:

```bash
make serve            # builds the web app, then serves it on http://127.0.0.1:8000
```

Reproduce the data and the experiments (about 2 minutes on a laptop):

```bash
uv run openrf corpus        # 480 simulated SigMF recordings (~120 MB) into data/raw
uv run openrf pipeline      # validate, clean, extract features into data/processed
uv run openrf experiments   # run EXP-001…005 and regenerate the report results
uv run openrf export-web    # copy results into the web app
```

Other commands:

```bash
uv run openrf link --distance 2000 --mod QAM16     # one uplink + downlink frame through the model
uv run openrf simulate --mod FSK2 --snr 10         # write a single SigMF recording
uv run openrf inspect data/raw/rec_0000.sigmf-meta # summarise a recording
```

Working from a shell (sizes, metadata with `jq`, checksums, logs): see the
[Linux workflows guide](docs/guides/linux-workflows.md).

## Testing

- **85 Python tests** check the physics and DSP against theory: SQNR = 6.02N + 1.76 dB, image
  rejection from I/Q imbalance, free-space path loss, BER curves with a binomial tolerance,
  calibrated tone levels, SNR estimators, CRC check values, frame round trips, SigMF round trips,
  validation rules and the API.
- **Parity tests** (Vitest) hold the TypeScript engine to Python reference outputs.
- **CI** runs ruff, `mypy --strict`, pytest with coverage, and the web typecheck, lint, tests and
  build on every push.

## Hardware programme

Receive-only and staged, so each step can be validated before the next one is built.

| Stage | What | Status |
|---|---|---|
| H0 | Commercial SDR through SoapySDR | Adapter code, **unvalidated** |
| H1 | Educational boards: LC filter, attenuator, 50 Ω coupon | Planned |
| H2 | 2.4 GHz filter + LNA front end | **Designed** (noise-figure cascade: 6.0 dB → 3.0 dB) |
| H3 | I/Q down-converter + dual 12-bit ADC | **Designed** (clock-jitter and image-rejection budgets) |
| H4 | FPGA/SoC capture, only if bandwidth needs it | Planned |
| H5 | Field monitoring station | Not started |

Design notes, calculations and test plans: [docs/hardware](docs/hardware/00-overview.md).

## Responsible use

This is a receive-only research and education platform. It contains **no** functionality for
transmitting, jamming, spoofing, intercepting private communications, decoding proprietary or
encrypted drone protocols, or controlling any device, and contributions adding them will not be
accepted. The drone link is a generic teaching model that decodes only the frames it generates
itself. See [docs/safety.md](docs/safety.md) for the details and regulatory notes.

## Repository layout

```
src/openrf/
  sim/        signals, channel, ADC, propagation, drone link model
  dsp/        spectral analysis, filters, measurements, demodulation
  io/         SigMF reader/writer
  hal/        SampleSource interface: simulated, file, SoapySDR (RX only)
  pipeline/   corpus, validation, features
  ml/         experiments
  api/        FastAPI app
web/          React lab + TypeScript engine
experiments/  register, reports, results
docs/         architecture, ADRs, hardware, guides, research, safety
tests/        physics, DSP, link, data and API tests
```

## Roadmap

- **v0.1 (this release):** software vertical slice; simulated data; five experiments.
- **v0.2:** validate the SoapySDR adapter on a commercial SDR (H0); first `RECORDED` corpus;
  EXP-006 sim-to-real gap; recording review checklist.
- **v0.3:** timing recovery and Costas loop; spectrogram CNN vs feature models.
- **v0.4:** H1 and H2 boards fabricated and measured.
- **v1.0:** H3/H4 receiver and a field monitoring station.

## Licence

Code is under the [Apache License 2.0](LICENSE). Generated data and documentation may be reused
under CC BY 4.0, which is also the licence written into each recording's SigMF metadata.

## Contributing

Issues and pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).
