# EXP-008 · Feature analysis: ablation, importance, PCA and a gain-shift stress test

| | |
|---|---|
| **Status** | Complete. Robustness claim **confirmed**; the validation accuracy gain **did not replicate**. Hypothesis 2 supported |
| **Data** | Simulated corpus, 480 SigMF recordings, provenance `SIMULATED`; confirmation corpus of 480 more |
| **Code** | [`src/openrf/ml/analysis.py`](../../src/openrf/ml/analysis.py) → `exp008_feature_analysis`, `exp008_confirm` |
| **Reproduce** | `uv run openrf experiments --only EXP-008` re-runs the development step and keeps the recorded confirmation score; it refuses if the frozen decision would change. The confirmation step (`--confirm`) has been run and refuses to run again. |

## Question

Which of the 14 features from EXP-001 carry the modulation signal, and does any of them make the
classifier fragile in a way that will not survive a real receiver?

## Hypotheses

Both were written in [`docs/roadmap.md`](../../docs/roadmap.md) (phase 2) before this experiment
ran:

1. **`power_db` is a shortcut.** Absolute received power depends on distance and receiver gain,
   not on modulation; removing it will not hurt, and may help, on validation.
2. **PCA will not help.** With 14 standardised, mostly non-redundant features and an RBF SVM, any
   projection below 14 components loses information the kernel was already using.

Hypothesis 1 was not a blind prediction. It came from an informal check, logged in the
[test-use ledger](../REGISTER.md#test-use-ledger), in which removing `power_db` moved the SVM's
accuracy on the main test split from 85.3% to 88.6%. That peek is the reason this experiment does
not use the main test split at all.

## What `power_db` is in this corpus

`power_db` is the mean power of the raw window before normalisation. The simulator draws each
recording's receiver level uniformly between −24 and −10 dBFS, **independently of modulation**
(`level_dbfs` in [`corpus.py`](../../src/openrf/pipeline/corpus.py)), and adds the noise and
interference power on top. So the feature is mostly a nuisance variable, a receiver setting,
with a weak SNR component. A real receiver's gain depends on distance, antenna and AGC, and will
not sit in the simulator's range.

Every other feature is computed after the window is normalised to unit power, so a gain change
moves `power_db` and nothing else. `tests/test_analysis.py` checks this by scaling raw I/Q and
re-extracting features. The gain-shift test below is therefore exact for a digital gain change.
An analog gain change would also move the ADC quantisation floor, which is not modelled.

## Method

- **Data discipline.** The seed-0 test recordings are set aside and never used. Five seeds re-split
  the remaining 384 development recordings into train (288) and validation (96). Seed 0
  reproduces the EXP-001 split. Every decision is made on mean validation accuracy across the five
  seeds.
- **Model.** The EXP-001 SVM (standardise → RBF SVM, C = 10), unchanged, so differences come from
  the features alone.
- **Drop-one.** Retrain without each feature in turn.
- **Permutation importance.** Shuffle each feature on validation in the 14-feature model, ten
  repeats.
- **PCA sweep.** Standardise → PCA(k) → SVM, k = 2…14 on all features and k = 2…13 without
  `power_db`. Cumulative explained variance from seed 0's training windows.
- **Gain-shift stress test.** Re-score the 14- and 13-feature models on validation windows with
  the receiver gain shifted by ±3 dB (inside the training range) and ±10, ±20 dB (outside it).
- **Decision rules, fixed in code before the run** (`analysis.py`):
  - **R1:** drop `power_db` unless keeping it is worth more than 1 point of mean validation
    accuracy.
  - **R2:** use PCA only if some k below full dimension beats the R1 feature set without PCA; then
    take the smallest such k within 0.5 point of the best.
- **Confirmation.** The frozen configuration and the 14-feature reference are retrained on all
  384 development recordings and scored **once** on the confirmation corpus: 480 recordings from
  a seed never used in development, checked by sample checksum to share nothing with the main
  corpus. The paired difference has a recording-level bootstrap interval.

Only the `power_db` decision is confirmatory. Drop-one and permutation results for the other 13
features are descriptive: no feature is removed because it happened to rank last.

## Results

<!-- RESULTS:START -->
Development set: 384 recordings / 11904 windows, re-split into train and validation with 5 seeds (seeds 0, 1, 2, 3, 4). The main test split is not used. Every number below is mean ± standard deviation of validation accuracy across those seeds.

| feature set | val accuracy |
|---|---|
| all 14 features | 0.843 ± 0.040 |
| 13 features, no power_db | 0.866 ± 0.018 |

**Decision (frozen before confirmation):** 13 features, no power_db. Keeping `power_db` is worth -2.24 points on validation, against a 1-point bar (rule R1), so it is **dropped**. The best PCA projection (k = 12, 0.863) does not beat no PCA (0.866), so PCA is not used (rule R2).

### Gain-shift stress test (validation)

Received power in training spans -23.9 to -1.7 dB (correlation with SNR -0.26). Each row adds a receiver gain change to the validation windows. Only `power_db` moves; the other 13 features are computed after unit-power normalisation, so the 13-feature model is unchanged by construction.

| gain shift (dB) | all 14 features | no power_db |
|---|---|---|
| -20 | 0.422 ± 0.055 | 0.866 ± 0.018 |
| -10 | 0.726 ± 0.065 | 0.866 ± 0.018 |
| -3 | 0.832 ± 0.035 | 0.866 ± 0.018 |
| +0 | 0.843 ± 0.040 | 0.866 ± 0.018 |
| +3 | 0.847 ± 0.037 | 0.866 ± 0.018 |
| +10 | 0.740 ± 0.048 | 0.866 ± 0.018 |
| +20 | 0.351 ± 0.041 | 0.866 ± 0.018 |

### Drop-one and permutation importance (validation, descriptive)

Sorted by permutation importance in the 14-feature model. Δ is the change in mean validation accuracy when the feature is removed and the model retrained.

| feature | permutation importance | val acc without it | Δ vs all 14 |
|---|---|---|---|
| `c20` | 0.299 ± 0.033 | 0.819 ± 0.032 | -2.41 pts |
| `peak_to_median_db` | 0.206 ± 0.038 | 0.819 ± 0.027 | -2.42 pts |
| `c40` | 0.141 ± 0.031 | 0.840 ± 0.033 | -0.38 pts |
| `spectral_flatness` | 0.126 ± 0.021 | 0.838 ± 0.037 | -0.58 pts |
| `c42` | 0.125 ± 0.043 | 0.837 ± 0.039 | -0.67 pts |
| `inst_freq_std` | 0.100 ± 0.038 | 0.842 ± 0.034 | -0.15 pts |
| `amp_std` | 0.077 ± 0.023 | 0.842 ± 0.042 | -0.13 pts |
| `snr_psd_db` | 0.076 ± 0.017 | 0.846 ± 0.036 | +0.28 pts |
| `occupied_bw_frac` | 0.072 ± 0.024 | 0.844 ± 0.044 | +0.08 pts |
| `amp_kurtosis` | 0.066 ± 0.009 | 0.838 ± 0.045 | -0.51 pts |
| `snr_m2m4_db` | 0.044 ± 0.026 | 0.837 ± 0.041 | -0.60 pts |
| `spectral_peaks` | 0.030 ± 0.014 | 0.844 ± 0.047 | +0.05 pts |
| `papr_db` | 0.018 ± 0.012 | 0.842 ± 0.040 | -0.14 pts |
| `power_db` | -0.005 ± 0.011 | 0.866 ± 0.018 | +2.24 pts |

### PCA sweep (validation)

Standardise → PCA(k) → the same SVM. At full dimension PCA is a rotation, to which the RBF kernel is invariant, so the last row of each column equals the no-PCA model.

| k | variance explained (14 features) | all 14 → PCA k | no power_db → PCA k |
|---|---|---|---|
| 2 | 66.2% | 0.571 ± 0.026 | 0.579 ± 0.030 |
| 3 | 74.2% | 0.661 ± 0.019 | 0.702 ± 0.023 |
| 4 | 81.2% | 0.680 ± 0.047 | 0.781 ± 0.033 |
| 5 | 86.2% | 0.739 ± 0.031 | 0.816 ± 0.022 |
| 6 | 89.9% | 0.775 ± 0.035 | 0.844 ± 0.027 |
| 7 | 93.1% | 0.797 ± 0.034 | 0.843 ± 0.029 |
| 8 | 95.1% | 0.820 ± 0.039 | 0.845 ± 0.029 |
| 9 | 96.8% | 0.820 ± 0.037 | 0.852 ± 0.026 |
| 10 | 98.0% | 0.822 ± 0.039 | 0.856 ± 0.024 |
| 11 | 98.8% | 0.828 ± 0.036 | 0.857 ± 0.022 |
| 12 | 99.3% | 0.835 ± 0.039 | 0.863 ± 0.020 |
| 13 | 99.7% | 0.839 ± 0.042 | 0.866 ± 0.018 |
| 14 | 100.0% | 0.843 ± 0.040 | — |

### Confirmation corpus (scored once, 2026-12-18)

Both models trained on the 384 development recordings, scored on 480 confirmation recordings / 14880 windows never used before.

| model | accuracy | 95% CI (recording bootstrap) |
|---|---|---|
| 13 features, no power_db | 0.887 | 0.864–0.910 |
| all 14 features | 0.884 | 0.860–0.907 |

Frozen − reference: +0.33 points (95% CI -1.06 to +1.75), not significant.

Gain shift on the confirmation corpus:

| gain shift (dB) | 13 features, no power_db | all 14 features |
|---|---|---|
| -20 | 0.887 | 0.434 |
| -10 | 0.887 | 0.749 |
| -3 | 0.887 | 0.867 |
| +0 | 0.887 | 0.884 |
| +3 | 0.887 | 0.868 |
| +10 | 0.887 | 0.750 |
| +20 | 0.887 | 0.364 |
<!-- RESULTS:END -->

## Interpretation

Written after the run; every number is in the generated block above.

**Hypothesis 1 is supported on validation, but read the confirmation result below.** Removing `power_db` does not hurt. It raises mean
validation accuracy from 84.3 % to 86.6 % and halves the spread across seeds (± 4.0 to
± 1.8 points). The effect depends on the split: it helps in three of the five (+6.8, +4.2 and
+3.6 points) and costs a little in two (−0.5 and −2.8). Seed 0, the EXP-001 split, is one of the
two. On that split alone, the feature looks harmless. That is why this experiment decides on five
re-splits rather than one, and why the 3.3-point gain from the earlier test-split peek was weak
evidence by itself.

**The gain-shift test is the stronger evidence, and it does not depend on a small difference.**
Permutation importance for `power_db` is indistinguishable from zero: shuffling it within its
observed range costs nothing. Shifting it *outside* that range collapses the 14-feature model, to
about 73 % at −10 dB and 35–42 % at ±20 dB. The SVM has learned almost nothing from the feature.
The collapse comes from the RBF kernel: a value several standard deviations outside training puts
that window far from every training window, so the kernel no longer tells the classes apart.
Without `power_db` the model does not move at any gain, by construction, because every other
feature is computed after unit-power normalisation. A real receiver's gain will not stay in the
simulator's 22 dB range. Rule R1 drops the feature.


**On the confirmation corpus the accuracy gain did not replicate; the robustness finding did.**
Scored once, after the decision was committed: 88.7 % without `power_db` vs 88.4 % with it, a
difference of +0.3 points (95 % CI −1.1 to +1.8), not significant. The 2.2-point validation gain
was mostly split-to-split noise. The gain-shift collapse, by contrast, reproduces almost exactly
on 480 new recordings: the 14-feature model falls to 43 % at −20 dB and 36 % at +20 dB, while the
13-feature model stays at 88.7 % at every gain. So the accurate summary is that `power_db` buys no
accuracy and costs robustness. Dropping it is right for that reason alone.

**Hypothesis 2 is supported.** No projection below full dimension beats the unprojected SVM. The
best, k = 12 on the 13 features, reaches 86.3 % against 86.6 %. The first two components explain
two thirds of the variance, but accuracy at k = 2 is 57–58 %. The variance PCA discards is
small, yet it carries modulation information. At full dimension PCA is a rotation, which the RBF
kernel ignores, so the k = 13 and k = 14 rows match the unprojected models exactly. That doubles
as a check that the sweep is wired correctly.

**Which features matter.** Two features dominate both rankings:

- `c20`, the CFO-invariant second-order line strength;
- `peak_to_median_db`, the narrowband-energy ratio.

Removing either costs about 2.4 points. By permutation importance, `c40`, `spectral_flatness`,
`c42` and `inst_freq_std` come next: the higher-order statistics, spectral shape and frequency-deviation measures a
textbook would use to separate PSK orders, FSK and analog modulation. `snr_m2m4_db`,
`spectral_peaks` and `papr_db` matter least. These rankings are descriptive; no feature beyond `power_db` is removed
because of them.

## Limitations

- Simulated data only. The receiver-level range is the simulator's choice, so the in-range result
  says nothing about a real front end.
- The gain shift is digital, applied to the feature. It does not model a changed quantisation
  floor or AGC transients.
- Drop-one changes more than the feature set: with `gamma="scale"` the RBF width depends on the
  number of features, so removing one also raises `gamma` by about 8 %. Permutation importance
  does not have this confound; the two agree on the top two features.
- One model family (RBF SVM). A tree ensemble is not sensitive to scale in the same way and
  would degrade differently.
- Five re-splits of one 384-recording development set give a seed-to-seed spread, not an
  independent replication. The confirmation corpus is that replication, and it is used once.
