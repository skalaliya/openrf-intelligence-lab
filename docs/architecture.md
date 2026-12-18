# Architecture

OpenRF Intelligence Lab is one connected path from a radio wave to a machine-learning result.
Each layer is a separate Python package with its own tests, and the web lab sits on top of the same
code through a small API.

## System overview

```mermaid
flowchart LR
  subgraph Sources["Sample sources (HAL)"]
    SIM["SimulatedSource<br/>openrf.sim"]
    FILE["SigMFFileSource<br/>recorded captures"]
    SDR["SoapySDRSource<br/>RX only · UNVALIDATED"]
  end
  subgraph Core["Python core (openrf)"]
    DSP["openrf.dsp<br/>FFT · PSD · filters · estimators · demod"]
    IO["openrf.io.sigmf<br/>SigMF read/write"]
    PIPE["openrf.pipeline<br/>validate → clean → features"]
    ML["openrf.ml<br/>EXP-001…010"]
  end
  subgraph Data["data/ (medallion layout)"]
    RAW["raw/<br/>*.sigmf-data + *.sigmf-meta"]
    INT["interim/<br/>validation reports"]
    PROC["processed/<br/>features.parquet + manifest"]
  end
  API["FastAPI<br/>REST + WebSocket"]
  WEB["React lab<br/>(also runs standalone in the browser)"]
  SIM --> IO --> RAW
  FILE --> DSP
  SDR -. future .-> DSP
  RAW --> PIPE --> INT
  PIPE --> PROC --> ML
  ML --> EXPS["experiments/*/results.json<br/>+ generated report blocks"]
  Sources --> API
  DSP --> API --> WEB
  EXPS --> WEB
```

## Where it runs

| Setting | Engine behind the numbers | Backend |
|---|---|---|
| [GitHub Pages](https://skalaliya.github.io/openrf-intelligence-lab/) | TypeScript port of the simulator, in the visitor's browser; CI holds it to Python reference values | None: Pages serves static files only |
| Local, `make serve` | Python, over a WebSocket | FastAPI on `127.0.0.1:8000`, reachable only from the same machine by default |

Experiment results reach both as committed JSON (`openrf export-web` copies them into the web
app). What each setting needs, from a browser to an RTL-SDR, is in the README's
[what you need](../README.md#try-it-what-you-need).

## Packages

| Package | Responsibility | Key ideas |
|---|---|---|
| `openrf.sim` | Signal generation, channel, ADC, propagation, the generic drone link | Unit-power baseband; SNR defined over the full sampling bandwidth; every impairment is a separate, testable function |
| `openrf.dsp` | Spectral analysis, filters, measurements, demodulation | Tone-calibrated dBFS spectrum, density-correct Welch PSD, Candan frequency interpolation, M2M4 and PSD-split SNR, power-law carrier recovery |
| `openrf.io` | SigMF 1.0 reader/writer | `cf32_le` by default, memory-mapped reads, SHA-512 in the metadata, an `openrf:` namespace for provenance and scenario |
| `openrf.hal` | The `SampleSource` interface and its three implementations | Every source declares its provenance (`SIMULATED`, `RECORDED`, `LIVE`) and its validation status |
| `openrf.pipeline` | Corpus generation, validation, cleaning, windowing, features | Raw → interim → processed; labels come from metadata, never from file names |
| `openrf.ml` | Experiments with grouped splits, baselines and bootstrap CIs | Results are written to JSON and into each report's generated block |
| `openrf.hardware` | The hardware bill of materials (`openrf bom`) | Prices are dated and sourced; an instrument must cover the band of each stage it tests |
| `openrf.api` | FastAPI app: health, sources, analysis, link model, WebSocket stream | `transmit_capability: false` is part of the health response |
| `web/` | React + TypeScript lab | Canvas for real-time views, SVG for charts, a TypeScript port of the simulator for the static demo |

## Two engines, one physics

The lab runs in two modes:

- **Python engine.** `openrf serve` starts FastAPI. The UI streams frames over a WebSocket, and
  every number comes from the Python DSP code.
- **Browser engine.** The same UI, published as a static site, falls back to a TypeScript port of
  the simulator and DSP (`web/src/engine`). This makes the demo work on GitHub Pages without a
  server.

Two implementations of the same maths can drift apart. `scripts/gen_parity_fixtures.py` writes
reference outputs from Python (RRC taps, CRC values, link budgets, BER points, spectrum levels)
and `web/src/engine/__tests__/parity.test.ts` checks the TypeScript engine against them in CI.
The engine in use is shown in the sidebar.

## Data provenance

Provenance is a first-class field, not a comment.

```mermaid
flowchart LR
  A["SampleSource.provenance"] --> B["SigMF global<br/>openrf:provenance"]
  B --> C["Validation report"]
  C --> D["features.parquet<br/>provenance column"]
  D --> E["Experiment results"]
  A --> F["WebSocket frame<br/>provenance field"]
  F --> G["UI badge<br/>SIMULATED · RECORDED · LIVE"]
```

`Provenance.parse()` fails closed: an unknown or missing value is treated as `SIMULATED`, so a
synthetic recording can never be shown as a real observation by accident.

## Data layout

```
data/
  raw/         SigMF pairs exactly as captured or simulated (never edited)
  interim/     one validation report per recording (PASS / WARN / FAIL with reasons)
  processed/   features.parquet, recordings.parquet, features_sample.csv, manifest.json
```

`manifest.json` records the window and hop sizes, the validation summary, class counts, the
provenance values present and SHA-256 checksums of the processed files. The data directory is not
committed; it is rebuilt deterministically from the seed with `openrf corpus && openrf pipeline`.

## Request flow for the live analyser

```mermaid
sequenceDiagram
  participant UI as React lab
  participant WS as /ws/stream
  participant SRC as SampleSource
  participant DSP as openrf.dsp
  UI->>WS: {source, config}
  loop up to 15 frames/s (client-set, 1–30)
    WS->>SRC: read(16384)
    SRC-->>WS: complex64 samples + provenance
    WS->>DSP: spectrum, PSD, measurements, constellation
    DSP-->>WS: frame
    WS-->>UI: JSON frame (decimated to 512 bins)
  end
  UI->>WS: new config (slider moved)
```

## Logging

`openrf.logs` writes JSON-lines logs (`ts`, `level`, `logger`, `event` plus structured fields), so a
pipeline run can be read with `jq` and compared between runs.

## Decisions

The reasoning behind these choices is in the [architecture decision records](adr/).
