# ADR 0006 · Small in-house SigMF reader/writer

**Status:** Accepted

## Context

The official `sigmf` Python package exists and is the reference implementation. I need a small
subset: write `cf32_le` with core fields, captures and annotations; read `cf32_le`, `ci16_le` and
`cu8` with memory mapping; and attach a project namespace.

## Decision

`openrf.io.sigmf` implements that subset in about 200 lines with no extra dependency. Files follow
SigMF 1.0 field names, so they open in other SigMF tools.

## Consequences

- I understand and control exactly what is written, including the SHA-512 and the `openrf:`
  namespace, and the format is covered by round-trip tests.
- The project does not get full spec validation for free. If recordings are ever published, they
  will be checked with the official validator first.
