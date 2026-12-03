# test-results-demo

API test automation whose results go into **PostgreSQL** and show up as trends on a **Grafana** dashboard, with **Azure DevOps** running it all on a schedule or on demand.

The test reports (Newman, Playwright and k6 JUnit XML) are kept as pipeline artifacts, like most setups. They are also parsed by a small Python script and stored as rows. That makes questions like "which tests are flaky?" or "is the suite getting slower?" a SQL query instead of a hunt through old artifacts.

![Grafana dashboard, top: run stats, pass rate per run, flaky tests](docs/dashboard.png)
![Grafana dashboard, bottom: top 5 slowest tests, recent failures](docs/dashboard-2.png)
<sub>Dashboard after `RUNS=12 make demo` (180 tests per run).</sub>

## Architecture

```
                    ┌──────────────── Azure DevOps (azure-pipelines.yml) ────────────────┐
 schedule (02:00) ─►│ Build          Test (parallel jobs)              Ingest             │
 push to main     ─►│ npm ci         Newman ──► JUnit XML ─┐           python -m ingest   │
 manual + params  ─►│ tsc, pytest    Playwright ► JUnit XML ├─ artifacts ──────┐          │
                    │ YAML schema    k6 (opt.) ─► JUnit XML ─┘  + Tests tab    │          │
                    └──────────────────────────────────────────────────────────┼──────────┘
                                                                               ▼
   FastAPI app (api/)  ◄── tests call it            PostgreSQL: runs, test_results
   started on the agent in Docker                              │ read-only login
                                                               ▼
                                                     Grafana (provisioned as code)
                                                     pass rate, flaky, slowest, failures
```

| Folder | What it is |
| --- | --- |
| `api/` | Small FastAPI app used as the system under test: users (paging, sorting, filtering, PATCH, admin/viewer roles, idempotent create), orders and a report. It has one deliberately flaky endpoint (`/orders/latest`, fails at `FLAKY_RATE`), one slow endpoint that now and then misses its 1 s budget (`/reports/summary`) and one planted bug (BUG-101). |
| `postman/` | Postman collection, environment, and a CSV data file for data-driven boundary tests. |
| `scripts/run-newman.sh` | Runs the collection with the JUnit and htmlextra reporters. |
| `playwright/` | Playwright API tests in TypeScript (no browser needed), JUnit and HTML reporters. |
| `load/smoke.js` | Optional k6 smoke test. Its thresholds are written out as JUnit, so they land in the same DB. |
| `ingest/` | Python 3: JUnit XML parser, CLI that writes one run to Postgres, SQL schema, pytest tests. |
| `grafana/` | Datasource and dashboard provisioned from files. Nothing is set up by hand in the UI. |
| `db/` | Creates the read-only `grafana_reader` role. |
| `azure-pipelines.yml`, `pipelines/templates/` | The pipeline and its reusable step templates. |

## Run it locally

Needs Docker, Node 20+, Python 3.10+ and `make`. k6 is optional.

```bash
make demo
```

That one command:
1. starts the API, Postgres and Grafana (`docker compose up -d --build --wait`)
2. installs npm and pip dependencies on first use
3. runs Newman and Playwright 8 times (`RUNS=20 make demo` for more), and after each run ingests the JUnit files as one row in `runs`

Then open <http://localhost:3000/d/test-results>. Anonymous viewing is on; the admin login is `admin` / `admin`.

Other targets (`make help` lists them):

| Command | Does |
| --- | --- |
| `make up` / `make down` / `make reset` | start the stack / stop it / stop it and delete stored results |
| `make test` | run Newman and Playwright once, writing JUnit XML to `results/` |
| `make ingest` | store everything in `results/*.xml` as one run |
| `make test load ingest` | one run that includes the k6 smoke test |
| `make unit` | pytest for the parser |
| `make lint` | typecheck the Playwright tests and validate the pipeline YAML against the Azure Pipelines schema |

HTML reports land in `reports/newman/` and `reports/playwright/`.
Ports can be moved with `API_PORT`, `PG_PORT` (default 5433) and `GRAFANA_PORT`. Use `FLAKY_RATE=0 make up` for a stack with no flaky endpoint.

## What the tests cover

Each run produces **180 test results**: 126 from Newman (39 requests, plus 20 data-driven create cases) and 54 from Playwright (5 spec files). Two of them fail on every run because of open bugs, and a few more fail now and then because of the flaky endpoints, so the pass rate sits around 98-99% rather than at a suspicious 100%.

- **CRUD:** create a user and fetch it back, partial update with PATCH (only the fields sent change), delete and confirm it is gone.
- **Paging, sorting, filtering:** page 2 continues after page 1, sort by `id`/`name`/`age` in both directions, name filter (case-insensitive contains), `min_age`, a filter that matches nothing, and the same checks on orders by status.
- **Auth and roles:** no key or an unknown key (401), the viewer role (403), the admin role (204).
- **Negative:** unknown user or order (404), non-numeric id, unsupported sort field, unknown order status (422), duplicate email on create and on update (409, ignoring case), a missing required field.
- **Boundary:** `limit` 0/1/50, `page` 0, age 0/-5/17/18/120/121 and 30.5, name 1/50/51 characters, empty name, emails without a domain dot or with a space. The Newman ones are data-driven from `postman/data/create-users.csv`, one iteration per row.
- **Contract:** JSON schema of a user (no extra fields) and of the list response, the shape of 404/405/422 error bodies, malformed JSON, `X-Request-ID` echoed or generated, `/health` reports a version.
- **Idempotency:** retrying a create with the same `Idempotency-Key` returns the same user and marks the response as replayed. Reusing the key with a different body is a 409.
- **Known bug, triaged:** `GET /users?limit=51` should be 422 but returns 200 (BUG-101). Playwright marks it with `test.fail()`, so the suite stays green while the bug is open and goes red when the bug is fixed, which is the reminder to remove the marker.
- **Open bugs, not triaged yet:** the API accepts a whitespace-only name (BUG-102, a Newman CSV row) and a PATCH with an empty body (BUG-103, Playwright). Both tests fail on every run, which is what an untriaged product bug should look like: a red build and a row in "Recent failures" until someone decides what to do with it.
- **Flaky:** `GET /orders/latest` fails about 25% of the time, and `/reports/summary` goes over its 1 s budget about 1 call in 20. Both tools run without retries, so the flakiness reaches the database instead of being hidden.
- **Not built yet:** one skipped Playwright test (`GET /users/export`), so the `skipped` status shows up too.

## Data model

```sql
runs         (id, pipeline, branch, commit, env, build_url, started_at, duration_ms)
test_results (id, run_id → runs.id, suite, name, status, duration_ms, failure_message)
              -- status is 'passed' | 'failed' | 'skipped'
```

One pipeline run is one row in `runs`, however many JUnit files it produced. `<error>` counts as `failed`. `duration_ms` on `runs` is the total test time across all files. The ingest script applies `ingest/schema.sql` (all `IF NOT EXISTS`) before every insert, so a new database needs no separate migration step.

## Dashboard panels

All panels are SQL against the tables above (`grafana/dashboards/test-results.json`) and filter on the time range and an `Environment` variable.

- **Pass rate per run**: passed / (passed + failed). Skipped tests are left out. One bar per run, so runs a minute apart and nightly runs both read well.
- **Results per run**: passed / failed / skipped, stacked.
- **Flaky tests**: tests that both passed and failed **on the same commit**. A test that fails only after a new commit is a regression, not flakiness, so grouping by commit keeps the two apart.
- **Top 5 slowest tests (p95)**: `percentile_cont(0.95)` per test, the five slowest. p95 rather than average, so one slow outlier is visible without drowning the rest.
- **Recent failures**: with the failure message and a link back to the Azure DevOps run.

## The Azure DevOps pipeline

`azure-pipelines.yml`:

- **Triggers:** a nightly `schedules` cron at 02:00 UTC Mon–Fri with `always: true` (so it runs even when nothing changed, which is when flakiness shows up), pushes to `main`, and manual runs.
- **Manual-run parameters:** target environment (`ci` starts the API in Docker on the agent, `staging` points at a deployed URL), which suites to run (Newman / Playwright / k6), the flaky endpoint's failure rate, and whether to store results.
- **Stages:**
  1. **Build**: `npm ci` (with `Cache@2`), `tsc`, pytest for the parser (published to the Tests tab), and a schema check of the pipeline files themselves.
  2. **Test**: Newman, Playwright and optionally k6 as parallel jobs. Each publishes JUnit with `PublishTestResults@2`, keeps the XML as a `junit-*` artifact and publishes its HTML report as a `report-*` artifact. These steps run on `succeededOrFailed()`, so a red run still reports.
  3. **Ingest**: downloads the `junit-*` artifacts and runs `python -m ingest` with the branch, commit, environment and a link to the build. It runs when tests failed (failures are the most useful data) and is skipped only if the Test stage never ran.
- **Templates:** `pipelines/templates/` holds setup, start-API and publish-results step templates, so the three test jobs don't repeat themselves.

### Setting it up in Azure DevOps

1. Push the repo to Azure Repos or GitHub and create a pipeline from `azure-pipelines.yml`.
2. Create a variable group `test-results-db` (Pipelines → Library) with a secret `RESULTS_DB_URL`, e.g. `postgresql://user:pass@host:5432/test_results`. Or run with `ingestResults` unticked.
3. The database must be reachable from the agent: an Azure Database for PostgreSQL, or the docker-compose Postgres when you use a self-hosted agent on the same machine.
4. **Free-tier note:** a new free Azure DevOps organisation gets **no Microsoft-hosted parallel jobs** until you request the free grant (a form, which takes a few days), or you register a **self-hosted agent** (free, one parallel job). Without extra parallel jobs, the Test-stage jobs simply run one after another.

### Validating the YAML locally

`make lint` checks `azure-pipelines.yml` and the templates against Microsoft's published Azure Pipelines schema (vendored in `check-jsonschema`). The schema types `always:` and boolean parameter defaults as strings, while Microsoft's docs write them as plain `true`, so `scripts/validate_pipeline.py` converts just those two fields and checks the rest as written. The schema catches structural mistakes (a misspelt key, a step in the wrong place) but cannot check that a variable group exists or that a template expression evaluates the way you meant. The final check is a run in Azure DevOps.

## Design choices

**Artifact reports vs. a results database.** Most teams stop at HTML or Allure reports stored as CI artifacts, plus a Slack message. That is cheap, needs no infrastructure, and is enough to debug one run. It is weak at anything across runs: artifacts expire (30 days by default in Azure DevOps), each run is a separate file, and "which test has failed 4 times this month?" means opening many reports by hand. A results DB costs a small Postgres instance, one ingest step and a schema to keep. In return, trends, flaky-test detection, slowest tests and per-environment comparisons are plain SQL, and Grafana can alert on them. This project does both: artifacts for debugging a single run, the DB for trends.

**JUnit XML as the contract.** Newman, Playwright, k6 and pytest all write JUnit, so the ingest script does not care which tool produced a file. A new tool needs no code change, only its JUnit file added to the artifacts.

**No retries in the tests.** Retries make a pipeline greener but hide exactly the signal this project is about. If you do turn retries on in Playwright, its JUnit reporter records the final outcome only, so flaky detection would need Playwright's JSON reporter instead.

**Parser kept separate from the database.** `ingest/junit_parser.py` has no DB code, so the pytest tests run in milliseconds without Postgres. The CLI is a thin layer that adds run metadata and writes one transaction per run.

**Read-only Grafana user.** Grafana connects as `grafana_reader` with `SELECT` only, so a dashboard query can't change the results.

**Provisioning as code.** The datasource and dashboard are YAML/JSON in the repo. `docker compose up` produces the same dashboard on any machine, and dashboard changes go through review like any other code.

**Why not ReportPortal?** [ReportPortal](https://reportportal.io) is an open-source tool that gives run history, flaky-test tracking and ML-assisted failure analysis out of the box. The cost is running several services (API, UI, analyzer, OpenSearch/Elasticsearch, RabbitMQ and its own Postgres) and handing the data model to the tool. Postgres plus Grafana is lighter, every query is visible SQL, and the same Grafana can sit next to the team's other dashboards. ReportPortal is a good choice when a team wants a ready-made UI and a triage workflow (marking failures as product bug, test bug or environment issue) more than it wants control over the data.

**Known limits.** Newman's JUnit report gives every assertion of a request the same duration (the request time), so its "slowest tests" rows come in groups. Suite names come from each tool (Newman folder/request name, Playwright file name). Data-driven Newman cases carry the CSV `case` column in the test name, so each row is tracked as its own test.
