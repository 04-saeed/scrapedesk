"""CHECKLIST.md and the small tool that keeps it up to date (scripts/checklist.py)."""

import importlib.util
import re
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("checklist_tool", ROOT / "scripts" / "checklist.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


@pytest.fixture
def copy(tmp_path, monkeypatch):
    target = tmp_path / "CHECKLIST.md"
    shutil.copy(ROOT / "CHECKLIST.md", target)
    monkeypatch.setattr(tool, "FILE", target)
    return target


def test_the_real_checklist_is_well_formed():
    assert tool.FILE == ROOT / "CHECKLIST.md"
    assert "fine" in tool.check()


def test_every_milestone_of_the_plan_is_in_the_checklist():
    plan = (ROOT / "DEVELOPMENT_PLAN.md").read_text(encoding="utf-8")
    wanted = set(re.findall(r"^## Milestone (\w+):", plan, flags=re.MULTILINE))
    _, milestones = tool.parse(tool.read())
    assert wanted and wanted <= set(milestones), sorted(wanted - set(milestones))


def test_every_row_has_a_known_status_and_an_id_that_belongs_to_its_milestone():
    rows, milestones = tool.parse(tool.read())
    assert len(rows) > 800
    for row in rows:
        assert row["status"] in tool.STATUSES
        assert row["id"].split("-")[0] == row["milestone"], row


def test_setting_one_row_and_a_range_changes_only_those_rows(copy):
    before, _ = tool.parse(tool.read())
    assert tool.set_rows("2F-01", "In progress", "started | with a pipe") == 1
    assert tool.set_rows("2F-02..2F-04", "Tested", "three file types") == 3
    after, _ = tool.parse(tool.read())
    changed = [row["id"] for old, row in zip(before, after, strict=True) if (old["status"], old["note"]) != (row["status"], row["note"])]
    assert changed == ["2F-01", "2F-02", "2F-03", "2F-04"]
    by_id = {row["id"]: row for row in after}
    assert by_id["2F-01"]["note"] == "started / with a pipe" and by_id["2F-03"]["status"] == "Tested"
    assert by_id["2F-02"]["text"] == next(row["text"] for row in before if row["id"] == "2F-02")  # the wording is untouched


def test_unknown_rows_statuses_and_backwards_ranges_are_refused(copy):
    with pytest.raises(tool.ChecklistError):
        tool.set_rows("9Z-01", "Tested", None)
    with pytest.raises(tool.ChecklistError):
        tool.set_rows("2F-01", "Finished", None)
    with pytest.raises(tool.ChecklistError):
        tool.set_rows("2F-05..2F-02", "Tested", None)


def test_a_milestone_cannot_be_completed_while_rows_are_open(copy):
    tool.set_milestone("2F", "Completed")
    with pytest.raises(tool.ChecklistError, match="2F is Completed"):
        tool.check()
    tool.set_rows("2F-01..2F-31", "Completed", "all done")
    assert "fine" in tool.check()


def test_summary_and_next_describe_the_state(copy):
    assert "requirements:" in tool.summary() and "2E" in tool.summary()
    assert tool.next_up().startswith("Next: ")
    tool.set_milestone("2F", "In progress")
    assert tool.next_up().startswith("Next: 2")


def test_the_command_line_runs(copy, capsys):
    assert tool.main(["checklist.py", "set", "2F-01", "Tested", "ok"]) == 0
    assert tool.main(["checklist.py", "set", "2F-01", "Nonsense"]) == 1
    assert tool.main(["checklist.py", "unknown"]) == 2
    assert "Problem" in capsys.readouterr().err
