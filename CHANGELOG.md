# Changelog

All notable changes are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses semantic versioning.

## [Unreleased]

### Changed

- The web lab has a new dark theme shared with [Algorythmos](https://algorythmos.com): violet and
  cyan on near-black, self-hosted Inter, and one typed palette (`web/src/theme/palette.ts`) that
  the stylesheet, SVG and canvas charts all follow. Tests check that the two stay in step, that
  text meets WCAG AA contrast, and that chart colours stay apart under simulated colour blindness.
- The overview opens with the study's headline figures, read from the exported data. The research
  page opens with the main finding and an index of every experiment, each with its own address
  (`#/research/exp-010`). No result or model changed; the EXP-010 wording now says the
  confirmation corpus was never used to train or select these models.
- Charts draw at their real width, keep legends off the data and show values on hover or, once
  focused, with the left and right arrow keys. Lines that leave the plot are clipped at its edge
  instead of flattened along it. A model or modulation keeps one colour throughout.
- The phasor and link animations can be paused, and start paused under reduced motion.
- Phones get a top bar with a menu, and no page scrolls sideways at 375 px. Record tables turn into
  cards in narrow panels, so no figure is cut off at 320 px. These, and where keyboard focus goes,
  are browser-tested.

### Fixed

- The model card names the optimiser actually used (AdamW with a one-cycle schedule) and says that
  every simulated AM and FM recording carries the same two-tone message.
- The API now rejects malformed simulation parameters (unknown modulation, non-numeric or
  non-finite values) with a 422 instead of a 500, and the `/ws/stream` WebSocket answers a bad
  message with an error frame and keeps streaming instead of closing. A non-finite `fps` is
  refused rather than turning the stream into a busy loop. Five new tests.
- README counts brought up to date: nine experiments, `EXP-001…010` in the architecture
  diagram, 234 Python tests.

## [0.2.0] - 2026-12-19

The v0.2 "Evidence" milestone, roadmap phases 0–8. Python package version `0.2.0`. Every result
is on simulated data.

**Experiments in this release**

- **EXP-007**, deep learning vs engineered features: spectrogram CNN 91.1 % vs SVM 85.3 % on the
  main test split, not significant; raw-I/Q ResNet 75.4 %. (Released in 0.2.0-alpha.1; both
  readings were re-tested in EXP-010 and reversed.)
- **EXP-008**, feature analysis: `power_db` buys no accuracy and costs robustness under a receiver
  gain change; it is dropped, and PCA does not help. Confirmed once on a new corpus.
- **EXP-009**, unsupervised structure: k-means clusters follow SNR more than modulation, on
  validation and on the confirmation corpus; a Gaussian mixture's weaker lean reverses there.
- **EXP-010**, closing the EXP-007 gaps: over five seeds and on the confirmation corpus, the
  spectrogram CNN is 6.5 points below the SVM; fusion does not fix QPSK / 16-QAM; a raw-I/Q
  ResNet with frequency-shift augmentation reaches 94.6 %, the best model in the lab, with a
  model card.

### Added

- EXP-009: unsupervised structure. k-means and a Gaussian mixture, with k chosen without labels
  (silhouette, BIC), compared with modulation, SNR bin and the interference flag. Scores are
  chance-corrected (ARI, NMI above a shuffled baseline) over five re-splits that never touch the
  main test split. k-means clusters follow SNR more than modulation, on validation and on the
  confirmation corpus (scored once with `--confirm`); the Gaussian mixture's weaker lean
  reverses there.
- `openrf.ml.clustering` module, `make clusters`, a `figure.svg` written by the run, and 9 tests.
- EXP-009 on the lab's Research page: a 2-D projection that can be coloured by modulation, SNR
  bin, interference or cluster, and ARI against each labelling. New `ScatterChart` component.
- `common.carried_confirmation` and `common.confirmation_guard`: the score-once rule shared by
  EXP-008 and EXP-009.
- EXP-010: closing the EXP-007 gaps. Seven models over five development re-splits, with
  comparisons fixed before the run and the 25 deep checkpoints hashed and scored once on the
  confirmation corpus:
  - the spectrogram CNN is 6.5 points worse than the SVM (CI −9.4 to −3.6), reversing EXP-007;
  - fusion with `c20`/`c40`/`c42` adds 5.5 points but does not fix QPSK / 16-QAM;
  - a raw-I/Q ResNet with frequency-shift augmentation reaches 94.6 %.
- `openrf.ml.fusion` module, `make fusion`, `--device` for EXP-010 (Apple MPS), and 10 tests.
- `deep.train` gains optional device, auxiliary-input and frequency-shift options; EXP-007
  behaviour is unchanged.
- EXP-010 on the lab's Research page: accuracy per model and the learning curve.
- Data quality contract (`docs/data-quality.md`): every validation check, its threshold, FAIL vs
  WARN, its exact issue text, and what cleaning changes. A test keeps it in step with the code.
- `tests/test_validation_faults.py`: fault injection for each rule, and an end-to-end check that
  the pipeline quarantines a broken recording and never modifies raw files.
- `tests/test_clean_properties.py`: property-based tests of `clean()` with `hypothesis` (new dev
  dependency).
- `data/processed/quarantine.json` lists every recording that did not PASS, with its issues. It
  is served at `/api/quarantine`, exported by `openrf export-web`, and shown on the Pipeline page.
- Validation verifies `core:sha512` when present and checks that annotations fit the data, so a
  file truncated on a sample boundary now fails instead of passing.
- Phase 7, hardware bill of materials: `docs/hardware/bom.csv` (23 rows, each price dated and
  sourced, USD/GBP converted at a dated RBA rate) and `05-bill-of-materials.md`, whose totals are
  generated from the CSV by `openrf bom` / `make bom`. `openrf.hardware.bom` checks that every
  instrument's frequency range covers the band of each stage it is assigned to, and
  `tests/test_bom.py` (31 tests) shows that check rejecting an RTL-SDR or a 1.5 GHz VNA on the
  2.4 GHz front end. The 2.4 GHz receiver is the receive-only RigExpert Fobos SDR.
- `.pre-commit-config.yaml`: optional git hooks that run the same `ruff check` and
  `ruff format --check` as `make lint`, using the ruff version locked in `uv.lock`.
- End-to-end tests (`tests/test_e2e.py`, marker `e2e`): corpus → pipeline → `experiments
  --fast` → `export-web` through the real CLI in a temporary directory, with checksum, schema and
  run-twice determinism checks. Nothing in the repository is written.
- `schemas/experiments.schema.json`, shared by the Python tests and a new Vitest suite: every
  field the Research page reads is required.
- Playwright browser tests (`web/e2e`, `make e2e`) on the static build and on `openrf serve`
  serving a fresh chain's output, and a CI job that runs them.
- `openrf experiments --out/--fast`, `openrf export-web --experiments/--out`, and the
  `OPENRF_DATA` / `OPENRF_EXPERIMENTS` environment variables for the API.
- `openrf experiments --only EXP-010 --diagnostics`: confusion matrices and accuracy by SNR on
  validation, from the frozen checkpoints. It refuses to write unless every recorded per-seed
  accuracy is reproduced (all were, exactly), adds one key to `results.json` and reads neither
  the confirmation corpus nor the main test split.
- Research page: EXP-010 confusion matrices (13-feature SVM, frequency-shift ResNet) and
  accuracy by SNR for all seven models; EXP-009's clusters cross-tabulated against SNR bin and
  modulation. The schema requires the new fields and Playwright checks that each heatmap renders.
- `docs/model-card.md` for the frequency-shift-augmented raw-I/Q ResNet: data, intended use,
  receive-only boundary and known failure modes. `tests/test_model_card.py` recomputes every
  figure from EXP-010's results.
- `CITATION.cff`.
- `web/scripts/screenshots.mjs` (`npm run screenshots`) regenerates `docs/screenshots`; the
  Research, Pipeline and Roadmap screenshots are new.

### Fixed

- Validation no longer crashes on metadata that is valid JSON but not an object.
- All-zero and all-NaN recordings no longer get a spurious "strong DC component (0.0 dBc)" issue
  or a NaN clip fraction; an empty data file says "empty data file".
- Schema failures give one stable line per field instead of the pydantic error dump.
- `clean()` returns zeros, flagged `degenerate`, for a constant or silent signal. It used to scale
  the rounding error left by DC removal up to unit power.
- The Pipeline page said the corpus warnings were DC offsets; 16 of the 30 are clipping.
- `results.json` files are strict JSON: an undefined metric is written as null. EXP-004 on a
  small corpus wrote a bare `NaN`, which a browser's `JSON.parse` rejects, blanking the Research
  page.
- Random forests predict on one thread. Parallel prediction summed trees in completion order, so
  EXP-002's results changed in the last digit from run to run; they are now byte-reproducible
  (the committed values moved by about 1e-16; the report is unchanged).
- `vite preview` no longer forwards `/api` to port 8000, so it behaves like static hosting.
- A recording kept with a non-finite-samples warning put NaN into `power_db` for the windows
  touching those samples; raw power is now measured over finite samples only.
- A constant recording was kept as WARN and produced meaningless features; it now fails with
  "no signal besides DC (constant samples)". Windows of dead air are dropped, never imputed, and
  counted in the manifest's new `dropped_windows`.
- Hardware docs no longer plan to test the 2.4 GHz front end with an RTL-SDR (to about 1.7 GHz)
  or a NanoVNA (to about 1.5 GHz); `00-overview.md` now says which instrument tests which stage.

## [0.2.0-alpha.1] - 2026-12-18

Pre-release of the v0.2 "Evidence" milestone, covering roadmap phases 0–2. EXP-009, EXP-010, the
data-quality contract, end-to-end CI and the hardware bill of materials are still to come before
v0.2.0. Python package version: `0.2.0a1`.

### Added

- EXP-007: deep learning for modulation classification. A 1-D ResNet on raw I/Q and a 2-D CNN on
  log-magnitude spectrograms (PyTorch, CPU), trained on the EXP-001 split and compared with the
  feature SVM using a paired recording-level bootstrap. Spectrogram CNN 91.1 % vs SVM 85.3 %;
  raw-I/Q ResNet 75.4 %.
- `openrf.ml.deep` module, `openrf experiments --only EXP-007`, `make deep`, and model tests.
- Optional `dl` dependency group with CPU-only PyTorch wheels; CI installs it.
- EXP-007 on the lab's Research page: accuracy with intervals, the paired gain over the SVM,
  confusion matrix and accuracy by SNR for all three models.
- `docs/roadmap.md`: the v0.2 "Evidence" plan (confirmation corpus, EXP-008 to EXP-010,
  data-quality contract, end-to-end CI, hardware bill of materials).
- `dl` pytest marker: `uv run pytest -m "not dl"` skips the PyTorch tests.
- Confirmation corpus: `make confirm` / `openrf confirm-corpus` writes a separate held-out
  corpus (seed 2026, recordings `conf_*`) into `data/confirm` and refuses to overwrite it.
  `openrf corpus --id-prefix` names recordings.
- `openrf.ml.common`: `recording_bootstrap` (one implementation shared by EXP-001 and EXP-007,
  replacing two copies), `paired_bootstrap`, `multi_seed` and `load_confirmation`, which rejects a
  confirmation corpus sharing any recording samples (by sha256) with the main corpus.
- Test-use ledger in `experiments/REGISTER.md`, with a test that fails if an experiment with
  results is missing from it.
- EXP-008: feature analysis. Drop-one and permutation importance, a PCA sweep and a receiver
  gain-shift stress test for the EXP-001 SVM, over five train/validation re-splits that never
  touch the main test split. Decision rules are fixed in code before the run. The frozen choice
  (13 features, no `power_db`, no PCA) is scored once on the confirmation corpus with
  `openrf experiments --only EXP-008 --confirm`, which refuses to run twice. There it scores
  88.7 % against 88.4 % for all 14 features (not significant), and it is immune to a ±20 dB gain
  shift that drops the 14-feature model to 36–43 %.
- `openrf.ml.analysis` module, `make features`, `features.shift_gain`, and 10 tests, including one
  that re-extracts scaled I/Q to show that a gain change moves only `power_db`.
- EXP-008 on the lab's Research page: the gain-shift curve, the PCA sweep and permutation
  importance.
- CodeQL code scanning (Python, TypeScript and the workflows themselves) on pushes and PRs to
  `main` and weekly, using the `security-extended` query suite.

### Changed

- Roadmap renumbered in the README and the lab: v0.2 is "Evidence"; first real captures move to
  v0.3, advanced DSP to v0.4 and custom hardware to v0.5.
- Fixed stale "five experiments" and "EXP-001…005" references.
- Roadmap phase 2: the gain-shift test runs on validation and the confirmation corpus instead of
  the main test windows.

## [0.1.1] - 2026-12-18

### Changed

- Minimum Python is now 3.12, matching what CI, mypy and `.python-version` already use. The
  untested 3.11 floor stopped current numpy, scipy and scikit-learn releases from resolving.
- Workflow actions moved to their Node 24 releases (checkout v7, setup-node v7, setup-uv
  v10.4.2, upload-pages-artifact v5, deploy-pages v5).
- fastapi 0.168.2 → 0.168.3.
- README rewritten for a wider audience.

### Added

- Dependabot weekly version updates for GitHub Actions, Python (uv) and web (npm) dependencies,
  with minor and patch bumps grouped. TypeScript 7 is held back until typescript-eslint
  supports it.
- Dependabot vulnerability alerts and automatic security-fix PRs.

## [0.1.0] - 2026-12-18

First public release: the software vertical slice. All data is simulated.

### Added

- Simulation core: modulations (tone, BPSK, QPSK, 16-QAM, 2-FSK, OOK, AM, FM, noise), RRC pulse
  shaping, AWGN, carrier offset, fractional delay, interferers, I/Q imbalance, DC offset, ADC
  quantisation, propagation and link budgets.
- Generic bidirectional drone ↔ controller link model with framing, CRC-16 and BER/PER theory.
- DSP library: calibrated spectrum, Welch PSD, spectrogram, filters, frequency, bandwidth and SNR
  estimators, EVM, power-law carrier recovery, linear and FSK demodulators.
- SigMF reader/writer with provenance; hardware abstraction layer with simulated, file and
  SoapySDR (RX-only, unvalidated) sources.
- Data pipeline: deterministic corpus generation, validation, cleaning, windowed feature
  extraction to Parquet, manifest with checksums, JSON-lines logging.
- Experiments EXP-001 to EXP-005 with grouped splits, baselines and generated reports.
- FastAPI backend with REST and WebSocket streaming; `openrf` CLI.
- Interactive React lab with eight pages, provenance badges and a browser engine for the static
  demo, parity-tested against Python.
- Documentation: architecture, ADRs, hardware programme (design notes only), Linux workflows,
  dataset survey, safety and regulatory notes.
- CI for Python and web, and GitHub Pages deployment of the static lab.

[Unreleased]: https://github.com/skalaliya/openrf-intelligence-lab/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/skalaliya/openrf-intelligence-lab/compare/v0.2.0-alpha.1...v0.2.0
[0.2.0-alpha.1]: https://github.com/skalaliya/openrf-intelligence-lab/compare/v0.1.1...v0.2.0-alpha.1
[0.1.1]: https://github.com/skalaliya/openrf-intelligence-lab/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/skalaliya/openrf-intelligence-lab/releases/tag/v0.1.0
