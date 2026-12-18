# EXP-009 · Unsupervised structure: what do clusters find?

| | |
|---|---|
| **Status** | Complete. Hypothesis (about k-means) **supported** on validation and **confirmed**; the Gaussian mixture reverses on the confirmation corpus |
| **Data** | Simulated corpus, 480 SigMF recordings, provenance `SIMULATED`; confirmation corpus of 480 more |
| **Code** | [`src/openrf/ml/clustering.py`](../../src/openrf/ml/clustering.py) → `exp009_clustering`, `exp009_confirm` |
| **Reproduce** | `uv run openrf experiments --only EXP-009` re-runs the development step and keeps any recorded confirmation score; `--confirm` scores the confirmation corpus once and then refuses |

## Question

Without labels, does the feature space organise itself by modulation, or by something else?

## Hypothesis

Written in [`docs/roadmap.md`](../../docs/roadmap.md) (phase 3) before this experiment ran:

> k-means groups windows by SNR rather than by modulation.

The roadmap phrased this in terms of cluster purity. Purity favours labellings with fewer classes,
and SNR bin (6 bins) and modulation (7 classes) differ in that count. So the hypothesis is
judged on two chance-corrected measures: the **adjusted Rand index** and **normalised mutual
information above a random-assignment baseline**. It counts as supported only if SNR bin beats
modulation on both. Purity is still reported, next to its own random baseline.

## Why it matters

A classifier can only name classes it was trained on. Once recorded data exists (after EXP-006),
the useful job for clustering is to flag transmitters that match no known class. That only works
if clusters follow the emitter. If they follow SNR instead, a new transmitter at a familiar SNR
disappears into an existing cluster. This experiment measures which way the simulated feature
space leans.

**Clustering is not used as a classifier here.** Labels are used only to describe the clusters,
never to fit them or to choose k.

## Method

- **Data discipline.** Five train/validation re-splits of the 384 development recordings, as in
  EXP-008. The main test split is not used.
- **Features.** The 13 features chosen in EXP-008 (no `power_db`), standardised on training
  windows. `power_db` is mostly the simulator's random receiver level, which would give clusters a
  nuisance axis to follow.
- **Methods.** k-means (10 initialisations) and a full-covariance Gaussian mixture, fitted for
  k = 2…14 on training windows. k is chosen **without labels**: silhouette (on a 3,000-window
  sample) for k-means, BIC for the mixture. k-means with k = 7, the number of modulation classes,
  is reported as a fixed reference.
- **Scoring.** Validation windows are assigned to the fitted clusters and compared with
  modulation, SNR bin (5 dB bins from −5 to 25 dB) and the interference flag. Each score sits next
  to the mean of 20 random shuffles of the same assignments.
- **Freezing and confirmation.** The k chosen most often across seeds is frozen and committed.
  Both methods are then refitted on all development windows and the confirmation corpus is
  assigned and scored **once**.

## Results

<!-- RESULTS:START -->
Development set: 384 recordings / 11904 windows, re-split into train and validation with 5 seeds. The main test split is not used. Features: the 13 chosen in EXP-008 (no `power_db`), standardised on training windows. Clusters are fitted on training windows without labels; validation windows are assigned to them.

**k, chosen without labels:** k-means by silhouette picked 13, 12, 14, 13, 4 across seeds; the Gaussian mixture by BIC picked 14, 14, 14, 14, 14. **Frozen:** k-means k = 13, GMM k = 14 on 13 features.

### Clusters against three labellings (validation, mean ± sd over seeds)

ARI is about 0 for random clusters. "Random" columns shuffle the same cluster assignments 20 times. Purity is descriptive; it favours labellings with few classes.

| method | against | ARI | ARI random | NMI | NMI random | purity / random |
|---|---|---|---|---|---|---|
| k-means (k by silhouette) | modulation | 0.173 ± 0.027 | -0.000 | 0.365 ± 0.036 | 0.005 | 0.480 / 0.204 |
|  | SNR bin | 0.310 ± 0.099 | -0.000 | 0.425 ± 0.074 | 0.004 | 0.563 / 0.231 |
|  | interference | 0.037 ± 0.017 | 0.000 | 0.114 ± 0.059 | 0.001 | 0.770 / 0.692 |
| Gaussian mixture (k by BIC) | modulation | 0.193 ± 0.044 | 0.000 | 0.406 ± 0.041 | 0.006 | 0.528 / 0.206 |
|  | SNR bin | 0.246 ± 0.015 | 0.000 | 0.420 ± 0.017 | 0.005 | 0.585 / 0.233 |
|  | interference | 0.071 ± 0.015 | 0.000 | 0.189 ± 0.049 | 0.001 | 0.857 / 0.692 |
| k-means, k = 7 (reference) | modulation | 0.157 ± 0.025 | 0.000 | 0.309 ± 0.025 | 0.003 | 0.411 / 0.202 |
|  | SNR bin | 0.296 ± 0.031 | 0.000 | 0.414 ± 0.021 | 0.003 | 0.514 / 0.228 |
|  | interference | 0.054 ± 0.020 | 0.000 | 0.109 ± 0.032 | 0.001 | 0.774 / 0.692 |

**Hypothesis (clusters follow SNR more than modulation, on ARI and on NMI above random):** k-means (k by silhouette): **supported**; Gaussian mixture (k by BIC): **supported**; k-means, k = 7 (reference): **supported**.

### Choosing k without labels (training windows, mean over seeds)

| k | k-means silhouette | GMM BIC |
|---|---|---|
| 2 | 0.297 | 147615 |
| 3 | 0.320 | 91532 |
| 4 | 0.328 | 53590 |
| 5 | 0.297 | 21831 |
| 6 | 0.301 | 1836 |
| 7 | 0.307 | -17637 |
| 8 | 0.305 | -20192 |
| 9 | 0.316 | -35840 |
| 10 | 0.318 | -49335 |
| 11 | 0.323 | -55635 |
| 12 | 0.330 | -69454 |
| 13 | 0.329 | -79387 |
| 14 | 0.328 | -98291 |

### What the k-means clusters contain (seed 0, validation windows)

| cluster \ modulation | AM | BPSK | FM | FSK2 | OOK | QAM16 | QPSK |
|---|---|---|---|---|---|---|---|
| 0 | 0 | 0 | 93 | 148 | 0 | 62 | 188 |
| 1 | 163 | 61 | 62 | 100 | 7 | 99 | 66 |
| 2 | 155 | 108 | 0 | 0 | 3 | 0 | 0 |
| 3 | 0 | 7 | 3 | 0 | 162 | 0 | 0 |
| 4 | 54 | 93 | 124 | 0 | 124 | 33 | 124 |
| 5 | 0 | 0 | 137 | 31 | 0 | 0 | 0 |
| 6 | 0 | 0 | 37 | 0 | 0 | 31 | 29 |
| 7 | 31 | 0 | 31 | 4 | 31 | 0 | 31 |
| 8 | 0 | 1 | 0 | 0 | 0 | 23 | 2 |
| 9 | 0 | 0 | 1 | 0 | 0 | 0 | 56 |
| 10 | 0 | 0 | 0 | 113 | 0 | 0 | 0 |
| 11 | 31 | 62 | 0 | 7 | 14 | 0 | 0 |
| 12 | 124 | 102 | 8 | 0 | 0 | 0 | 0 |

| cluster \ SNR bin (dB) | (-5, 0] | (0, 5] | (5, 10] | (10, 15] | (15, 20] | (20, 25] |
|---|---|---|---|---|---|---|
| 0 | 0 | 0 | 235 | 254 | 0 | 2 |
| 1 | 8 | 500 | 50 | 0 | 0 | 0 |
| 2 | 0 | 3 | 124 | 93 | 46 | 0 |
| 3 | 0 | 21 | 0 | 34 | 55 | 62 |
| 4 | 488 | 64 | 0 | 0 | 0 | 0 |
| 5 | 0 | 0 | 0 | 20 | 62 | 86 |
| 6 | 0 | 0 | 0 | 0 | 31 | 66 |
| 7 | 0 | 31 | 62 | 0 | 31 | 4 |
| 8 | 0 | 1 | 25 | 0 | 0 | 0 |
| 9 | 0 | 0 | 0 | 25 | 31 | 1 |
| 10 | 0 | 0 | 0 | 62 | 31 | 20 |
| 11 | 0 | 0 | 31 | 0 | 45 | 38 |
| 12 | 0 | 0 | 0 | 8 | 102 | 124 |

![2-D PCA projection of validation windows, coloured four ways](figure.svg)

Figure: 2-D PCA of 900 seed-0 validation windows (71% of the variance), coloured by modulation, SNR bin, interference and k-means cluster.

### Confirmation corpus (scored once, 2026-12-18)

Clusters refitted with the frozen k on the 384 development recordings; 480 confirmation recordings / 14880 windows assigned to them.

| method | against | ARI | ARI random | NMI | NMI random | purity / random |
|---|---|---|---|---|---|---|
| k-means (k by silhouette) | modulation | 0.182 | 0.000 | 0.337 | 0.001 | 0.467 / 0.166 |
|  | SNR bin | 0.249 | -0.000 | 0.374 | 0.001 | 0.540 / 0.190 |
|  | interference | 0.033 | 0.000 | 0.097 | 0.000 | 0.801 / 0.698 |
| Gaussian mixture (k by BIC) | modulation | 0.205 | -0.000 | 0.364 | 0.001 | 0.516 / 0.166 |
|  | SNR bin | 0.173 | -0.000 | 0.332 | 0.001 | 0.486 / 0.190 |
|  | interference | 0.046 | 0.000 | 0.121 | 0.000 | 0.825 / 0.698 |
| k-means, k = 7 (reference) | modulation | 0.160 | -0.000 | 0.271 | 0.001 | 0.363 / 0.163 |
|  | SNR bin | 0.263 | 0.000 | 0.368 | 0.001 | 0.468 / 0.187 |
|  | interference | 0.051 | -0.000 | 0.109 | 0.000 | 0.780 / 0.698 |

Hypothesis on the confirmation corpus: k-means (k by silhouette): **holds**; Gaussian mixture (k by BIC): **does not hold**; k-means, k = 7 (reference): **holds**.
<!-- RESULTS:END -->

## Interpretation

Written after the development run; every number is in the generated block above.

**The hypothesis is supported on validation, more clearly for k-means than for the Gaussian
mixture.**

- **k-means (k by silhouette).** Clusters agree with SNR bin at ARI 0.31 and with modulation at
  ARI 0.17. They do the same on NMI above random: 0.42 against 0.36. The SNR figure varies more
  across seeds (± 0.10), mainly because seed 4 picked k = 4.
- **Gaussian mixture.** It leans the same way, but only narrowly: ARI 0.25 against 0.19, and NMI
  above random 0.42 against 0.40.
- **k-means at k = 7**, the number of classes, gives no advantage to modulation: ARI 0.30 for SNR,
  0.16 for modulation.

Every score sits far above its random baseline, so the clusters are not noise. They are just not
modulation classes.

**On the confirmation corpus the k-means result holds, with a smaller margin, and the Gaussian
mixture's reverses.** The corpus was scored once, after the frozen k was committed.

- **k-means.** ARI 0.25 against SNR bin and 0.18 against modulation, a narrower gap than on
  validation (0.31 against 0.17). NMI above random is 0.37 against 0.34. The k = 7 reference
  holds as well: 0.26 against 0.16.
- **Gaussian mixture.** Its narrow validation lean does not survive: on new recordings its
  clusters follow modulation slightly more than SNR (ARI 0.21 against 0.17).

The pre-stated hypothesis was about k-means, so it stands. The broader claim that "the feature
space is organised by SNR" depends on the method, and a mixture model with full covariances
picks up modulation structure about as readily.

**What the clusters actually are.** The seed-0 table shows the mechanism:

- **Low SNR sorts by noise.** Windows below 5 dB, whatever their modulation, mostly land in two
  large clusters: one holds nearly all the −5 to 0 dB windows, the other about four in five of the
  0 to 5 dB windows. There, noise dominates the
  standardised features.
- **Higher SNR sorts by modulation.** Above 5 dB, clusters become modulation-specific. One is
  almost pure OOK, one pure FSK, one almost pure QPSK, and two
  more hold AM and BPSK together.

So the feature space is organised first by SNR, then by modulation within the high-SNR part.

**Interference barely shapes the clusters:** ARI 0.04 to 0.07. Interferers move a few spectral
features of a few windows, which is not enough to define their own region of feature space. This
matches EXP-004, where an unsupervised detector could not beat a one-feature heuristic.

**Choosing k without labels is weak evidence here.** The silhouette curve is flat, between 0.30
and 0.33 for every k: the windows do not fall into well-separated clumps. BIC was still falling
steeply at k = 14, the largest value tried. The Gaussian mixture would take more components if
allowed, so "k = 14" is the edge of the search, not an optimum. Neither is a defect of the
experiment, but both mean the frozen k should not be read as "the number of signal types".

**What it means for open-set detection.** A new transmitter seen at low SNR would fall into one
of the noise-dominated clusters, and nothing would flag it. Before clustering can find unknown
emitters in recorded data, it needs features that are normalised for SNR, or a per-SNR-band
model.

## Limitations

- Simulated data: the SNR range, the seven classes and the interferers are the simulator's
  choices.
- Distances in a standardised feature space treat every feature as equally important. EXP-008
  shows they are not.
- The SNR and interference labels describe whole recordings; windows inherit them.
