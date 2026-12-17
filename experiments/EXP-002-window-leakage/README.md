# EXP-002 · Data leakage from overlapping windows

| | |
|---|---|
| **Status** | Complete |
| **Data** | Simulated corpus, 480 SigMF recordings, provenance `SIMULATED` |
| **Code** | [`src/openrf/ml/experiments.py`](../../src/openrf/ml/experiments.py) → `exp002_leakage` |
| **Reproduce** | `uv run openrf experiments --only EXP-002` |

## Question

How much does a window-level random train/test split overstate performance compared with a split
by recording?

## Hypothesis

Windows cut from one recording share the emitter, the channel and (with 50 % overlap) even
samples. A random window split lets the model memorise recordings, so it inflates scores
substantially, most of all for targets that are constant within a recording, such as SNR.

## Motivation

This is the mistake I most wanted to make visible. It appears in RF papers, in time-series
forecasting and in sensor ML generally: the test set looks independent but is not. Getting the
split right matters more than picking the model.

## Dataset

The same feature table as EXP-001 (14,880 windows from 480 recordings, 50 % overlap).

## Method

For 5 seeds:

1. **Random split**: `train_test_split` over windows (80/20), ignoring recording.
2. **Grouped split**: train + validation recordings vs test recordings (`GroupShuffleSplit`).
3. Train an identical random forest on each (modulation classification and SNR regression).
4. Count how many test recordings also contribute windows to training under the random split.

## Baseline

The grouped split is the baseline: it is the honest estimate of performance on a new recording.

## Metrics

Classification accuracy, SNR mean absolute error (dB), fraction of test recordings present in
training. Mean ± sample standard deviation over seeds.

## Results

<!-- RESULTS:START -->
Random forest, 5 seeds (mean ± sample std). Windows overlap by 50%.

| task | random window split (leaky) | recording-grouped split |
|---|---|---|
| modulation accuracy | 0.996 ± 0.002 | 0.862 ± 0.040 |
| SNR MAE (dB) | 0.08 ± 0.01 | 0.85 ± 0.14 |

With the random split, 100% of test recordings also contribute windows to training.
<!-- RESULTS:END -->

## Interpretation

- The random split reports near-perfect accuracy because every test recording is also in
  training. The model is recognising recordings, not modulations.
- SNR regression is the starkest case: SNR is constant within a recording, so with a random split
  the forest only needs to recognise which recording a window came from to know its label. The
  error falls by roughly a factor of ten, and none of that gain is real.
- Hypothesis supported. Every other experiment in this repository uses the grouped split.

## Limitations

- Shown on simulated data and one model family. The size of the gap depends on how similar
  windows within a recording are, so real recordings could show a larger or smaller effect.
- Grouping by recording is necessary but may not be enough for real data: two recordings of the
  same emitter on the same day can also leak. Real data will need grouping by session or device.

## Next steps

- Group by emitter and session as well as recording for recorded data.
- Add a time-based split (train on earlier captures, test on later ones) once recordings exist.
