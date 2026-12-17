# ADR 0003 · Split ML data by recording, never by window

**Status:** Accepted

## Context

Models are trained on short windows (4096 samples, 50 % overlap) cut from longer recordings.
Windows of one recording share the emitter, the channel, the impairments and, with overlap, even
the samples themselves.

## Decision

All experiments split with `GroupShuffleSplit` on `recording_id` (60/20/20). Models are selected
on validation, test is used once, and confidence intervals are bootstrapped over test recordings.

## Consequences

- [EXP-002](../../experiments/EXP-002-window-leakage/) measures what this prevents: a random
  window split reports 99.6 % accuracy against 86.2 % for the grouped split, and understates SNR
  error about tenfold.
- Effective sample size is the number of recordings (96 in test), not the number of windows
  (2976), so intervals are honest and wider.
- For recorded data, grouping by recording will not be enough. Captures of the same emitter in the
  same session can leak too, so real data will be grouped by session or device.
