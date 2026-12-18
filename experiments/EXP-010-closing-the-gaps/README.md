# EXP-010 · Closing the EXP-007 gaps: fusion, offset invariance, seeds and a learning curve

| | |
|---|---|
| **Status** | Running. Hypotheses and primary comparisons committed before the run |
| **Data** | Simulated corpus, 480 SigMF recordings, provenance `SIMULATED`; confirmation corpus of 480 more |
| **Code** | [`src/openrf/ml/fusion.py`](../../src/openrf/ml/fusion.py) → `exp010_closing_the_gaps`, `exp010_confirm` |
| **Reproduce** | `uv sync --group dl && uv run openrf experiments --only EXP-010` (about 2.5 hours on Apple-silicon MPS). Training on MPS is not bit-reproducible; numbers move slightly between runs. Re-running freezes new checkpoints, so it refuses if the confirmation corpus has already scored the old ones |

## Question

EXP-007 left three questions open, each answered on one split and the main test set:

1. Does the spectrogram CNN really beat the feature SVM? EXP-007 found +5.7 points, but the 95 %
   interval ran from −0.6 to +12.9.
2. The spectrogram CNN confuses QPSK with 16-QAM, because a magnitude spectrogram discards phase.
   Can the cumulants built for exactly that pair (`c20`, `c40`, `c42`) fix it?
3. Was the raw-I/Q ResNet (75 %) held back by carrier offset, as EXP-007 suspected?

## Hypotheses and primary comparisons

The phase 4 plan in [`docs/roadmap.md`](../../docs/roadmap.md) set these out before this
experiment ran. The thresholds and statistics were fixed in code (`PRIMARY` in `fusion.py`) and
committed before the run.

- **P1.** The spectrogram CNN beats the 13-feature SVM. Tested on the confirmation corpus with a
  paired recording-level bootstrap. Each window's correctness is averaged over the five seeds'
  models. "Confirmed" means the 95 % interval excludes zero.
- **P2.** The fusion model's recall on QPSK and on 16-QAM is each at least 0.8, and its mean
  recall over the other five classes is no more than 1 point below the spectrogram CNN's.
- **P3** (EXP-007 hypothesis 1 re-tested). With carrier-offset invariance, the raw-I/Q ResNet
  matches the SVM: the better of the CFO-corrected and frequency-shift-augmented versions is
  within 1 point of the SVM, or above it.

Everything else is descriptive: the 14-feature SVM, the unchanged ResNet, per-class recall and
the learning curve.

## Method

- **Data discipline.** Five re-splits of the 384 development recordings, as in EXP-008 and
  EXP-009. The main test split is not used.
  - Within each split, early stopping uses 15 % of the *training* recordings.
  - Validation is a clean comparison set for every model, the SVM included.
- **Models (arms).** Each is trained once per seed:

  | Arm | Input |
  |---|---|
  | SVM, 13 features | The EXP-008 feature set |
  | SVM, 14 features | The EXP-001 feature set |
  | Spectrogram CNN | Log-magnitude STFT, as in EXP-007 |
  | Fusion | The spectrogram CNN's pooled features joined with standardised `c20`, `c40` and `c42` through a small dense layer |
  | Raw-I/Q ResNet | Raw I/Q, as in EXP-007 |
  | ResNet, CFO-corrected | Raw I/Q after coarse carrier-offset correction |
  | ResNet, frequency-shift augmented | Raw I/Q; training windows shifted by random offsets of up to ±150 kHz |

- **Coarse CFO correction.** The fourth power of a QPSK or 16-QAM signal has a spectral line at
  four times the carrier offset.
  - The corpus draws offsets up to ±150 kHz at 1 MHz sampling, so that line can sit at
    ±600 kHz, past Nyquist. Read directly, it gives the offset only to within a multiple of
    250 kHz.
  - The candidate closest to the power-weighted spectral centroid resolves the ambiguity. Tests
    check this at ±140 kHz.
  - For FSK, FM, AM and OOK there is no clean fourth-power line, so for those classes the
    correction is just a label-free deterministic transform, applied to every window alike.
- **Learning curve.** The SVM, spectrogram CNN and fusion model are retrained on nested 25 % and
  50 % subsets of each seed's training recordings, with validation fixed.
- **Confirmation.**
  - Each seed's best checkpoint is saved, and its sha256 is recorded in `results.json`.
  - `--confirm` scores **those checkpoints**, after verifying their hashes, once on the
    confirmation corpus. It does not retrain.
  - The SVMs are refitted on the same training windows. SVM training is deterministic.
- **Training.** AdamW with a one-cycle schedule, random carrier-phase rotation, up to 20 epochs,
  patience 6. Hyperparameters are those of EXP-007, unchanged. Apple-silicon MPS.

## Results

<!-- RESULTS:START -->
Development set: 384 recordings / 11904 windows, re-split into train and validation with 5 seeds. Early stopping uses 15% of each seed's training recordings; validation is used only to compare models. The main test split is not used. Deep models trained on `mps` (PyTorch 2.16.0), up to 20 epochs, patience 6.

### Accuracy and per-class recall (validation, mean ± sd over seeds)

| model | accuracy | AM | BPSK | FM | FSK2 | OOK | QAM16 | QPSK |
|---|---|---|---|---|---|---|---|---|
| SVM, 13 features (EXP-008) | 0.866 ± 0.018 | 0.93 | 0.86 | 0.90 | 0.94 | 0.85 | 0.85 | 0.73 |
| SVM, 14 features (EXP-001) | 0.843 ± 0.040 | 0.88 | 0.87 | 0.89 | 0.92 | 0.82 | 0.83 | 0.69 |
| Spectrogram CNN | 0.855 ± 0.062 | 1.00 | 0.82 | 1.00 | 0.98 | 0.99 | 0.68 | 0.45 |
| Fusion: spectrogram CNN + c20/c40/c42 | 0.897 ± 0.016 | 0.99 | 0.94 | 1.00 | 0.95 | 0.95 | 0.62 | 0.66 |
| Raw-I/Q ResNet | 0.796 ± 0.047 | 0.97 | 0.70 | 0.91 | 0.46 | 0.95 | 0.89 | 0.69 |
| Raw-I/Q ResNet, CFO-corrected input | 0.881 ± 0.036 | 0.95 | 0.80 | 0.95 | 0.87 | 0.89 | 0.88 | 0.80 |
| Raw-I/Q ResNet, frequency-shift augmentation | 0.948 ± 0.027 | 1.00 | 0.84 | 0.96 | 0.98 | 1.00 | 0.98 | 0.88 |

### Paired differences (validation)

| comparison | mean ± sd over seeds | seeds where positive |
|---|---|---|
| spectrogram cnn − svm 13 | -1.05 ± 6.91 pts | 2 / 5 |
| fusion − spectrogram cnn | +4.17 ± 7.18 pts | 4 / 5 |

### Learning curve (validation accuracy, mean ± sd)

| training recordings | SVM, 13 features (EXP-008) | Spectrogram CNN | Fusion: spectrogram CNN + c20/c40/c42 |
|---|---|---|---|
| 25% | 0.731 ± 0.037 | 0.626 ± 0.053 | 0.709 ± 0.058 |
| 50% | 0.825 ± 0.033 | 0.736 ± 0.041 | 0.805 ± 0.048 |
| 100% | 0.866 ± 0.018 | 0.855 ± 0.062 | 0.897 ± 0.016 |

### Primary comparisons on validation

- **P1** spectrogram CNN − SVM (13 features): -1.05 points (tested formally on the confirmation corpus).
- **P2** fusion QPSK / 16-QAM recall 0.66 / 0.62; other classes 0.967 vs 0.959 for the spectrogram CNN: **not met**.
- **P3** best offset-invariant ResNet 0.948 vs SVM 0.866: **met**.

### Confirmation corpus

Not scored yet. Run `uv run openrf experiments --only EXP-010 --confirm` once the checkpoints above are committed.
<!-- RESULTS:END -->

## Interpretation

To be written from the generated block.

## Limitations

- Simulated data only.
- Five re-splits of one development set give a seed-to-seed spread, not independent
  replications. The confirmation corpus is the replication.
- The CNN hyperparameters were not tuned for this experiment; they are EXP-007's.
- MPS training is not bit-reproducible. A one-seed check gave 82.6 % on MPS against 81.8 % on CPU
  after four epochs, with identical early-stopping accuracy.
