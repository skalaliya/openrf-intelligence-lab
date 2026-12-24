# EXP-010 · Closing the EXP-007 gaps: fusion, offset invariance, seeds and a learning curve

| | |
|---|---|
| **Status** | Complete. Design committed before the run (6057132); validation results and checkpoint hashes frozen before confirmation (276af12); confirmation corpus scored once |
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

### Confirmation corpus (scored once, 2026-12-18, saved checkpoints)

480 recordings / 14880 windows never used to train or select these models. Each model's five seeds' checkpoints were scored; accuracy is per-window correctness averaged over seeds, with a recording-level bootstrap interval.

| model | accuracy | 95% CI | QPSK | QAM16 |
|---|---|---|---|---|
| SVM, 13 features (EXP-008) | 0.878 | 0.854–0.900 | 0.76 | 0.87 |
| SVM, 14 features (EXP-001) | 0.863 | 0.837–0.886 | 0.73 | 0.89 |
| Spectrogram CNN | 0.813 | 0.788–0.836 | 0.41 | 0.66 |
| Fusion: spectrogram CNN + c20/c40/c42 | 0.868 | 0.846–0.888 | 0.58 | 0.66 |
| Raw-I/Q ResNet | 0.730 | 0.700–0.759 | 0.69 | 0.86 |
| Raw-I/Q ResNet, CFO-corrected input | 0.868 | 0.844–0.891 | 0.77 | 0.88 |
| Raw-I/Q ResNet, frequency-shift augmentation | 0.946 | 0.933–0.959 | 0.87 | 0.98 |

- **P1** spectrogram CNN − SVM: -6.47 points (95% CI -9.39 to -3.62), **significant**.
- **P2** fusion QPSK / 16-QAM recall 0.58 / 0.66: **not met**. Fusion − spectrogram CNN +5.52 points (95% CI +3.92 to +7.22).
- **P3** best offset-invariant ResNet 0.946: **met**.
<!-- RESULTS:END -->

## Interpretation

**P1 is rejected, and the sign reverses.** On the confirmation corpus the spectrogram CNN is
6.5 points *worse* than the 13-feature SVM (95 % CI −9.4 to −3.6). EXP-007's +5.7-point gain
came from one split, one training run and the main test set; it does not survive five seeds. The
CNN is also the least stable model:
- its validation accuracy varies by 6.2 points (sd) across re-splits;
- its five checkpoints score between 75 % and 87 % on the same confirmation windows.

The SVM varies by under a point.

**P2 is not met.** Joining `c20`, `c40` and `c42` to the CNN helps overall: +5.5 points over
the spectrogram CNN on the confirmation corpus (CI +3.9 to +7.2), mainly on BPSK (0.71 → 0.94).
It does not fix the pair it was meant to fix: QPSK recall 0.58 and 16-QAM 0.66, against a
target of 0.8. The SVM on the same cumulants does better on that pair (0.76 and 0.87).

The network appears to lean on the spectrogram, which cannot separate the pair, rather than on
three small scalar inputs. This is a reading of the result, not something the experiment tested.

**P3 is met, by a wide margin, and EXP-007's hypothesis 1 is now supported.** The plain raw-I/Q
ResNet scores 73 %, and its weakest class is FSK2 (recall 0.30). FSK information lives in
frequency, so a random carrier offset of up to ±150 kHz scrambles it.
- **Coarse CFO correction** lifts it to 86.8 %, level with the SVM.
- **Frequency-shift augmentation** lifts it to **94.6 %** (CI 93.3–95.9). That is the best
  model in the lab, and the only one above 0.85 recall on both QPSK (0.87) and 16-QAM (0.98).

Its interval does not overlap the SVM's (85.4–90.0). The ResNet-versus-SVM comparison was not
one of the pre-registered paired tests, so read that as strong descriptive evidence, not as a
fourth confirmed hypothesis.

Augmentation beats the deterministic correction. The correction is only well defined for the
PSK/QAM family; for every other class it is an arbitrary rotation, and a residual offset ambiguity
remains at the largest offsets. Augmentation instead makes the network itself offset-invariant.

**The learning curve** shows the SVM ahead at 25 % and 50 % of the training recordings (73 % and
83 %, against 63 % and 74 % for the CNN). The CNNs need the full training set to catch up. More
data favours the learned models, which is the usual pattern, but here not by enough to overtake
the SVM.

**What this changes.**
- The lab's best modulation classifier is now the frequency-shift-augmented raw-I/Q ResNet, not
  the spectrogram CNN.
- The EXP-007 conclusion ("spectrogram CNN promising, raw I/Q weak") is reversed for both
  models.
- The lesson for recorded data: build the receiver's known nuisances (phase, carrier offset,
  gain) into training as augmentations, sized to the real hardware's tolerances.

## Limitations

- Simulated data only.
- Five re-splits of one development set give a seed-to-seed spread, not independent
  replications. The confirmation corpus is the replication.
- The CNN hyperparameters were not tuned for this experiment; they are EXP-007's.
- The augmentation range (±150 kHz) was set to the simulator's known offset range. On recorded
  data it has to come from the receiver's measured tolerance, and the gain may shrink if real
  offsets are larger or drift within a window.
- "Averaged over seeds" scores each seed's model separately and averages correctness per window.
  It is not an ensemble vote; an ensemble would likely score higher.
- MPS training is not bit-reproducible. A one-seed check gave 82.6 % on MPS against 81.8 % on CPU
  after four epochs, with identical early-stopping accuracy.
