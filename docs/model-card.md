# Model card: raw-I/Q ResNet with frequency-shift augmentation

The lab's best modulation classifier, selected in
[EXP-010](../experiments/EXP-010-closing-the-gaps/). Every figure below comes from that
experiment's committed [`results.json`](../experiments/EXP-010-closing-the-gaps/results.json),
and each one names the data it was measured on. `tests/test_model_card.py` fails if a figure here
stops matching the results.

**Simulated data only.** Nothing on this page says how the model performs on recorded signals.

## What it does

The model reads one window of complex baseband samples and names its modulation family. It can
choose only one of seven: AM, BPSK, FM, FSK2, OOK, QAM16 or QPSK.

| | |
|---|---|
| **Input** | 4096 complex samples (4.1 ms at 1 MS/s), passed as two channels (I and Q) |
| **Output** | One of 7 modulation labels, with a softmax score for each |
| **Architecture** | 1-D residual CNN with global pooling (`IQResNet`, `src/openrf/ml/deep.py`), 552,647 parameters |
| **Training** | AdamW with a one-cycle schedule, peak learning rate 0.002, weight decay 1e-4, batch size 64, at most 20 epochs. It stops early on 15% of the training recordings, which are held out for that. |
| **Augmentation** | Each training window gets a random carrier phase and a random frequency shift of up to ±0.15 cycles per sample (±150 kHz at 1 MS/s). Nothing else is synthesised. |
| **Versions** | Five models, one per development re-split (seeds 0–4). Each checkpoint is frozen and hashed in `results.json` under `decision.checkpoints`. |

## How it was chosen

- **Comparison.** EXP-010 trained seven arms on five train/validation re-splits of the 384
  development recordings:
  - two SVMs on engineered features;
  - a spectrogram CNN;
  - a spectrogram CNN fused with cumulant features;
  - three raw-I/Q ResNets: plain, with CFO-corrected input, and with frequency-shift augmentation.
- **What was fixed beforehand.** The comparisons and the success thresholds were committed before
  the run.
- **Confirmation.** The frozen checkpoints were then scored once on a confirmation corpus: 480
  recordings generated separately and never used for development.
- **Why this model.** It scored highest both on validation and on confirmation. The main test split
  was not used.

**Caveat on the comparison.** The success threshold for this model (P3) was set against the
13-feature SVM, but no paired test against that SVM was pre-registered. The confirmation figures
below are for the frozen models, so they are clean. Its lead over the SVM is a reading of two
separate intervals, not a pre-registered test.

## Performance

| Measured on | Accuracy | Notes |
|---|---|---|
| Validation, 5 re-splits | **94.8 %** ± 2.7 (range 90.6 – 98.0 %) | Mean ± sd over the five seeds' models |
| Confirmation corpus, scored once | **94.6 %** (95 % CI 93.3 – 95.9 %) | 480 new recordings. Correctness per window, averaged over the five models; recording-level bootstrap interval. |
| For comparison: 13-feature SVM, confirmation | 87.8 % (95 % CI 85.4 – 90.0 %) | The frozen EXP-008 configuration |

**Recall per class**, confirmation corpus (mean over the five models):

| AM | BPSK | FM | FSK2 | OOK | QAM16 | QPSK |
|---|---|---|---|---|---|---|
| 1.00 | 0.90 | 0.97 | 0.93 | 0.99 | 0.98 | 0.87 |

**Accuracy by SNR**, validation (five re-splits pooled):

| SNR (dB) | −5 to 0 | 0 to 5 | 5 to 10 | 10 to 15 | 15 to 20 | 20 to 25 |
|---|---|---|---|---|---|---|
| Accuracy | 82.1 % | 93.3 % | 97.8 % | 98.9 % | 96.2 % | 98.1 % |

The Research page shows the confusion matrix and the SNR curves for every arm.

## Known failure modes

- **BPSK windows read as QPSK.** This is the largest single error: 12.3 % of BPSK validation
  windows. The cause has not been established. One candidate is a residual carrier offset, which
  spreads BPSK's two points around the circle so they can look like four; that is a hypothesis
  for a later experiment, not a finding.
- **QPSK confused with 16-QAM and BPSK.** 6.0 % of QPSK validation windows are called 16-QAM and
  5.0 % are called BPSK.
  - This is the pair that defeated the spectrogram models, because the two share a power spectrum.
  - This model reduces that confusion but does not remove it. QPSK has the lowest recall of the
    seven classes (0.87 on confirmation).
- **Low SNR.** Below 0 dB, accuracy falls to 82.1 %.
- **Carrier offset beyond ±150 kHz.** The augmentation range was set to exactly the range the
  simulator draws, so a real receiver's tuning error outside it is untested. Size the
  augmentation to the receiver's actual tolerance before training on recordings.
- **Closed set.** The model always answers with one of the seven labels and has no way to reject
  an input. An unknown signal, noise alone, or two overlapping signals will still get one of
  these labels.
- **Simple analogue signals.** Every simulated AM and FM recording carries the same two-tone
  message, not speech or music. That makes the two classes easier than real broadcasts, and
  probably helps explain their high recall.
- **Simulated impairments only.** The model has never seen:
  - real multipath or fading;
  - real oscillator drift;
  - the spurs, images or harmonics of an actual front end;
  - signals other than the simulator's seven.

## Intended use

- **Intended:** research and teaching on the lab's simulated corpus. That means comparing
  feature-based and learned classifiers, studying what an augmentation buys, and serving as a
  baseline for the first recorded-data experiments.
- **Not intended:** identifying real emitters, detecting or tracking drones in the field, or any
  operational, security or safety decision. Its performance on recorded RF is unknown.

## Receive-only boundary

The model only labels the modulation family of a window it is given.

- **No content.** It does not demodulate, decode or store the content of a transmission.
- **No device identification.** It does not identify a device, operator or protocol, and it
  touches no proprietary or encrypted drone protocol.
- **No transmit path.** OpenRF has none (see [safety](safety.md)). `/api/health` reports
  `transmit_capability: false`.

## Reproducing it

```bash
uv sync --group dl
uv run openrf corpus && uv run openrf pipeline            # simulated corpus and feature tables
uv run openrf experiments --only EXP-010                  # five seeds × seven arms (~2.5 h on Apple MPS)
uv run openrf experiments --only EXP-010 --diagnostics    # confusion matrices and SNR curves, validation only
```

- **Checkpoints are not committed.** They are written to `data/models/EXP-010/`, which is
  generated data and is not committed.
- **GPU retraining is not bit-for-bit.** Training on a GPU (Apple MPS) is not bit-reproducible, so
  a rerun gives new checkpoints with numbers close to these, not identical.
- **Re-scoring is exact.** `--diagnostics` re-scores the frozen checkpoints and refuses to write
  anything unless every recorded per-seed accuracy is reproduced.
