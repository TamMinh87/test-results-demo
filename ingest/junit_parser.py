"""Parse JUnit XML (Newman, Playwright, k6, pytest...) into plain test results.

Kept free of any database code so it is easy to unit test.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

MAX_MESSAGE_CHARS = 2000


@dataclass(frozen=True)
class TestResult:
    suite: str
    name: str
    status: str  # passed | failed | skipped
    duration_ms: int
    failure_message: str | None = None


@dataclass(frozen=True)
class Report:
    results: list[TestResult]
    started_at: datetime | None  # earliest suite timestamp, UTC
    duration_ms: int


def _seconds_to_ms(value: str | None) -> int:
    """JUnit times are seconds as text; some tools write '1,234.5'."""
    if not value:
        return 0
    return round(float(value.replace(",", "")) * 1000)


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:  # JUnit timestamps without a zone are UTC by convention
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _failure_message(element: ET.Element) -> str:
    message = element.get("message") or (element.text or "").strip() or element.tag
    return message[:MAX_MESSAGE_CHARS]


def _status_of(testcase: ET.Element) -> tuple[str, str | None]:
    problem = testcase.find("failure")
    if problem is None:
        problem = testcase.find("error")
    if problem is not None:
        return "failed", _failure_message(problem)
    if testcase.find("skipped") is not None:
        return "skipped", None
    return "passed", None


def parse_junit(path: str | Path) -> Report:
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise ValueError(f"{path}: not valid JUnit XML ({exc})") from exc

    if root.tag not in ("testsuites", "testsuite"):
        raise ValueError(f"{path}: expected <testsuites> or <testsuite>, got <{root.tag}>")

    # iter() includes root itself when it is a <testsuite>, and also finds nested suites.
    suites = list(root.iter("testsuite"))
    results: list[TestResult] = []
    timestamps: list[datetime] = []

    for suite in suites:
        suite_name = suite.get("name") or Path(path).stem
        if (ts := _parse_timestamp(suite.get("timestamp"))) is not None:
            timestamps.append(ts)
        # Direct children only, so a testcase inside a nested suite is not counted twice.
        for case in suite.findall("testcase"):
            status, message = _status_of(case)
            results.append(
                TestResult(
                    suite=suite_name,
                    name=case.get("name") or "(unnamed)",
                    status=status,
                    duration_ms=_seconds_to_ms(case.get("time")),
                    failure_message=message,
                )
            )

    if root.get("time"):
        duration_ms = _seconds_to_ms(root.get("time"))
    else:  # no total on the root: add up the top-level suites
        duration_ms = sum(_seconds_to_ms(s.get("time")) for s in root.findall("testsuite"))

    return Report(results=results, started_at=min(timestamps, default=None), duration_ms=duration_ms)
