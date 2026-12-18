# EXP-007 · Deep learning on raw I/Q and spectrograms vs engineered features

| | |
|---|---|
| **Status** | Complete. Hypothesis 1 **not supported**; hypothesis 2 **partly supported** |
| **Data** | Simulated corpus, 480 SigMF recordings, provenance `SIMULATED` |
| **Code** | [`src/openrf/ml/deep.py`](../../src/openrf/ml/deep.py) → `exp007_deep_learning` |
| **Reproduce** | `uv sync --group dl && uv run openrf corpus && uv run openrf pipeline && uv run openrf experiments --only EXP-007` |

## Question

Does a convolutional network that learns its own features from the signal beat the 14 hand-built
features of EXP-001 at classifying seven modulation families on recordings it has never seen?
And does it matter whether the network sees the raw I/Q samples or a spectrogram image?

## Hypothesis

Stated before the run:

1. A 1-D residual CNN on raw I/Q **matches or beats** the EXP-001 SVM, with the largest gain at
   low SNR, where hand-built statistics become noisy.
2. A 2-D CNN on a log-magnitude spectrogram does well on the classes that differ in spectral
   shape (FSK, OOK, AM, FM) but **struggles to separate BPSK, QPSK and 16-QAM**, because a
   magnitude spectrogram throws away the phase that distinguishes them.

## Motivation

EXP-001 deliberately started with features I can explain on a whiteboard. The obvious question a
reviewer asks next is whether that was leaving accuracy on the table. Deep networks are the
standard answer in the modulation-recognition literature, but published numbers usually come from
random splits of RadioML, where windows of the same transmission sit on both sides of the split
(EXP-002 shows how much that inflates results). This experiment answers the question honestly,
on the same grouped split and the same test windows as the feature models.

## Why not a public dataset

I considered downloading RadioML 2016.10a / 2018.01a from Kaggle or Hugging Face and decided
against it for this experiment:

- **Licence.** RadioML is CC BY-NC-SA (non-commercial, share-alike); this repository is Apache-2.0
  with CC BY 4.0 data.
- **No grouping key.** The public files do not identify which transmission a frame came from, so a
  leakage-free split like EXP-001's is not possible.
- **Different impairment model.** Results would not be comparable with the rest of the lab.

A public benchmark remains useful as an *external* check, and is listed under next steps.

## Dataset

As EXP-001: 480 recordings, 4096-sample windows with 50 % overlap, split 60/20/20 by recording
with the same seed, so the train, validation and test windows are identical to EXP-001. The
networks read the windows straight from the SigMF files, cleaned exactly as the feature pipeline
cleans them (non-finite samples replaced, DC removed), then scaled to unit RMS.

## Method

| Model | Input | Architecture |
|---|---|---|
| `iq_resnet` | Raw I/Q, 2 × 4096 | 1-D ResNet: stride-2 stem, five residual blocks (kernel 7, 32→128 channels), global average + max pooling, linear head |
| `spectrogram_cnn` | log \|STFT\|, 64 × 127 (Hann, 64-point, hop 32) | Three conv blocks (16→64 channels) with max pooling, global average + max pooling, linear head |

Training: AdamW (lr 2 × 10⁻³, weight decay 10⁻⁴), one-cycle schedule, batch 64, label smoothing
0.05, up to 20 epochs with early stopping (patience 6) on validation accuracy; the best
validation checkpoint is kept. The only augmentation is a random carrier-phase rotation of each
training window, because a receiver never knows absolute phase. CPU only, fixed seeds.

## Baselines

The EXP-001 SVM (RBF, C = 10) on the 14 engineered features, retrained on the same split. Its
test accuracy reproduces EXP-001 exactly. Trivial and expert baselines are in EXP-001.

## Metrics

Window-level test accuracy with a 95 % bootstrap interval over test recordings; recording-level
accuracy (majority vote); macro-F1; accuracy by SNR bin; recall per class; and the **paired**
accuracy difference against the SVM on the same test windows, with its own recording-level
bootstrap interval. Training time, parameter count and inference time are reported, because cost
is part of the answer.

## Results

<!-- RESULTS:START -->
Same recording-grouped split as EXP-001: train 288 recordings / 8928 windows, val 96 recordings / 2976 windows, test 96 recordings / 2976 windows.

| model | input | parameters | val acc | test acc | 95% CI | per recording | macro-F1 |
|---|---|---|---|---|---|---|---|
| svm_features (EXP-001 reference) | 14 engineered features | – | 0.877 | 0.853 | 0.789–0.908 | 0.865 | 0.851 |
| iq_resnet | raw I/Q, 2 x 4096 | 552,647 | 0.858 | 0.754 | 0.681–0.824 | 0.792 | 0.764 |
| spectrogram_cnn | log-magnitude STFT, 64 x 127 | 72,919 | 0.955 | 0.911 | 0.864–0.952 | 0.927 | 0.911 |

Selected deep model on validation: **spectrogram_cnn**. Paired difference against the SVM on the same test windows: +0.057 (95% CI -0.006 to +0.129, bootstrap over test recordings).

Accuracy by SNR bin (test windows):

| SNR bin (dB) | svm_features (EXP-001 reference) | iq_resnet | spectrogram_cnn |
|---|---|---|---|
| (-5, 0] | 0.757 | 0.606 | 0.820 |
| (0, 5] | 0.888 | 0.653 | 0.963 |
| (5, 10] | 0.889 | 0.860 | 1.000 |
| (10, 15] | 0.796 | 0.970 | 0.895 |
| (15, 20] | 0.886 | 0.662 | 0.941 |
| (20, 25] | 0.970 | 0.987 | 0.898 |

Recall per class (test windows):

| class | svm_features (EXP-001 reference) | iq_resnet | spectrogram_cnn |
|---|---|---|---|
| AM | 1.000 | 0.900 | 1.000 |
| BPSK | 0.918 | 0.516 | 0.977 |
| FM | 0.645 | 0.841 | 1.000 |
| FSK2 | 0.881 | 0.509 | 0.998 |
| OOK | 0.895 | 0.957 | 1.000 |
| QAM16 | 0.928 | 0.754 | 0.806 |
| QPSK | 0.688 | 0.930 | 0.602 |

Cost on CPU (2 threads, PyTorch 2.16.0+cpu):

| model | fit (s) | best epoch / run | inference (ms per window) |
|---|---|---|---|
| svm_features (EXP-001 reference) | 0.500 | – / – | – |
| iq_resnet | 585.700 | 7 / 13 | 1.350 |
| spectrogram_cnn | 941.700 | 15 / 20 | 1.990 |
<!-- RESULTS:END -->

## Interpretation

**The spectrogram CNN is the most accurate model in the lab so far, but not by a margin I can
claim yet.** It reaches 91.1 % on test windows (92.7 % per recording) against 85.3 % for the SVM.
The paired difference is +5.7 points, but its 95 % interval (−0.6 to +12.9) still crosses zero:
with 96 test recordings, this is a promising result, not a proven one.

**Hypothesis 2 was right about the mechanism and wrong about the scale.** Of the spectrogram
CNN's 265 test errors, 226 are QPSK and 16-QAM mistaken for each other. Those two have the same
power spectrum and differ only in phase and amplitude structure, which a magnitude spectrogram
throws away. I expected BPSK to suffer too, but it scores 97.7 %: a BPSK signal is real-valued
before the carrier offset, so every short-time spectrum is mirror-symmetric about the carrier,
and the network learns that symmetry. Everything else (AM, FM, FSK, OOK) is essentially perfect,
including FM, where the SVM managed only 64.5 %.

**Hypothesis 1 was wrong.** The raw-I/Q ResNet scored 75.4 %, significantly *worse* than the
SVM (paired difference −9.9 points, 95 % CI −18.8 to −0.9). Its errors point to one cause:
carrier offset. With offsets of up to ±150 kHz, a CNN on raw samples has to learn frequency-shift
invariance from 288 recordings, and it largely failed. It confuses BPSK with QPSK and FSK with FM
and QPSK, which are the pairs a frequency offset blurs. The spectrogram network gets that
invariance for free, because an offset only slides the image up or down and global pooling
ignores position. It is the same lesson as EXP-001 v1, where carrier offset destroyed the first
version of the cumulant features: **build the invariances you know about into the
representation instead of hoping the model learns them.** The ResNet's validation accuracy was
also unstable from epoch to epoch, another sign it was fitting recording-specific detail.

**Cost matters.** The SVM trains in half a second; the networks took 10 to 16 minutes on a
two-core CPU, with inference at 1–2 ms per window. Both are fine for a monitoring station, but
the feature model remains the better tool for fast iteration.

**What I would do next.** The two approaches fail in complementary places. The spectrogram CNN
cannot separate QPSK from 16-QAM, and the fourth-order cumulant `c42` was designed for exactly
that (theoretical values 1 and 0.68). A fused model that adds the engineered cumulants to the
CNN's pooled features is the obvious next experiment.

## Limitations

- Simulated data only. A network can learn quirks of the simulator that hand-built features
  ignore, so a deep-learning advantage here may shrink on real captures (EXP-006).
- One seed and one architecture per input type, with no hyperparameter search; the numbers are a
  reasonable lower bound for each family, not its best possible result.
- 288 training recordings is small for deep learning. More recordings would likely help the
  networks more than the SVM.

## Next steps

- Repeat on recorded captures once the H0 receiver is validated (EXP-006).
- External check on RadioML 2018.01a, kept out of the repository because of its licence.
- Fuse the spectrogram CNN with the cumulant features `c20`, `c40` and `c42` to recover QPSK
  vs 16-QAM.
- Give the raw-I/Q network frequency-offset invariance (coarse CFO correction before the
  network, or frequency-shift augmentation) and re-test hypothesis 1.
- Seed-to-seed variance (five seeds) to tighten the interval on the +5.7-point gain, and a
  learning curve over training-set size.
- Show the EXP-007 results on the lab's Research page.
