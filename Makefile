# Nanoveris Studio developer tasks. `make check` must pass before every commit.
PY ?= python
NPX ?= npx

.PHONY: check lint test build fixtures qa run

check: lint build test

lint:
	$(PY) -m ruff check backend tools semlab
	node --check desktop/main.cjs
	node --check desktop/preload.cjs
	node --check qa.mjs
	for f in qa/*.js; do node --check $$f || exit 1; done

build:
	$(NPX) esbuild live.jsx --bundle --minify --outfile=dist/app.js --log-level=warning

test:
	cd backend && $(PY) -m pytest -q tests

fixtures:
	cd backend && $(PY) tests/fixtures/make_fixtures.py

# Browser flow test (needs a running server and Playwright): make qa URL=http://127.0.0.1:8000
qa:
	node qa.mjs $(or $(URL),http://127.0.0.1:8000)
	for f in qa/*.js; do echo $$f; URL=$(or $(URL),http://127.0.0.1:8000) node $$f || exit 1; done

run:
	cd backend && $(PY) -m uvicorn server:app --port 8000
