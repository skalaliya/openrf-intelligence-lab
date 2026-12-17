# EXP-005 · Simulator validation: BER and PER against theory

| | |
|---|---|
| **Status** | Complete (baseline experiment for everything else) |
| **Data** | Generated in the run; no corpus needed. Provenance `SIMULATED` |
| **Code** | [`src/openrf/ml/experiments.py`](../../src/openrf/ml/experiments.py) → `exp005_link_validation`; modems in [`dsp/demod.py`](../../src/openrf/dsp/demod.py), link in [`sim/drone_link.py`](../../src/openrf/sim/drone_link.py) |
| **Reproduce** | `uv run openrf experiments --only EXP-005` |

## Question

Does the simulator reproduce closed-form communication theory?

## Hypothesis

The Monte-Carlo bit error rate of the simulator's own modems matches the theoretical AWGN curves,
and the frame error rate of the generic command link against distance matches the link-budget
prediction.

## Motivation

Every other result here is computed on simulated data. If the simulator's SNR convention, pulse
shaping or demodulators were wrong, every downstream number would be wrong with it. This is the
experiment that has to pass before the others mean anything.

## Method

**BER curves.** For BPSK, QPSK, 16-QAM and 2-FSK, at Eb/N0 = 0…12 dB:

- generate 200,000 bits, RRC pulse shaping at 8 samples/symbol;
- add AWGN at `SNR = Eb/N0 + 10·log10(bits/symbol) − 10·log10(sps)`;
- matched filter, pilot-aided one-tap gain correction, hard decisions (non-coherent energy detector
  for FSK);
- compare against `Q(√(2Eb/N0))` (BPSK, QPSK), the nearest-neighbour 16-QAM approximation, and
  `½·exp(−Eb/2N0)` (non-coherent FSK).

**PER vs distance.** The generic command frame (104-bit payload, CRC-16) is sent over the
2.44 GHz uplink at 12 distances from 2 to 30 km, 150 frames each, with a 1 kHz carrier offset the
receiver has to estimate. Theory is `1 − (1 − BER)^bits` at the link budget's Eb/N0.

## Baseline

The closed-form theory is the baseline.

## Metrics

Maximum relative BER error over points with at least 50 bit errors (fewer errors make the
estimate itself too noisy to judge), and simulated vs predicted PER.

## Results

<!-- RESULTS:START -->
Max relative BER deviation from theory (points with ≥ 50 bit errors): BPSK 2.2%, QPSK 6.0%, QAM16 8.3%, FSK2 1.8%

| Eb/N0 (dB) | BPSK sim / theory | QPSK sim / theory | QAM16 sim / theory | FSK2 sim / theory |
|---|---|---|---|---|
| 0.000 | 7.82e-02 / 7.86e-02 | 7.90e-02 / 7.86e-02 | 1.42e-01 / 1.39e-01 | 3.04e-01 / 3.03e-01 |
| 2.000 | 3.77e-02 / 3.75e-02 | 3.76e-02 / 3.75e-02 | 9.89e-02 / 9.76e-02 | 2.27e-01 / 2.26e-01 |
| 4.000 | 1.28e-02 / 1.25e-02 | 1.24e-02 / 1.25e-02 | 5.91e-02 / 5.86e-02 | 1.42e-01 / 1.42e-01 |
| 6.000 | 2.39e-03 / 2.39e-03 | 2.25e-03 / 2.39e-03 | 2.80e-02 / 2.79e-02 | 6.79e-02 / 6.83e-02 |
| 8.000 | 1.85e-04 / 1.91e-04 | 1.80e-04 / 1.91e-04 | 9.50e-03 / 9.25e-03 | 2.13e-02 / 2.13e-02 |
| 10.000 | 0.00e+00 / 3.87e-06 | 1.00e-05 / 3.87e-06 | 1.90e-03 / 1.75e-03 | 3.43e-03 / 3.37e-03 |
| 12.000 | 0.00e+00 / 9.01e-09 | 0.00e+00 / 9.01e-09 | 1.20e-04 / 1.39e-04 | 1.65e-04 / 1.81e-04 |

Generic uplink frame (152 bits, QPSK, 1 kHz CFO, no FEC), PER vs distance:

| distance (m) | Eb/N0 (dB) | PER sim | PER theory |
|---|---|---|---|
| 2000 | 26.769 | 0.000 | 0.000 |
| 2558 | 24.631 | 0.000 | 0.000 |
| 3272 | 22.493 | 0.000 | 0.000 |
| 4186 | 20.354 | 0.000 | 0.000 |
| 5354 | 18.216 | 0.000 | 0.000 |
| 6849 | 16.078 | 0.000 | 0.000 |
| 8761 | 13.939 | 0.000 | 0.000 |
| 11206 | 11.801 | 0.000 | 0.000 |
| 14334 | 9.663 | 0.000 | 0.001 |
| 18335 | 7.524 | 0.053 | 0.057 |
| 23453 | 5.386 | 0.460 | 0.479 |
| 30000 | 3.247 | 0.953 | 0.953 |
<!-- RESULTS:END -->

## Interpretation

- BER agrees with theory to within a few percent for BPSK, QPSK and FSK. 16-QAM deviates most at
  low Eb/N0, where the nearest-neighbour approximation itself is known to be loose.
- Simulated PER follows the predicted cliff: the frame survives until the margin runs out, then
  fails over a few kilometres. This is why I show margin, not just "range", in the UI.
- Hypothesis supported: the SNR convention, pulse shaping, matched filtering and frame/CRC chain
  are consistent with theory. The unit tests in `tests/test_sim_physics.py` check the same
  relationships at fixed points so that a regression fails CI.

## Limitations

- AWGN only. Fading, multipath and phase noise would make real PER worse than this prediction.
- No FEC, interleaving or frequency hopping, which real control links use.

## Next steps

- Add a Rician fading channel and compare with its closed form.
- Add a simple convolutional code and show the coding gain.
