from datetime import datetime, timezone
from pathlib import Path

import pytest

from ingest.junit_parser import MAX_MESSAGE_CHARS, parse_junit

FIXTURES = Path(__file__).parent / "fixtures"


def write(tmp_path: Path, xml: str) -> Path:
    path = tmp_path / "report.xml"
    path.write_text(xml)
    return path


def test_newman_report_counts_and_failures():
    report = parse_junit(FIXTURES / "newman.xml")

    assert [r.status for r in report.results] == ["passed", "passed", "failed", "failed"]
    flaky = report.results[2]
    assert flaky.suite == "Orders / Latest order"
    assert flaky.name == "status 200"
    assert flaky.failure_message == "expected response to have status code 200 but got 503"


def test_failure_without_message_attribute_uses_element_text():
    report = parse_junit(FIXTURES / "newman.xml")
    assert report.results[3].failure_message == "expected undefined to deeply equal 'shipped'"


def test_playwright_report_maps_error_and_skipped():
    report = parse_junit(FIXTURES / "playwright.xml")
    by_name = {r.name.split(" › ")[1]: r for r in report.results}

    assert by_name["GET /users returns the first page of 10"].status == "passed"
    assert by_name["POST /users creates a user that can be fetched"].status == "failed"
    assert "ECONNREFUSED" in by_name["POST /users creates a user that can be fetched"].failure_message
    assert by_name["PATCH /users/:id updates the email"].status == "skipped"
    assert by_name["PATCH /users/:id updates the email"].failure_message is None


def test_durations_are_converted_to_milliseconds():
    report = parse_junit(FIXTURES / "playwright.xml")
    assert [r.duration_ms for r in report.results] == [30, 770, 0, 450]
    assert report.duration_ms == 1250  # from the root <testsuites time>


def test_started_at_is_earliest_suite_timestamp_in_utc():
    report = parse_junit(FIXTURES / "newman.xml")
    assert report.started_at == datetime(2026, 12, 1, 2, 0, 4, 900000, tzinfo=timezone.utc)


def test_single_testsuite_root_with_naive_timestamp_and_comma_time(tmp_path):
    path = write(
        tmp_path,
        """<testsuite name="pytest" timestamp="2026-12-01T09:30:00" time="1,500.25">
             <testcase name="test_a" time="1,200.5"/>
           </testsuite>""",
    )
    report = parse_junit(path)

    assert report.results[0].duration_ms == 1_200_500
    assert report.duration_ms == 1_500_250
    assert report.started_at == datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc)


def test_nested_suites_do_not_double_count(tmp_path):
    path = write(
        tmp_path,
        """<testsuites>
             <testsuite name="outer" time="2">
               <testcase name="outer case" time="1"/>
               <testsuite name="inner" time="1"><testcase name="inner case" time="1"/></testsuite>
             </testsuite>
           </testsuites>""",
    )
    report = parse_junit(path)

    assert [(r.suite, r.name) for r in report.results] == [("outer", "outer case"), ("inner", "inner case")]
    assert report.duration_ms == 2000  # top-level suites only
    assert report.started_at is None


def test_long_failure_message_is_truncated(tmp_path):
    path = write(tmp_path, f'<testsuite name="s"><testcase name="t"><failure message="{"x" * 5000}"/></testcase></testsuite>')
    assert len(parse_junit(path).results[0].failure_message) == MAX_MESSAGE_CHARS


def test_empty_report_has_no_results(tmp_path):
    report = parse_junit(write(tmp_path, '<testsuites name="empty" tests="0"/>'))
    assert report.results == []
    assert report.duration_ms == 0


@pytest.mark.parametrize("xml", ["<testsuites><testsuite>", "<html><body>not junit</body></html>"])
def test_invalid_input_raises_value_error(tmp_path, xml):
    with pytest.raises(ValueError, match="report.xml"):
        parse_junit(write(tmp_path, xml))
