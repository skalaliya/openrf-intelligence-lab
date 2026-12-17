# Architecture decision records

Short records of decisions that shaped the project: the context, what I chose, and what it costs.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-python-fastapi-react.md) | Python core with FastAPI, React + TypeScript front end | Accepted |
| [0002](0002-sigmf-and-parquet.md) | SigMF `cf32_le` for raw I/Q, Parquet for features | Accepted |
| [0003](0003-grouped-splits.md) | Split ML data by recording, never by window | Accepted |
| [0004](0004-receive-only-first.md) | Receive-only hardware first; no transmit capability | Accepted |
| [0005](0005-browser-engine-port.md) | Port the simulator to TypeScript for a static demo, guarded by parity tests | Accepted |
| [0006](0006-own-sigmf-implementation.md) | Small in-house SigMF reader/writer instead of the `sigmf` package | Accepted |
