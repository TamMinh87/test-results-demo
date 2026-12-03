# Local workflow. `make demo` = start the stack, run the tests RUNS times, ingest each run.
SHELL := /bin/bash
RUNS ?= 8
BASE_URL ?= http://localhost:8000
export BASE_URL
export RESULTS_DB_URL ?= postgresql://results:results@localhost:$(or $(PG_PORT),5433)/test_results
PY := .venv/bin/python

.PHONY: help up down reset setup test load ingest demo unit lint

help:  ## list targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-8s %s\n", $$1, $$2}'

up:  ## start api, postgres and grafana
	docker compose up -d --build --wait

down:  ## stop the stack (keeps the results volume)
	docker compose down

reset:  ## stop the stack and delete all stored results
	docker compose down -v

setup: .venv node_modules  ## install Python and Node dependencies

.venv: requirements-dev.txt ingest/requirements.txt
	python3 -m venv .venv && .venv/bin/pip install -q --disable-pip-version-check -r requirements-dev.txt
	@touch .venv

node_modules: package.json package-lock.json
	npm ci --no-audit --no-fund
	@touch node_modules

test: setup  ## run Newman + Playwright, JUnit XML goes to results/
	@mkdir -p results && rm -f results/*.xml
	-npm run --silent test:newman
	-npm run --silent test:playwright

load:  ## run the k6 smoke test, JUnit XML goes to results/k6.xml
	@mkdir -p results && rm -f results/k6.xml
	-k6 run -e BASE_URL=$(BASE_URL) load/smoke.js

ingest: setup  ## load every results/*.xml into Postgres as one run
	$(PY) -m ingest --pipeline local --env local results/*.xml

demo: up  ## the whole loop, RUNS times, then print the dashboard URL
	@for i in $$(seq 1 $(RUNS)); do echo "=== run $$i of $(RUNS)"; $(MAKE) --no-print-directory test ingest || exit 1; done
	@echo "Dashboard: http://localhost:$(or $(GRAFANA_PORT),3000)/d/test-results"

unit: setup  ## pytest for the JUnit parser
	$(PY) -m pytest ingest/tests -q

lint: setup  ## typecheck the TS tests and validate azure-pipelines.yml against the Azure schema
	npm run --silent typecheck
	$(PY) scripts/validate_pipeline.py azure-pipelines.yml pipelines/templates/*.yml
