# EXP-004 · Interference-like pattern detection without decoding

| | |
|---|---|
| **Status** | Complete. **Hypothesis not supported** (negative result) |
| **Data** | Simulated corpus, 480 SigMF recordings, provenance `SIMULATED` |
| **Code** | [`src/openrf/ml/experiments.py`](../../src/openrf/ml/experiments.py) → `exp004_interference_detection` |
| **Reproduce** | `uv run openrf experiments --only EXP-004` |

## Question

Can windows that contain an added interferer be flagged from spectral and statistical features
alone, without decoding anything and without labels?

## Hypothesis

An isolation forest trained only on clean training windows flags interference better than a
simple spectral-peak heuristic.

## Motivation

A monitoring station should notice when something unusual appears in a band, without knowing in
advance what it is and without demodulating anyone's traffic. Unsupervised anomaly detection is
the natural tool, and I wanted to know whether it beats a heuristic an engineer would write in
five minutes.

## Dataset

As EXP-001. In 30 % of recordings an interferer is added 250…450 kHz away from the signal, at
−12…+6 dBc: a CW tone, a narrowband signal or a burst. 2976 test windows.

## Method

All four detectors produce a score per window. For each, the threshold that maximises F1 on the
**validation** recordings is frozen and then applied to test.

1. `peak_to_median_db` heuristic: no training.
2. `spectral_peaks` count heuristic: no training.
3. Isolation forest on all 14 features, fitted on **clean training windows only** (unsupervised).
4. Supervised gradient boosting with labels: a reference upper bound, not the main claim.

## Metrics

ROC-AUC (threshold-free), and F1, precision and recall at the frozen threshold. Isolation-forest
recall per interferer type.

## Results

<!-- RESULTS:START -->
Test positive rate (windows with an injected interferer): 0.27. Thresholds are tuned on validation (max F1) and frozen for test.

| detector | ROC-AUC | F1 | precision | recall |
|---|---|---|---|---|
| peak_to_median_db (heuristic) | 0.617 | 0.434 | 0.341 | 0.598 |
| spectral_peaks count (heuristic) | 0.717 | 0.566 | 0.553 | 0.578 |
| isolation_forest (unsupervised, clean-only) | 0.699 | 0.505 | 0.352 | 0.895 |
| gradient_boosting (supervised reference) | 0.807 | 0.674 | 0.784 | 0.591 |

Isolation-forest recall by interferer type: burst: 0.77, cw: 1.00, narrowband: 1.00
<!-- RESULTS:END -->

## Interpretation

- The isolation forest **does not** beat the spectral-peak count on ROC-AUC, so the hypothesis is
  not supported. I am reporting this as it came out.
- It does catch CW and narrowband interferers reliably and most bursts. The problem is false
  alarms: the natural variety of clean signals in the corpus (seven modulation families, three
  symbol rates, a wide SNR range) already looks anomalous to a model that only knows "normal" from
  training, so precision is low.
- Supervised boosting does best, as expected with labels, but it only recognises the interferer
  types it was trained on, which is the opposite of what a monitoring station needs.

## Limitations

- The interferers are synthetic and few in kind.
- Features were designed for modulation recognition, not for anomaly detection.

## Next steps

- Condition the anomaly model on the expected band occupancy (an anomaly relative to *this*
  channel's usual content, not to all signals).
- Use features localised in frequency, such as residual power after notching the main signal,
  instead of whole-window statistics.
- Compare with a spectrogram autoencoder once recorded data exists.
