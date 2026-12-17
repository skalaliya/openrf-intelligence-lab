# ADR 0002 · SigMF `cf32_le` for raw I/Q, Parquet for features

**Status:** Accepted

## Context

Raw I/Q is large, binary and meaningless without its sample rate, centre frequency and capture
conditions. Features are small, tabular and queried by column. CSV is neither compact nor typed.

## Decision

- Raw recordings are **SigMF**: a `.sigmf-data` file of interleaved samples and a JSON
  `.sigmf-meta` file with `core:` fields and an `openrf:` extension (provenance, scenario labels,
  simulator settings).
- The default datatype is **`cf32_le`** (complex float32, 8 bytes per sample). It is what
  SDR software produces after conversion and can be memory-mapped straight into NumPy.
- Features and per-recording tables are **Parquet** (columnar, typed, compressed). A 500-row CSV
  sample is also exported for people who want to look without tooling.

## Consequences

- At 1 MS/s, `cf32_le` is 8 MB/s, about 29 GB per hour. Raw data is therefore not committed and
  is regenerated from the seed. Real captures would be stored as `ci16_le` (half the size) where
  the ADC has 16 bits or fewer.
- Labels travel inside the metadata, so they cannot be lost or mismatched by renaming files.
- HDF5 would also work for many small arrays with shared metadata, but SigMF is the format the
  open SDR community reads.
