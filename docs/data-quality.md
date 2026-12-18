# Data quality contract

This document is the contract between a recording on disk and the datasets built from it. It
says exactly what `openrf pipeline` checks, what each outcome means, and what cleaning changes.
The code is `src/openrf/pipeline/validate.py` (checks) and `clean()` in
`src/openrf/pipeline/features.py` (cleaning). Two test files hold the code to this document:

- `tests/test_validation_faults.py` writes a SigMF pair, breaks it in one way, and asserts the
  status and exact issue text below. It also fails if a threshold or an issue text in the code is
  missing from this page.
- `tests/test_clean_properties.py` checks the cleaning guarantees with generated inputs
  (`hypothesis`).

## Rules that do not change

1. **Raw files are never modified.** `data/raw` is read only. Validation reads; cleaning works on
   a copy in memory.
2. **Every change is logged.** Each recording gets `data/interim/<id>.validation.json` (the full
   report) and, unless it failed, `data/interim/<id>.cleaning.json` (what cleaning changed).
3. **Every recording that did not pass is listed in one place**: `data/processed/quarantine.json`,
   also served at `/api/quarantine` and shown on the Pipeline page.

## Outcomes

| Status | Meaning | What the pipeline does |
|---|---|---|
| PASS | No issue found. | Used. |
| WARN | Usable, but something is off. | **Kept**, flagged: `validation` is `WARN` in `recordings.parquet`, and the recording is listed in `quarantine.json`. |
| FAIL | Cannot be trusted or cannot be read. | **Excluded from every dataset** and listed in `quarantine.json`. No features, no checksum in the manifest. |

A recording's status is the worst of its issues. WARN issues accumulate; the first FAIL found in
the metadata or the data file stops validation, because later checks would read unreliable data.

## Checks, in order

### 1. Metadata (FAIL, stops validation)

| Fault | Issue text |
|---|---|
| `.sigmf-meta` cannot be opened | `metadata: unreadable (<reason>)` |
| Not UTF-8 | `metadata: not valid UTF-8 text` |
| Not JSON | `metadata: not valid JSON (<parser message>, line <n>)` |
| Not an object, or no `global` object | `metadata: no 'global' object` |
| `core:datatype` not `cf32_le`, `ci16_le` or `cu8` | `metadata: core:datatype: String should match pattern ...` |
| `core:sample_rate` missing, or not greater than 0 | `metadata: core:sample_rate: Field required` / `... Input should be greater than 0` |
| `core:version` missing | `metadata: core:version: Field required` |
| `openrf:provenance` present but not `SIMULATED`, `RECORDED` or `LIVE` | `metadata: openrf:provenance: Input should be ...` |
| An annotation's start or count is not an integer | `metadata: malformed annotations` |

Schema errors share one form, `metadata: <field>: <message>`, joined by `; ` when there are
several, so every problem in a file is reported at once.

### 2. Data file (FAIL, stops validation)

| Fault | Issue text |
|---|---|
| `.sigmf-data` missing | `data file missing` |
| Zero bytes | `empty data file` |
| Size is not a whole number of samples (8 bytes for `cf32_le`, 4 for `ci16_le`, 2 for `cu8`) | `data size <bytes> not a multiple of <n> (<datatype>)` |
| `core:sha512` is present and does not match the data | `data does not match core:sha512 (truncated or modified)` |
| Annotations reach past the last sample | `annotations end at sample <n> but data holds <m> (truncated)` |

A file cut on a sample boundary has a valid size, so the size check alone cannot see it. The
checksum catches any truncation or change when `core:sha512` is present (OpenRF writes it for
every recording); the annotation check catches truncation that cuts into labelled samples when
it is not.

### 3. Samples

| Check | Threshold | Status | Issue text |
|---|---|---|---|
| NaN or infinite samples | any | WARN | `<n> non-finite samples` |
| No finite sample at all | — | FAIL | `no finite samples` |
| Zero power across the finite samples | — | FAIL | `all-zero recording` |
| No power besides DC: every finite sample is the same, to within what float32 resolves (AC power at most about -138 dB of total) | — | FAIL | `no signal besides DC (constant samples)` |
| Clipping: I or Q at or above **0.999** of full scale | more than **0.1%** of samples | WARN | `clipping on <x>% of samples (ADC over-range)` |
| DC component relative to total power | stronger than **-20 dBc** | WARN | `strong DC component (<x> dBc)` |

The clipping and DC checks are measured over the finite samples only and are skipped for a
recording that has already failed one of the three checks above it (a ratio to zero power means
nothing, and a constant recording would only repeat its failure as "strong DC"). Full scale is 1.0 after the datatype is decoded: `ci16_le` is divided by 32768,
and `cu8` is centred on 127.5 and divided by 127.5.

### 4. Provenance

| Check | Status | Issue text |
|---|---|---|
| `openrf:provenance` absent | WARN | `no provenance label; treated as SIMULATED` |

A missing label fails closed: the recording is treated as simulated, because it is always safer
to under-claim than to present synthetic data as a measurement. This never softens a FAIL.

## Cleaning

`clean()` runs on every recording that did not FAIL, before features are extracted. In order:

1. **Non-finite samples are replaced with 0.** Lineage: `replaced_non_finite`, the exact count.
2. **The DC component is removed** (the mean is subtracted). Lineage: `removed_dc_re`,
   `removed_dc_im`.
3. **The signal is scaled to unit mean power.** Lineage: `input_power_db`, the power after DC
   removal and before scaling.

If no power is left after DC removal, there is nothing to scale. This happens when the signal is
empty, silent or constant, or when it varies by less than float32 can resolve around its DC
level: AC power at or below the total power times the square of float32's machine epsilon,
about -138 dB. The signal is then returned as **all zeros** with `degenerate: true` in the
lineage. Without this guard, a constant signal came out of DC removal as a pattern of rounding
errors, and scaling made that pattern look like a unit-power signal.

Guarantees, checked with generated inputs (float32-range values mixed with NaN and infinities):

- the output is always finite and the same length as the input;
- a non-degenerate input comes out with zero mean and unit power;
- a degenerate input comes out as all zeros, flagged;
- cleaning is idempotent: cleaning a cleaned signal changes nothing (to 1e-9);
- the input array is not modified.

## Features from kept recordings

WARN recordings stay in the datasets, so their features have to be usable. Features are computed
per window (4096 samples, hop 2048) on the cleaned signal, except `power_db`, which is measured on
the raw window so absolute level is still available to the models that use it. Two rules keep
every feature value finite and meaningful:

- `power_db` is measured over the window's **finite** samples only, so a NaN or infinite sample
  cannot leak into it.
- A window that **cannot be measured is dropped, never imputed**: one with no power besides its
  own DC (dead air, by the same -138 dB rule as cleaning), or one where any feature comes out
  non-finite. The manifest's `dropped_windows` gives the count per recording, and the pipeline log
  records a `windows_dropped` event. On the current corpus nothing is dropped.

`tests/test_validation_faults.py::test_kept_warn_recordings_give_finite_features` runs a
recording with NaN and infinite samples and one with a window of dead air through the pipeline,
and checks that every feature column is finite and the dropped window is counted.

## Known limits

- **A wrong `core:datatype` can go unnoticed.** cf32 bytes labelled `ci16_le` have a valid size,
  and without `core:sha512` nothing contradicts the label. The samples decode as noise-like
  values and usually pass. A test (`test_known_limit_datatype_mislabel_is_not_detected`) pins
  this so a future fix shows up as a change.
- **Thresholds are set for the simulator**, which injects receiver DC offset and ADC clipping on
  purpose. Real receivers will need them re-checked against measured captures.
- The checksum proves the data matches its metadata, not that the metadata is honest.

## Current corpus

On the 480-recording development corpus: 450 PASS, 30 WARN, 0 FAIL. The 30 warnings are the
receiver faults the simulator injects on purpose: 14 strong DC components and 16 recordings with
clipping. `quarantine.json` lists each one.
