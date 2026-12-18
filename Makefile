# Common tasks. Run `make help` for the list.
.PHONY: help install check lint typecheck test web-check e2e data confirm experiments features clusters fusion bom deep serve dev parity clean

help:            ## list targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

install:         ## install Python (incl. CPU PyTorch) and web dependencies
	uv sync --group dl
	cd web && npm ci

lint:            ## ruff lint + format check
	uv run ruff check .
	uv run ruff format --check .

typecheck:       ## mypy (strict)
	uv run mypy src

test:            ## Python tests
	uv run pytest

web-check:       ## web typecheck, lint, tests and build
	cd web && npm run typecheck && npm run lint && npm test && npm run build

e2e:             ## browser end-to-end: CLI chain in a temp dir, then Playwright on the static build and the live API
	cd web && npx playwright install chromium && npm run e2e

check: lint typecheck test web-check  ## lint, types and tests (CI also runs `make e2e`)

data:            ## generate the simulated corpus and run the pipeline
	uv run openrf corpus
	uv run openrf pipeline

confirm:         ## generate the held-out confirmation corpus into data/confirm (refuses to overwrite)
	uv run openrf confirm-corpus

experiments:     ## run EXP-001..005 (fast) and export results to the web app; see `make deep` for EXP-007 `make features` for EXP-008 `make clusters` for EXP-009 and `make fusion` for EXP-010
	uv run openrf experiments
	uv run openrf export-web

features:        ## run EXP-008 on validation (~5 min); then `make confirm` and `uv run openrf experiments --only EXP-008 --confirm`
	uv run openrf experiments --only EXP-008

clusters:        ## run EXP-009 on validation (~4 min); then once: `uv run openrf experiments --only EXP-009 --confirm`
	uv run openrf experiments --only EXP-009

bom:             ## check docs/hardware/bom.csv and regenerate the totals in 05-bill-of-materials.md
	uv run openrf bom

fusion:          ## run EXP-010 (fusion + offset-invariant CNNs, 5 seeds; ~2.5 h on Apple MPS); then once: `uv run openrf experiments --only EXP-010 --confirm`
	uv run openrf experiments --only EXP-010

deep:            ## run EXP-007 (CNNs on raw I/Q and spectrograms; ~30 min on a laptop CPU)
	uv run openrf experiments --only EXP-007
	uv run openrf export-web

parity:          ## regenerate Python -> TypeScript parity fixtures
	uv run python scripts/gen_parity_fixtures.py

serve:           ## build the web app and serve it with the Python engine on :8000
	cd web && npm run build
	uv run openrf serve

dev:             ## API on :8000 and Vite dev server on :5173 (two processes)
	uv run openrf serve & cd web && npm run dev

clean:           ## remove generated data and build output
	rm -rf data/raw/* data/interim/* data/processed/* web/dist
