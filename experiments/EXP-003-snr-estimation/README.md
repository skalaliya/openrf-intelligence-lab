# EXP-003 · SNR estimation: classical estimators vs learned regression

| | |
|---|---|
| **Status** | Complete |
| **Data** | Simulated corpus, 480 SigMF recordings, provenance `SIMULATED` |
| **Code** | [`src/openrf/ml/experiments.py`](../../src/openrf/ml/experiments.py) → `exp003_snr_estimation`; estimators in [`dsp/measure.py`](../../src/openrf/dsp/measure.py) |
| **Reproduce** | `uv run openrf experiments --only EXP-003` |

## Question

Can a learned regressor estimate SNR better than classical blind estimators across a mix of
modulations?

## Hypothesis

Each classical estimator is accurate only inside its assumptions: M2M4 assumes a constant-envelope
signal, and the PSD split assumes a band-limited signal on a flat noise floor. A model that sees
many features at once should generalise across signal types.

## Motivation

SNR is the most basic quality measure for a received signal, and every later decision (can I
demodulate this, should I trust this classification) depends on it. Classical estimators are
cheap and explainable, so the learned model has to earn its place.

## Dataset

As EXP-001: 480 recordings, grouped 60/20/20 split. The regressor is trained on train +
validation recordings and evaluated on the 96 test recordings.

## Method

- **Mean SNR** (baseline): always predict the training mean.
- **M2M4** moment estimator, computed per window.
- **PSD split**: signal power inside the occupied band vs noise density outside it.
- **PSD split, calibrated**: the same estimator with a linear correction fitted on training data,
  because the raw estimator is referenced to the measurement bandwidth rather than the full band.
  This is the fair classical comparison.
- **Histogram gradient boosting** on all 14 features.

SNR labels are full-band SNR as set by the simulator (see the convention in
[`sim/channel.py`](../../src/openrf/sim/channel.py)).

## Metrics

Mean absolute error in dB on test windows: overall, for true SNR in 0…20 dB, and per modulation.

## Results

<!-- RESULTS:START -->
Mean absolute error in dB on held-out recordings (lower is better).

| estimator | MAE all | MAE 0–20 dB |
|---|---|---|
| mean_snr (baseline) | 7.670 | 5.452 |
| m2m4_moment_estimator (classical) | 7.766 | 7.502 |
| psd_split_estimator (classical) | 3.653 | 3.597 |
| psd_split_calibrated (classical) | 4.004 | 3.630 |
| hist_gradient_boosting | 0.672 | 0.671 |

MAE by modulation:

| modulation | mean_snr | m2m4_moment_estimator | psd_split_estimator | psd_split_calibrated | hist_gradient_boosting |
|---|---|---|---|---|---|
| AM | 6.759 | 8.360 | 1.830 | 3.981 | 0.590 |
| BPSK | 7.156 | 8.099 | 4.586 | 4.708 | 0.756 |
| FM | 6.670 | 3.038 | 2.461 | 4.358 | 0.611 |
| FSK2 | 6.693 | 2.819 | 5.587 | 3.421 | 0.791 |
| OOK | 7.953 | 20.466 | 5.549 | 4.876 | 0.971 |
| QAM16 | 9.075 | 8.053 | 2.630 | 3.215 | 0.386 |
| QPSK | 9.213 | 6.739 | 2.337 | 4.228 | 0.677 |
<!-- RESULTS:END -->

## Interpretation

- M2M4 does no better than predicting the mean. Its constant-envelope assumption breaks for OOK,
  AM and QAM16, and the per-modulation table shows exactly that. It is reasonable only on the
  constant-envelope classes.
- The PSD split is the best classical estimator. Calibration does not help overall because the
  error is not a simple offset: it depends on occupied bandwidth, which varies with samples per
  symbol.
- The learned regressor is far better on these data, so the hypothesis is supported **on
  simulated data**. Part of its advantage is that it learns the simulator's exact SNR convention,
  which a real receiver will not share. That is a reason to be careful, not a result to sell.

## Limitations

- Simulated AWGN only: no fading, phase noise or coloured noise floors, all of which bias PSD
  methods differently from learned ones.
- The model has seen the same impairment distributions in training and test.

## Next steps

- Measure the same estimators on recorded signals with a reference SNR from a calibrated
  attenuator chain (needs H0/H2 hardware).
- Report error as a function of samples per symbol to separate bandwidth effects.
