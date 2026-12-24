# OpenRF Intelligence Lab

[![CI](https://github.com/skalaliya/openrf-intelligence-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/skalaliya/openrf-intelligence-lab/actions/workflows/ci.yml)
[![Pages](https://github.com/skalaliya/openrf-intelligence-lab/actions/workflows/pages.yml/badge.svg)](https://skalaliya.github.io/openrf-intelligence-lab/)
[![CodeQL](https://github.com/skalaliya/openrf-intelligence-lab/actions/workflows/codeql.yml/badge.svg)](https://github.com/skalaliya/openrf-intelligence-lab/actions/workflows/codeql.yml)
[![Release](https://img.shields.io/github/v/release/skalaliya/openrf-intelligence-lab)](https://github.com/skalaliya/openrf-intelligence-lab/releases/latest)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)
![TypeScript](https://img.shields.io/badge/TypeScript-React%2019-3178C6)
![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-green)
![Receive only](https://img.shields.io/badge/transmit-none-lightgrey)

**From electromagnetic wave to machine-learning feature, in one open, tested codebase.**

Designed and built by **[Sam Kalaliya](#about-the-author)**, AI lead and data engineer, Sydney.

OpenRF follows a radio signal through every stage of the receive chain: field physics, antennas
and RF front ends, ADCs and I/Q sampling, digital signal processing, a generic drone ↔ controller
link, data engineering, and machine-learning experiments built to hold up to scrutiny. Each stage
is implemented in software, checked against closed-form theory in tests, and visible in an
interactive lab.

**▶ [Open the live lab](https://skalaliya.github.io/openrf-intelligence-lab/)**: runs entirely in
your browser, no install.

![Spectrum analyser page: live spectrum, waterfall and controls, labelled SIMULATED DATA](docs/screenshots/spectrum.png)

## At a glance

| | |
|---|---|
| **Scope** | Full receive chain, from wave physics to ML, plus an eight-page interactive lab |
| **Stack** | Python 3.12 (NumPy, SciPy, scikit-learn, PyTorch, pandas/PyArrow, Pydantic, FastAPI) · React 19 + TypeScript + Vite |
| **Data** | 480 SigMF recordings → 14,880 feature windows in a validated Parquet store |
| **Experiments** | Nine studies with hypotheses stated up front, baselines, grouped splits and confidence intervals, including negative results |
| **Quality** | 234 Python and 52 web tests of the physics, DSP, data and models against theory, `mypy --strict`, Python ↔ TypeScript parity tests, CI on every push |
| **Safety** | Receive-only by design; no transmit, jamming or protocol-decoding capability |
| **Try it** | In a browser now, on a laptop in minutes, on a real radio next: [what you need](#try-it-what-you-need) |

### What this project demonstrates

- **RF and signal processing.** Modulation, channel and ADC models; calibrated spectra, Welch PSD,
  filters, blind frequency, bandwidth and SNR estimators, carrier recovery and demodulators, each
  verified against textbook results (SQNR = 6.02N + 1.76 dB, free-space path loss, BER curves).
- **Deep learning.** A raw-I/Q ResNet and a spectrogram CNN in PyTorch, compared with the
  engineered-feature models on the same test windows with a paired bootstrap, and explained
  through their confusion matrices rather than reported as a single score.
- **Rigorous ML evaluation.** Hypotheses stated before each run, trivial and expert baselines,
  splits by recording, selection on validation, test set used once, bootstrap intervals over the
  right unit. EXP-002 measures exactly how much a careless split inflates results.
- **Data engineering.** Deterministic corpus generation, an in-house SigMF reader/writer, schema
  validation, cleaning, feature extraction to Parquet, checksummed manifests and structured logs.
  A written [data contract](docs/data-quality.md) says what every check does, and a quarantine
  report lists every recording that did not pass.
- **Full-stack delivery.** FastAPI REST and WebSocket backend, a React lab with real-time canvas
  views, and a TypeScript port of the simulator so the demo runs on static hosting.
- **Engineering discipline.** Architecture decision records, provenance labels carried from
  source to screen, honest status reporting, and responsible-use boundaries written into the code.

## Try it: what you need

Three ways in, from a minute in a browser to a real radio. Each level adds to the one before.

| Level | What you get | What you need | Time |
|---|---|---|---|
| **1 · Look** | All eight lab pages, live, on simulated signals | A modern web browser. Nothing to install, no account | Under a minute: **[open the lab](https://skalaliya.github.io/openrf-intelligence-lab/)** |
| **2 · Run** | The Python engine behind the lab, the full data pipeline and every experiment, reproduced on your machine | A laptop on macOS or Linux (CI runs on Ubuntu), [uv](https://docs.astral.sh/uv/), Node.js 22 (or 20.19+), and about 2 GB of disk including PyTorch | About 2 min for the data and EXP-001…005; about 30 min for the deep-learning run (EXP-007) on a laptop CPU |
| **3 · Listen** *(next milestone)* | The same pipeline on real over-the-air signals, receive only | An [RTL-SDR Blog V4](docs/hardware/05-bill-of-materials.md) with its dipole kit (about AUD 85, tunes 0.5–1766 MHz) and the SoapySDR driver for it | Not ready yet: the SoapySDR adapter has not been run on hardware |

- **No GPU and no radio needed** for levels 1 and 2. PyTorch runs on the CPU, and everything is
  simulated and labelled as such. The longest job, EXP-010 (five seeds × seven models), takes
  about 2.5 h on Apple silicon.
- **Level 3 never transmits.** The RTL-SDR is receive-only hardware, and OpenRF only opens a
  receive stream. It tops out at 1.766 GHz, below the 2.4 GHz band of the drone-link model; the
  [hardware programme](#hardware-programme) sets out the route there.

## Honest status

Everything in this release runs on **simulated** data, and every screen says so. No hardware has
been built or measured yet. The hardware programme is design work, and each item's status is
marked explicitly so that design is never confused with a result.

| Capability | Status |
|---|---|
| Signal, channel, ADC and link simulation | **Software, tested** against closed-form theory |
| DSP library (FFT, PSD, filters, estimators, demodulators) | **Software, tested** |
| SigMF data pipeline → validated Parquet feature store | **Software, tested** |
| ML experiments EXP-001 to EXP-005, EXP-007 (deep learning), EXP-008 (feature analysis), EXP-009 (clustering) and EXP-010 (fusion, offset invariance) | **Implemented**, on simulated data |
| Interactive lab (Python engine + in-browser engine) | **Implemented**, parity-tested |
| SoapySDR receive adapter | Code exists, **unvalidated** (not yet run on hardware) |
| Custom LNA front end, I/Q down-converter + ADC | **Designed** on paper; not built |
| Field measurements with real antennas | Not started |
| Any transmit capability | **None, by design** |

## The lab

Eight pages, each tied to code in this repository.

| | |
|---|---|
| ![Signal path](docs/screenshots/overview.png) | ![Drone link](docs/screenshots/link.png) |
| **Signal path.** Wave → antenna → filter/LNA → mixer → ADC → I/Q → DSP → features → ML, showing what is real in this release. | **Drone ↔ controller link.** A 10-step walkthrough of a generic bidirectional link: stick input → frame → modulation → path loss → demodulation → CRC, with a live link budget. |
| ![ADC lab](docs/screenshots/adc.png) | ![Research](docs/screenshots/research.png) |
| **ADC & I/Q lab.** Aliasing, quantisation noise and SQNR, why SDRs sample complex I/Q, and what each storage format costs. | **Experiment register.** Nine experiments with hypotheses, baselines, grouped splits and confidence intervals. |

The remaining pages cover a **spectrum analyser** with impairments and blind estimates compared to
ground truth, a **monitoring station** (RX-only architecture and the hardware abstraction layer),
the **data pipeline**, and the **hardware roadmap**.

## Architecture

Everything up to the API is Python and runs on your machine. The lab runs in the browser, and
takes its numbers from whichever engine is available.

```mermaid
flowchart TB
  subgraph PY["Python · runs on your machine"]
    direction LR
    subgraph HAL["Sample sources"]
      direction TB
      S1["Simulated"]
      S2["SigMF file"]
      S3["SoapySDR · RX only<br/>(unvalidated)"]
    end
    SIGMF["SigMF recordings<br/>data/raw"]
    PIPE["openrf.pipeline<br/>validate · clean · features"]
    PQ["Parquet<br/>data/processed"]
    ML["openrf.ml<br/>EXP-001…010"]
    DSP["openrf.dsp<br/>spectrum · PSD · estimators · demod"]
    API["FastAPI · REST + WebSocket<br/>local only: make serve"]
    S1 --> SIGMF --> PIPE --> PQ --> ML
    HAL --> DSP --> API
  end
  subgraph WEB["Browser · GitHub Pages or local"]
    direction LR
    TS["TypeScript engine<br/>parity-tested port · used on GitHub Pages"]
    UI["React lab · 8 pages"]
    TS -.-> UI
  end
  API --> UI
  ML -- "results" --> UI
```

- **Two engines.** With the backend running, every number comes from Python over a WebSocket.
  Without it (GitHub Pages), a TypeScript port of the simulator takes over, and CI holds it to
  Python reference values.
- **Provenance everywhere.** Each sample source declares `SIMULATED`, `RECORDED` or `LIVE`. The
  label travels through SigMF metadata, the feature table and the API to a badge on every screen.
  Unknown values fail closed to `SIMULATED`.
- **Real-time views** are drawn on `<canvas>`; charts are hand-written SVG.

More detail: [architecture](docs/architecture.md) and the
[architecture decision records](docs/adr/).

## Experiments

All run on the simulated corpus (480 SigMF recordings, 14,880 windows), split **by recording**,
with the model selected on validation and the test set used once. Each report lives in
[`experiments/`](experiments/REGISTER.md), and its results block is generated by the run itself.

| ID | Question | Result |
|---|---|---|
| [EXP-001](experiments/EXP-001-modulation-classification/) | Can 14 interpretable I/Q features classify 7 modulation families on unseen recordings? | SVM **85.3 %** (95 % CI 78.9–90.8 %), 86.5 % per recording, vs 67.6 % for an expert decision tree and 11.5 % majority class. The first version scored 27 % because its features were destroyed by carrier offset; the report documents the diagnosis and fix. |
| [EXP-002](experiments/EXP-002-window-leakage/) | How much does a random window split overstate performance? | Random split **99.6 %** vs grouped **86.2 %**; SNR error understated about 10×. Every test recording leaked into training. |
| [EXP-003](experiments/EXP-003-snr-estimation/) | Does learned regression beat classical blind SNR estimators? | MAE **0.67 dB** (gradient boosting) vs 3.65 dB (PSD split) and 7.77 dB (M2M4, no better than the mean). |
| [EXP-004](experiments/EXP-004-interference-detection/) | Can an unsupervised model flag interference better than a heuristic? | **No.** Isolation forest ROC-AUC 0.70 vs 0.72 for a spectral-peak count. Reported as a negative result. |
| [EXP-005](experiments/EXP-005-link-validation/) | Does the simulator reproduce communication theory? | BER within 1.8–8.3 % of theory for BPSK, QPSK, 16-QAM and FSK; frame error rate follows the predicted cliff (0.46 simulated vs 0.48 predicted at 23 km). |
| [EXP-007](experiments/EXP-007-deep-learning/) | Do CNNs that learn their own features beat the engineered ones? | Spectrogram CNN **91.1 %** (92.7 % per recording) vs 85.3 % for the SVM; +5.7 points, 95 % CI −0.6 to +12.9, so promising but not yet significant. Its errors are almost all QPSK ↔ 16-QAM, which a magnitude spectrogram cannot separate. A raw-I/Q ResNet did **worse** (75.4 %), most likely because it never learned invariance to carrier offset. |
| [EXP-008](experiments/EXP-008-feature-analysis/) | Which features carry the signal, and does received power make the classifier fragile? | Received power (`power_db`) buys **no accuracy** and costs robustness. On a confirmation corpus scored once, the SVM scores 88.7 % without it vs 88.4 % with it (not significant), but a ±20 dB receiver gain change drops the 14-feature model to **36–43 %** while the 13-feature model does not move. The 2.2-point gain seen on validation did not replicate. PCA does not help. |
| [EXP-009](experiments/EXP-009-unsupervised-structure/) | Without labels, does the feature space organise by modulation or by something else? | For k-means, by **SNR first**: its clusters agree with SNR bin at ARI 0.31 and with modulation at 0.17 on validation (random: 0), and 0.25 vs 0.18 on the confirmation corpus. A Gaussian mixture's weaker lean reversed on that corpus, so the pattern depends on the method. Below 5 dB most windows of every modulation share two noise-dominated clusters; above it, clusters become modulation-specific. Interference barely shapes them. Clustering is not used as a classifier. |
| [EXP-010](experiments/EXP-010-closing-the-gaps/) | Does EXP-007's spectrogram gain hold over five seeds, can cumulants fix QPSK / 16-QAM, and does offset invariance rescue raw I/Q? | On the confirmation corpus the spectrogram CNN is **6.5 points worse** than the SVM (CI −9.4 to −3.6), reversing EXP-007. Fusion with `c20`/`c40`/`c42` adds 5.5 points but does not fix QPSK / 16-QAM. A raw-I/Q ResNet trained with **frequency-shift augmentation reaches 94.6 %**, the best model in the lab. |

The best model, the frequency-shift-augmented raw-I/Q ResNet, has a [model card](docs/model-card.md):
its data, intended use, receive-only boundary and known failure modes, each figure tested against
the committed results.

These figures describe simulated data and make no claim about over-the-air performance. EXP-006,
the sim-to-real gap, is planned for once the first receiver is validated.

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/) and Node.js 22 (or 20.19+). See
[what you need](#try-it-what-you-need) for disk, time and hardware.

```bash
git clone https://github.com/skalaliya/openrf-intelligence-lab.git
cd openrf-intelligence-lab
make install          # uv sync + npm ci
make check            # ruff, mypy --strict, pytest, web typecheck/lint/tests/build
make e2e              # CLI chain in a temp dir, then Playwright on the static build and live API
```

Run the lab with the Python engine:

```bash
make serve            # builds the web app, then serves it on http://127.0.0.1:8000
```

Reproduce the data and every experiment (about 2 minutes on a laptop):

```bash
uv run openrf corpus        # 480 simulated SigMF recordings (~120 MB) into data/raw
uv run openrf pipeline      # validate, clean, extract features into data/processed
uv run openrf experiments   # run EXP-001…005 and regenerate the report results
uv run openrf export-web    # copy results into the web app
```

The deep-learning experiment needs PyTorch (CPU wheels) and takes about 30 minutes on a laptop:

```bash
uv sync --group dl
uv run openrf experiments --only EXP-007
```

The feature analysis (about 5 minutes) is decided on validation and scored once on a separate
confirmation corpus. That score is recorded in the report. Re-running the first command keeps
it, and `--confirm` refuses to score the same corpus twice:

```bash
uv run openrf experiments --only EXP-008             # freezes a decision on validation
make confirm                                         # generate the confirmation corpus
uv run openrf experiments --only EXP-008 --confirm   # once only; already done for this repo
uv run openrf experiments --only EXP-009             # clustering (~4 min); --confirm likewise once
uv run openrf experiments --only EXP-010             # 5 seeds x 7 models (~2.5 h on Apple MPS); --confirm once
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
  calibrated tone levels, SNR estimators, CRC check values, frame and SigMF round trips,
  validation rules and the API.
- **6 model tests** check that the network inputs line up window for window with the feature
  pipeline, that phase augmentation preserves power, and that the CNN learns a toy problem.
- **12 evaluation tests** check the recording-level and paired bootstraps, multi-seed summaries,
  that the confirmation corpus shares no samples with the main one and is never overwritten, and
  that every experiment appears in the test-use ledger.
- **10 feature-analysis tests** check that a receiver gain change moves only `power_db` (by
  re-extracting scaled I/Q), that EXP-008's development splits never touch test recordings, that
  its decision rules do what they say, and that the confirmation corpus is scored once, even if
  the development step is re-run.
- **9 clustering tests** check the ARI, NMI and purity scores on data with a known answer (two
  blobs, random clusters), that k is chosen without labels, and EXP-009's one-shot confirmation.
- **10 EXP-010 tests** check that the carrier-offset estimator recovers QPSK offsets, including
  ones that alias past Nyquist, that a checkpoint whose hash does not match is refused, that
  learning-curve subsets are nested and early-stopping splits are grouped by recording, and the
  one-shot confirmation from saved checkpoints.
- **48 data-quality tests** break a recording in each way the [data contract](docs/data-quality.md)
  lists (truncated, empty, wrong size, all zeros, NaN, clipping, DC, wrong datatype, missing
  sample rate or provenance, bad checksum) and assert the exact status and issue text. Property
  tests (`hypothesis`) check that cleaning is finite, zero-mean, unit-power and idempotent. A
  test fails if the document and the code disagree, and recordings that are kept with a warning
  are run through the pipeline to check that every feature value is finite. The validator and the cleaner are at 100 %
  line and branch coverage.
- **13 end-to-end tests** run corpus → pipeline → experiments → export through the real CLI in a
  temporary directory, check the manifest's checksums against the raw files and every result
  against a [shared JSON schema](schemas/experiments.schema.json), and run the chain twice:
  outputs must be identical apart from timing fields.
- **56 browser tests** (Playwright) open every page against the static build and against
  `openrf serve` serving the chain's output, check the REST endpoints, the WebSocket stream and
  the SIMULATED badge, and fail on any console error.
- **Parity tests** (Vitest) hold the TypeScript engine to Python reference outputs.
- **CI** runs ruff, `mypy --strict`, pytest with a coverage floor, the web typecheck, lint,
  tests and build, and the browser end-to-end job on every push. Breaking any stage, from corpus
  generation to a rendered page, fails it.

## Hardware programme

Receive-only and staged, so each step is validated before the next one is built.

| Stage | What | Status |
|---|---|---|
| H0 | Commercial SDR through SoapySDR | Adapter code, **unvalidated** |
| H1 | Educational boards: LC filter, attenuator, 50 Ω coupon | Planned |
| H2 | 2.4 GHz filter + LNA front end | **Designed** (noise-figure cascade: 6.0 dB → 3.0 dB) |
| H3 | I/Q down-converter + dual 12-bit ADC | **Designed** (clock-jitter and image-rejection budgets) |
| H4 | FPGA/SoC capture, only if bandwidth requires it | Planned |
| H5 | Field monitoring station | Not started |

Design notes, calculations and test plans: [docs/hardware](docs/hardware/00-overview.md). A dated
[bill of materials](docs/hardware/05-bill-of-materials.md) prices every stage in AUD (estimates;
nothing bought yet) and checks that each instrument reaches the band of the stage it tests.

## Roadmap

- **v0.1:** software vertical slice; simulated data; five experiments.
- **v0.2.0, "Evidence":** EXP-007 deep learning (done), a confirmation corpus
  (done), feature ablation and PCA (EXP-008, done), clustering (EXP-009, done), a fused CNN + cumulant model
  and offset-invariant CNNs (EXP-010, done), a tested data-quality contract, end-to-end CI and a dated hardware bill of
  materials, a [model card](docs/model-card.md) and `CITATION.cff` (all done). Full plan:
  [docs/roadmap.md](docs/roadmap.md).
- **v0.3:** validate the SoapySDR adapter on a commercial SDR (H0); first `RECORDED` corpus;
  EXP-006 sim-to-real gap; recording review checklist.
- **v0.4:** timing recovery and Costas loop; open-set detection of unknown emitters.
- **v0.5:** H1 and H2 boards fabricated and measured.
- **v1.0:** H3/H4 receiver and a field monitoring station.

## Responsible use

This is a receive-only research and education platform. It contains **no** functionality for
transmitting, jamming, spoofing, intercepting private communications, decoding proprietary or
encrypted drone protocols, or controlling any device, and contributions adding them will not be
accepted. The drone link is a generic teaching model that decodes only the frames it generates
itself. See [docs/safety.md](docs/safety.md) for details and regulatory notes.

## Repository layout

```
src/openrf/
  sim/        signals, channel, ADC, propagation, drone link model
  dsp/        spectral analysis, filters, measurements, demodulation
  io/         SigMF reader/writer
  hal/        SampleSource interface: simulated, file, SoapySDR (RX only)
  pipeline/   corpus, validation, features
  ml/         experiments (scikit-learn) and deep.py (PyTorch CNNs)
  api/        FastAPI app
web/          React lab + TypeScript engine
experiments/  register, reports, results
docs/         architecture, ADRs, hardware, guides, research, safety
tests/        physics, DSP, link, data and API tests
```

## About the author

**Sam Kalaliya**: AI lead and data engineer based in Sydney, Australia, with 8+ years across
AI/data engineering and industrial field operations. I build production AI systems and the data
platforms beneath them. OpenRF is my independent research project to master the full radio
signal chain, from physics to machine learning, with the same standards of testing and
evaluation I apply in production work.

- LinkedIn: [linkedin.com/in/samkalaliya](https://linkedin.com/in/samkalaliya)
- GitHub: [@skalaliya](https://github.com/skalaliya)
- Email: skalaliya@gmail.com

I welcome conversations with recruiters, researchers and potential collaborators in RF, signal
processing, data engineering and applied machine learning.

## Licence

Code is released under the [Apache License 2.0](LICENSE). Generated data and documentation may be
reused under CC BY 4.0, which is also the licence written into each recording's SigMF metadata.

© 2026 Sam Kalaliya.

## Contributing

Issues and pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).
