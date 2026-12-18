# Contributing

Thanks for your interest. OpenRF is a personal research project, but issues, corrections and
pull requests are welcome, especially fixes to the physics, the DSP and the documentation.

## Ground rules

- **Receive-only.** Contributions that add transmission, jamming, spoofing, interception of
  private communications, decoding or imitation of proprietary drone protocols, or control of
  third-party devices will not be accepted. See [docs/safety.md](docs/safety.md).
- **Honest data.** Never present simulated data as measured. New sources must set provenance, and
  hardware results need the raw data and the measurement method.
- **Evidence for claims.** A change to a model or estimator should come with a test against theory
  or a reference value.

## Development setup

You need [uv](https://docs.astral.sh/uv/), Node.js 22 (or 20.19+) and about 2 GB of disk; no GPU
or radio. Details: [what you need](README.md#try-it-what-you-need).

```bash
uv sync                           # Python 3.12 environment from uv.lock
cd web && npm ci && cd ..         # web app dependencies
make check                        # lint, types and tests for both
```

Without `make`, the equivalent commands are in the [Makefile](Makefile).

Optionally, run the same ruff checks as `make lint` on every commit:

```bash
uvx pre-commit install            # hooks from .pre-commit-config.yaml, ruff pinned by uv.lock
```

## Before you open a pull request

- `uv run ruff check . && uv run ruff format --check .`
- `uv run mypy src`
- `uv run pytest` (add `-m "not dl"` to skip the PyTorch tests if you have not run `uv sync --group dl`,
  and `-m "not e2e"` to skip the ~20 s end-to-end chain)
- `cd web && npm run typecheck && npm run lint && npm test && npm run build`
- `make e2e` for a change that touches the API, the exporter or a page: it runs the CLI chain in a
  temporary directory, then Playwright against the static build and against `openrf serve`
- If you changed physics shared by Python and the browser engine, regenerate the parity fixtures
  (`uv run python scripts/gen_parity_fixtures.py`) and make sure the Vitest parity suite passes.
- If you changed an experiment, rerun it (`uv run openrf experiments --only EXP-00X`) and commit
  the regenerated results. Do not edit the generated results blocks by hand.

## Experiments

New experiments follow the template in [experiments/REGISTER.md](experiments/REGISTER.md):
question, hypothesis, baselines, a split by recording, and limitations. Negative results are
welcome.

## Commit messages

Imperative mood, short summary line ("Add Gardner timing recovery"), with a body explaining why
when it is not obvious.
