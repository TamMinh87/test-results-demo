-- One row per pipeline run, one row per test case in that run.
-- Safe to run many times: the ingest script applies it before every insert.
CREATE TABLE IF NOT EXISTS runs (
    id          bigserial   PRIMARY KEY,
    pipeline    text        NOT NULL,
    branch      text,
    commit      text,
    env         text        NOT NULL,
    build_url   text,
    started_at  timestamptz NOT NULL,
    duration_ms integer     NOT NULL
);

CREATE TABLE IF NOT EXISTS test_results (
    id              bigserial PRIMARY KEY,
    run_id          bigint    NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
    suite           text      NOT NULL,
    name            text      NOT NULL,
    status          text      NOT NULL CHECK (status IN ('passed', 'failed', 'skipped')),
    duration_ms     integer   NOT NULL,
    failure_message text
);

CREATE INDEX IF NOT EXISTS runs_started_at_idx      ON runs (started_at);
CREATE INDEX IF NOT EXISTS test_results_run_id_idx  ON test_results (run_id);
CREATE INDEX IF NOT EXISTS test_results_test_idx    ON test_results (suite, name);
