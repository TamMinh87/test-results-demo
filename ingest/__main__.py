"""Load JUnit XML files into PostgreSQL as one test run.

Usage:
    python -m ingest --pipeline nightly --env ci results/*.xml

The database URL comes from --db-url or RESULTS_DB_URL.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import psycopg

from ingest.junit_parser import Report, parse_junit

SCHEMA_SQL = Path(__file__).with_name("schema.sql")
DEFAULT_DB_URL = "postgresql://results:results@localhost:5433/test_results"


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", *args], capture_output=True, text=True, check=True)
        return out.stdout.strip() or None
    except (OSError, subprocess.CalledProcessError):
        return None


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="python -m ingest", description=__doc__.splitlines()[0])
    p.add_argument("files", nargs="+", type=Path, help="JUnit XML files from one pipeline run")
    p.add_argument("--db-url", default=os.getenv("RESULTS_DB_URL", DEFAULT_DB_URL))
    p.add_argument("--pipeline", default="local")
    p.add_argument("--env", default="local", help="target environment, e.g. local, ci, staging")
    p.add_argument("--branch", default=None, help="defaults to the current git branch")
    p.add_argument("--commit", default=None, help="defaults to the current git HEAD")
    p.add_argument("--build-url", default=None, help="link back to the CI run")
    return p.parse_args(argv)


def save_run(conn: psycopg.Connection, args: argparse.Namespace, reports: list[Report]) -> int:
    results = [r for report in reports for r in report.results]
    starts = [rep.started_at for rep in reports if rep.started_at]
    started_at = min(starts, default=datetime.now(timezone.utc))
    duration_ms = sum(rep.duration_ms for rep in reports)  # total test time across all files

    with conn.transaction():
        conn.execute(SCHEMA_SQL.read_text())  # idempotent: CREATE ... IF NOT EXISTS
        run_id = conn.execute(
            """INSERT INTO runs (pipeline, branch, commit, env, build_url, started_at, duration_ms)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (args.pipeline, args.branch, args.commit, args.env, args.build_url, started_at, duration_ms),
        ).fetchone()[0]
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO test_results (run_id, suite, name, status, duration_ms, failure_message)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                [(run_id, r.suite, r.name, r.status, r.duration_ms, r.failure_message) for r in results],
            )
    return run_id


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    args.branch = args.branch or _git("rev-parse", "--abbrev-ref", "HEAD")
    args.commit = args.commit or _git("rev-parse", "HEAD")

    missing = [str(f) for f in args.files if not f.is_file()]
    if missing:
        print(f"error: no such file(s): {', '.join(missing)}", file=sys.stderr)
        return 2

    reports = [parse_junit(f) for f in args.files]
    with psycopg.connect(args.db_url) as conn:
        run_id = save_run(conn, args, reports)

    counts = Counter(r.status for rep in reports for r in rep.results)
    print(
        f"run {run_id}: {sum(counts.values())} tests from {len(reports)} file(s) - "
        f"{counts['passed']} passed, {counts['failed']} failed, {counts['skipped']} skipped"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
