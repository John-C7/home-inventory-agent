.PHONY: install models api web dev build seed context rebuild export restore test typecheck check reset-data

install:            ## install backend and web dependencies
	cd backend && uv sync
	cd web && npm install

models:             ## download the two small models that label photos of clothes on this computer (66 MB, spec 053)
	cd backend && uv run lastseen models

api:                ## run the API (and the built dashboard) on http://127.0.0.1:8000
	cd backend && uv run lastseen serve --port 8000

web:                ## run the dashboard dev server on http://127.0.0.1:5173 (proxies /api to :8000)
	cd web && npm run dev

build:              ## build the dashboard into web/dist (served by `make api`)
	cd web && npm run build

seed:               ## load the sample home into an empty data/ folder
	cd backend && uv run lastseen seed

context:            ## write LASTSEEN.md for your AI assistant (spec 046): ~/LASTSEEN.md, or make context OUT=…
	uv run --project backend lastseen context $(if $(OUT),--out "$(OUT)",)

rebuild:            ## rebuild the SQLite projection from the git world repo
	cd backend && uv run lastseen rebuild

export:             ## write a self-checked backup to ~/lastseen-YYYYMMDD.tar.gz (history, photos, items.csv; spec 035)
	uv run --project backend lastseen export $(if $(OUT),--out "$(OUT)",)

restore:            ## restore a backup into an empty folder and check it: make restore ARCHIVE=~/lastseen-….tar.gz INTO=~/lastseen-restored
	@test -n "$(ARCHIVE)" -a -n "$(INTO)" || { echo "Usage: make restore ARCHIVE=<backup.tar.gz> INTO=<empty folder>"; exit 2; }
	uv run --project backend lastseen restore "$(ARCHIVE)" --into "$(INTO)"

test:               ## backend tests (scenario-tagged) and the web's pure TypeScript tests (vitest)
	cd backend && uv run pytest -q
	npm --prefix web run test

typecheck:
	cd web && npx tsc -b

check: test typecheck   ## everything CI would run (pytest, vitest, tsc, scenario coverage)
	scripts/check-scenarios.sh

reset-data:         ## delete ALL local data (world repo, photos, projection, maps); keeps downloaded models
	@read -p "Delete data/ including your world history? [y/N] " ok && [ "$$ok" = y ] && \
		rm -rf data/world data/blobs data/maps data/config data/lastseen.db*
