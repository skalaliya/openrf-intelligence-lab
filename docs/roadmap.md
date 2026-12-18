# Roadmap · v0.2 "Evidence"

**Status:** plan, written 2026-12-18. Nothing below is implemented unless it says so.

v0.1 built the receive chain and five experiments. v0.2 has one theme: **every claim in this
repository is reproducible from a command, checked by a test, and safe from the mistakes the
experiments themselves warn about.** Several results already exist only as one-off analyses
(PCA, k-means, a feature ablation, hardware pricing). This plan turns each of them into a
registered experiment or a versioned document, and adds the end-to-end testing that proves the
whole pipeline still runs.

## Where things stand

| Item | State today | Gap |
|---|---|---|
| EXP-007 deep learning (raw-I/Q ResNet 75.4 %, spectrogram CNN 91.1 %, SVM 85.3 %) | Merged in #3 | Phase 0: stale references, `dl` test marker, Research page |
| Data validation (FAIL: bad metadata schema, missing or mis-sized data file, all-zero data; WARN: non-finite, clipping > 0.1 %, DC > −20 dBc, no provenance) | On `main`, `pipeline/validate.py` | No fault-injection tests, no written data contract; counts reach the manifest but failed recordings are not listed in one place |
| Cleaning (non-finite → 0, DC removal, power normalisation, raw files untouched) | On `main`, `pipeline/features.py:clean` | Not documented as a contract |
| PCA, k-means | One-off analysis, **not in the repo** | Needs a hypothesis, code, tests and a report. PCA: done in EXP-008 (phase 2); k-means and GMM: done in EXP-009 (phase 3) |
| "Drop `power_db` lifts the SVM to 88.6 %" | One-off analysis, **measured on the test split** | Re-run properly as EXP-008 (phase 2): no accuracy gain on the confirmation corpus, but `power_db` makes the model fragile to receiver gain |
| Hardware cost in AUD | One-off estimate, **not in the repo** | Needs a dated bill of materials with sources |
| End-to-end test (corpus → pipeline → experiments → web) | Not present | Unit tests only; nothing runs the full chain in CI |

## Ground rule: the test split is nearly spent

The same 96 test recordings have now scored EXP-001, EXP-007 and the informal `power_db`
ablation. Every further look leaks a little selection into the test set (register rule 3). From
v0.2 on:

1. **Decisions use validation only.** Feature selection, PCA dimension, cluster count and model
   choice are picked on the validation split.
2. **A fresh confirmation corpus** (`make confirm`: same generator, seed 2026, new recordings)
   is generated once and scored once per experiment, after the decision is frozen. The original
   test split stays for comparability with v0.1 numbers.
3. **A test-use ledger** in `experiments/REGISTER.md` records which experiment touched which split
   and when.
4. **Seed variance.** Any claimed difference between models is reported over five seeds, with a
   paired bootstrap over recordings.

## Phases

Each phase lists the files it touches, what "done" means, and what it depends on. Phases 2, 3
and 5 are independent of each other once phase 1 has landed.

### Phase 0 · Land EXP-007 (depends on: nothing)

- Merge PR #3. **Done.**
- Fix stale counts: `README.md` ("five studies"), `Makefile` (`experiments` help text says
  EXP-001..005), `REGISTER.md` reproduce block.
- Mark the deep-learning tests with a `dl` pytest marker so a contributor without PyTorch can
  still run `pytest -m "not dl"`; CI keeps running everything.
- Add EXP-007 to the lab's Research page (`web/public/data/experiments.json` via `export-web`).

**Done when:** `main` is green, the README table lists EXP-007, and the Research page shows it.

### Phase 1 · Evaluation infrastructure (depends on: phase 0)

- `make confirm` (`openrf confirm-corpus`): seed 2026, recording IDs `conf_*`, written to
  `data/confirm` and processed; it refuses to overwrite an existing confirmation corpus.
- `src/openrf/ml/common.py`: `confirm_split()` loader, `paired_bootstrap()` (promote
  `_recording_bootstrap` from `deep.py`), `multi_seed()` runner returning mean, standard deviation and per-seed rows.
- Test-use ledger table in `REGISTER.md`.
- Tests: the confirmation corpus shares no recording IDs with the original; `paired_bootstrap`
  returns an interval containing zero for identical predictions; `multi_seed` is deterministic.

**Done when:** any experiment can report "validation / original test / confirmation" with one
flag. **Done** in the phase 1 pull request: `make confirm`, `openrf.ml.common`
(`recording_bootstrap`, `paired_bootstrap`, `multi_seed`, `load_confirmation`) and the ledger in
`experiments/REGISTER.md`.

### Phase 2 · EXP-008 Feature analysis: ablation, importance and PCA (depends on: phase 1)

**Question.** Which of the 14 features carry the modulation signal, and does any of them act as
a shortcut that will not survive a real receiver?

**Hypotheses, stated before the run.**

1. `power_db` is a shortcut. Absolute received power depends on distance and receiver gain, not
   on modulation; removing it will not hurt, and may help, on validation.
2. PCA will not help. With 14 standardised, mostly non-redundant features and an RBF SVM, any
   projection below 14 components loses information the kernel was already using.

**Method.**

- Drop-one-feature and permutation importance for the SVM, on validation, five seeds.
- PCA sweep k = 2…14 (standardise → PCA → SVM), selected on validation; explained-variance curve.
- **Shortcut stress test:** re-score every variant on a copy of the validation windows with the
  received power shifted by ±3 dB (inside the training range) and ±10 dB, ±20 dB (outside it): a
  gain change, which a real receiver will see. Repeat once on the confirmation corpus. (Planned
  first on the main test windows; moved to validation, because the test split is nearly spent.) A model that
  leans on `power_db` should degrade; one without it should not. This is the experiment's
  strongest evidence, because it does not depend on a small accuracy difference.
- Freeze the chosen feature set on validation, then score once on the confirmation corpus.

**Files:** `src/openrf/ml/analysis.py` (`exp008_feature_analysis`), `experiments/EXP-008-feature-analysis/`,
`tests/test_analysis.py`, a gain-shift helper in `pipeline/features.py`.

**Done when:** the report has the generated results block, the decision on `power_db` is backed
by validation and the gain-shift test, and the confirmation-corpus number is reported whatever
it is. If PCA loses, it is written up as a negative result, as EXP-004 was.

**Done** in the phase 2 pull request. The main test split was not used. On validation,
dropping `power_db` raises mean accuracy from 84.3 % to 86.6 % over five re-splits (it helps in
three of them), so rule R1 drops it. The gain-shift test is the stronger evidence: the 14-feature
model falls to 35–42 % at ±20 dB, and the 13-feature model does not move. On the confirmation
corpus, scored once, the robustness result reproduces (36–43 % at ±20 dB), but the accuracy gain
does not: 88.7 % vs 88.4 %, not significant. PCA does not help, as hypothesis 2 predicted. Report:
[EXP-008](../experiments/EXP-008-feature-analysis/).

### Phase 3 · EXP-009 Unsupervised structure: what do clusters find? (depends on: phase 1)

**Question.** Without labels, does the feature space organise itself by modulation, or by
something else?

**Hypothesis.** k-means groups windows by SNR rather than by modulation, so cluster purity
against SNR bin will beat purity against modulation.

**Method.** Standardise → k-means and a Gaussian mixture, k = 2…14, chosen by silhouette and BIC
on training data. Report adjusted Rand index and normalised mutual information against
**modulation**, **SNR bin** and **interference flag**, each next to a random-assignment
baseline. A 2-D PCA projection coloured three ways goes in the report as a figure.

**Why it matters.** It sets up the real use of clustering in this project: flagging transmitters
that match no known class once recorded data exists (open-set detection, after EXP-006).

**Files:** `src/openrf/ml/clustering.py` (`exp009_clustering`, `exp009_confirm`; a module of its
own rather than `analysis.py`), `experiments/EXP-009-unsupervised-structure/`, tests that ARI/NMI
behave on a synthetic two-blob dataset.

**Done when:** the hypothesis is answered with ARI/NMI plus baselines, and the report states
plainly that clustering is not a classifier here.

**Done** in the phase 3 pull request. Clusters were fitted on the EXP-008 feature set over five
re-splits, without the main test split, and judged on chance-corrected ARI and NMI rather than
purity, which favours labellings with fewer classes. On validation the hypothesis is supported:
k-means agrees with SNR bin at ARI 0.31 against 0.17 for modulation, and below 5 dB most windows
of every modulation share two noise-dominated clusters. On the confirmation corpus the k-means
result holds (0.25 against 0.18), but the Gaussian mixture's narrow lean reverses. Report:
[EXP-009](../experiments/EXP-009-unsupervised-structure/).

### Phase 4 · EXP-010 Closing the EXP-007 gaps (depends on: phases 1 and 2)

1. **Fusion model.** Spectrogram CNN pooled features concatenated with the cumulants `c20`,
   `c40` and `c42` (the features built to separate QPSK from 16-QAM). Hypothesis: QPSK/16-QAM
   recall rises above 0.8 without losing the other classes.
2. **Raw I/Q with offset invariance.** Coarse CFO correction (4th-power spectral line) before the
   ResNet, and separately frequency-shift augmentation. Re-tests EXP-007 hypothesis 1.
3. **Five seeds and a learning curve** over 25 / 50 / 100 % of training recordings for SVM,
   spectrogram CNN and fusion.

**Done when:** the +5.7-point spectrogram gain is either confirmed with an interval clear of zero
or reported as not significant, on five seeds and the confirmation corpus.

**Done** in the phase 4 pull request, and the answer is the opposite of the EXP-007 reading. Seven
models were trained on five re-splits on Apple MPS. Each seed's checkpoints were hashed and frozen,
then scored once on the confirmation corpus.
- The spectrogram CNN is **6.5 points worse** than the 13-feature SVM (CI −9.4 to −3.6).
- Fusion adds 5.5 points over the CNN, but QPSK / 16-QAM recall stays at 0.58 / 0.66, so the
  0.8 target is not met.
- Frequency-shift augmentation lifts the raw-I/Q ResNet from 73 % to **94.6 %**, the best model in
  the lab, which supports EXP-007 hypothesis 1.

Report: [EXP-010](../experiments/EXP-010-closing-the-gaps/).

### Phase 5 · Data quality as a tested contract (depends on: nothing)

- `docs/data-quality.md`: every check, its threshold, FAIL vs WARN, and exactly what cleaning
  changes. Raw files are never modified; every change is logged.
- `tests/test_validation_faults.py`: a fault-injection suite. For each fault (truncated file, size
  not a multiple of the sample size, empty file, all zeros, NaN/Inf samples, 1 % clipping, strong
  DC, wrong datatype, missing sample rate, missing provenance) write a SigMF pair, validate it,
  and assert the exact status and issue text.
- Property-based tests (`hypothesis`) for `clean()`: output is finite, zero-mean, unit power, and
  idempotent.
- The pipeline already writes per-recording validation JSON and puts status counts in the
  manifest. Add a single `quarantine.json` listing every FAIL and WARN with its issues, and show
  it on the Pipeline page.

**Done when:** every validation branch in `validate.py` is covered by a test (coverage report
shows it) and the data contract document matches the code.

**Done** in the phase 5 pull request. `validate.py` and `clean()` are at 100 % line and branch
coverage, and a test fails if `docs/data-quality.md` omits a threshold or an issue text. Writing
the faults found real gaps, now fixed: a file cut on a sample boundary passed validation, metadata
that was JSON but not an object crashed it, all-zero recordings got a spurious DC warning, and
`clean()` turned a constant signal's rounding error into a unit-power signal, and recordings kept
with a warning could put NaN or meaningless values into the feature table. On the real corpus the
features are byte-identical before and after.

### Phase 6 · End-to-end testing (depends on: phase 0; extend as phases land)

Three layers, all in CI.

| Layer | What runs | Where |
|---|---|---|
| Pipeline E2E | `openrf corpus` with a tiny config (≈ 20 recordings) → `pipeline` → `experiments --fast` → `export-web`; assert manifest checksums, a non-empty feature table, every `results.json` valid against a schema | `tests/test_e2e.py`, marker `e2e` |
| Determinism | Run the tiny chain twice with the same seed; `results.json` files must be byte-identical apart from timing fields | same file |
| API + browser | Start `openrf serve`, hit REST endpoints and the WebSocket; then Playwright opens every lab page against both the static build and the live backend, checks the provenance badge says SIMULATED, and fails on console errors | `web/e2e/`, new CI job |

Also: a JSON schema for `web/public/data/experiments.json` shared by the Python exporter test
and the web test, and a coverage floor in CI set at the current level so it can only rise.

**Done when:** a pull request that breaks any stage from corpus generation to a rendered page
fails CI.

**Done** in the phase 6 pull request. Each stage was broken on purpose and the tests went red:
a wrong checksum written by the corpus generator and a NaN feature in the pipeline both stop
the chain (`tests/test_e2e.py`); an exporter that drops EXP-005 fails the schema check; a runtime
error on the Research page and a missing summary on the Pipeline page fail the Playwright
tests on both targets. Building the tests found three real problems, now fixed: a bare `NaN`
in `results.json`, run-to-run drift in random-forest predictions, and `vite preview` proxying to
whatever was running on port 8000. The CI coverage floor is 83 %, set from the Linux run that
added it (83.99 %).

### Phase 7 · Hardware bill of materials (depends on: nothing)

- `docs/hardware/05-bill-of-materials.md` and a machine-readable `docs/hardware/bom.csv`
  (item, stage H0–H5, frequency range, supplier, AUD price, price date, source URL).
- Prices are **estimates as of their date**, marked as such, with three totals: starter kit
  (H0 plus test gear), receiver H0–H3, and everything including FPGA and the outdoor station.
- **Frequency coverage check.** The notes put the H2 front end at 2.4 GHz. An RTL-SDR tunes to
  about 1.7 GHz and a NanoVNA-H/H4 measures to about 1.5 GHz, so neither can test that board.
  The BOM names a receiver and a VNA that reach at least 3 GHz (e.g. ADALM-Pluto, LiteVNA), and
  keeps the RTL-SDR for H0 work at 433 MHz. `docs/hardware/00-overview.md` and `02-front-end.md`
  are updated to say which instrument tests which stage.
- `tests/test_bom.py`: every row parses, every price has a date and source, and every
  instrument's frequency range covers the band of the stage it is assigned to.

**Done when:** the BOM totals are generated from the CSV, and the coverage test would have caught
the 2.4 GHz mismatch.

**Done** in the phase 7 pull request. `bom.csv` has 23 rows priced from supplier pages on
2026-12-19, with USD and GBP converted at the RBA rate of 2026-12-18. The generated totals are about
AUD 1,440 for the starter kit, 2,470 for the H0–H3 receiver and 3,980 for everything, with the
noise source and PCB fabrication left unpriced rather than guessed. The 2.4 GHz receiver is the
RigExpert Fobos SDR, not the ADALM-Pluto suggested above, because the Pluto can transmit and ADR
0004 keeps every stage receive-only. Checking coverage found one more gap than expected: no
instrument with a verified range can supply H3's 2.4 GHz test tone, because the synthesiser (also
the tone source for H0 and H2) has no range readable from the manufacturer. It is declared in
`KNOWN_GAPS` and `UNVERIFIED_RANGES` rather than assumed. The totals cover headline parts only, so
they are a floor.

### Phase 8 · Presentation and release (depends on: the phases it reports)

- Research page: EXP-007 to EXP-010 with confusion matrices and the SNR curves.
- A model card for the selected classifier (data, intended use, receive-only boundary, known
  failure modes such as QPSK vs 16-QAM).
- `CITATION.cff`, a `pre-commit` config mirroring `make lint`, and CodeQL for Python and
  TypeScript. (CodeQL is done: added to `main` alongside phase 1.)
- Release v0.2.0 with a changelog entry per experiment, and new screenshots.

**Done** in the phase 8 pull request.
- **Research page.** It now shows confusion matrices and SNR curves for EXP-010, and EXP-009's
  clusters cross-tabulated against SNR and modulation. EXP-007 already had them. EXP-008's frozen
  model is EXP-010's 13-feature SVM.
- **Where the new figures come from.** `--diagnostics` re-scores the frozen checkpoints on
  validation only. It reproduced every recorded per-seed accuracy exactly.
- **Model card.** `docs/model-card.md` covers the frequency-shift ResNet, which EXP-010 selected,
  and a test ties each of its figures to the results.
- **Surprise in the model card.** The selected model's largest error is BPSK read as QPSK, not
  QPSK vs 16-QAM.
- **Release prep.** `CITATION.cff`, version 0.2.0, the changelog and new screenshots are ready.
  The tag and the GitHub release follow the merge.

## Order of work

```mermaid
flowchart LR
  P0["0 · Land EXP-007"] --> P1["1 · Evaluation infra"]
  P1 --> P2["2 · EXP-008 features / PCA"]
  P1 --> P3["3 · EXP-009 clustering"]
  P2 --> P4["4 · EXP-010 fusion + seeds"]
  P0 --> P6["6 · End-to-end tests"]
  P5["5 · Data-quality contract"]
  P7["7 · Hardware BOM"]
  P2 & P3 & P4 & P5 & P6 & P7 --> P8["8 · Research page + v0.2.0"]
```

Each phase lands as its own pull request with CI green, a changelog line, and, for experiments,
a report written in the register template: question, hypothesis, motivation, dataset, method,
baseline, metrics, generated results, interpretation, limitations, next steps.

## Deliberately out of scope

- **Public datasets in the repository.** RadioML is CC BY-NC-SA and has no recording key, so it
  can only be an external check run locally, never a training set here.
- **Any transmit capability.** The receive-only boundary in `docs/safety.md` stands.
- **Real-data claims.** Everything in v0.2 is still `SIMULATED`. EXP-006, the sim-to-real gap,
  starts when the H0 receiver is validated and is the first item of v0.3.
