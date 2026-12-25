"""The results table of the opt-in real-site tests (tests/live_sources.py). Nothing here touches the internet.

The real-site tests cannot run in the automated suite, so the part that writes their results is checked here with made-up
runs: a pass is only written when told to be a pass, a skipped site is written as "not run", and no key in an address can
reach the file.
"""

import pytest
from conftest import ROOT  # noqa: F401  (puts the tests folder on the path)

import live_sources

RUN = {"pages": 2, "items": 40, "status": "completed", "message": ""}


@pytest.fixture
def report(tmp_path, monkeypatch):
    path = tmp_path / "live.md"
    monkeypatch.setattr(live_sources, "REPORT", str(path))
    return path


def rows(path):
    return [line for line in path.read_text(encoding="utf8").splitlines() if line.startswith("| ") and "---" not in line][1:]


def test_each_case_adds_one_row_under_a_header_that_says_where_it_ran(report):
    live_sources.record("https://example.org/list", "http", ["title", "price"], "completed, 40 records", "a practice page",
                        run=RUN, seconds=3.21, result="pass", actual="completed, 40 records in 2 pages")
    live_sources.record("https://example.org/other", "browser", ["name"], "completed", "none", run=RUN, seconds=1, result="fail")
    text = report.read_text(encoding="utf8")
    assert text.startswith("# ScrapeDesk live source results")
    assert "Python " in text.splitlines()[2] and "UTC" in text.splitlines()[2]
    header = next(line for line in text.splitlines() if line.startswith("| Source"))
    assert header.count("|") == len(live_sources.COLUMNS) + 1
    first, second = rows(report)
    assert first.split(" | ")[0] == "| https://example.org/list"
    assert "| 2 | 40 | 3.2 |" in first and " | pass | " in first
    assert " | fail | " in second
    assert text.count("# ScrapeDesk live source results") == 1  # the header is written once


def test_a_site_that_was_not_tried_is_written_as_not_run_and_never_as_a_pass(report):
    live_sources.record("https://example.org/x", "api", ["id"], "completed", "none", result="not run",
                        actual="Robots restrictions for https://example.org/x")
    (line,) = rows(report)
    cells = [c.strip() for c in line.strip("|").split(" | ")]
    assert cells[3:6] == ["-", "-", "-"]          # no pages, records or time are invented
    assert cells[8] == "not run" and "pass" not in cells[8]


def test_a_key_or_a_login_in_an_address_never_reaches_the_report(report):
    live_sources.record("https://user:secret@example.org/data?api_key=abc123&q=1#frag", "api", ["id"], "ok", "none", result="pass")
    text = report.read_text(encoding="utf8")
    assert "secret" not in text and "abc123" not in text and "frag" not in text and "user:" not in text
    assert "https://example.org/data" in text


def test_a_cell_cannot_break_the_table(report):
    live_sources.record("https://example.org/", "http", ["a|b"], "x | y\nz", "line one\nline two | more", result="pass",
                        actual="all | good")
    (line,) = rows(report)
    assert line.count(" | ") == len(live_sources.COLUMNS) - 1


def test_nothing_is_written_unless_a_report_file_is_asked_for(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(live_sources, "REPORT", "")
    live_sources.record("https://example.org/", "http", ["a"], "x", "none", run=RUN, seconds=1, result="pass")
    assert list(tmp_path.iterdir()) == []
    assert "LIVE | https://example.org/" in capsys.readouterr().out


def test_every_source_in_the_live_tests_has_its_limits_written_down():
    import inspect
    text = inspect.getsource(live_sources)
    for url in live_sources.LIMITS:
        assert url in text
    assert all(limit.strip().endswith(".") for limit in live_sources.LIMITS.values())
