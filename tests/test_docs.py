"""The project's own documents stay whole.

These tests read the Markdown files in the project folder. They check what a program can check: the files the plan
asks for exist, links between them lead somewhere, diagrams are closed and of a known kind, and nothing that looks
like a key sits in the text. They cannot say whether a document is clear or true; a person reviews that."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

NAMED = ["README.md", "ARCHITECTURE.md", "INSTALLATION.md", "USER_GUIDE.md", "API_DOCUMENTATION.md", "SECURITY.md",
         "TEST_REPORT.md", "DATABASE_SCHEMA.md", "LIMITATIONS.md", "CHANGELOG.md", "PROGRESS.md", "GRADUATION_REPORT.md",
         "REVIEW_GUIDE.md", "SERVICE_SETUP.md", "PC_TEST_GUIDE.md", "CHECKLIST.md", "DEVELOPMENT_PLAN.md", "DEMO_WORKFLOWS.md",
         "FINAL_REPORT.md", "examples/README.md"]
DIAGRAMS = ("flowchart", "graph", "sequenceDiagram", "erDiagram", "stateDiagram", "classDiagram", "gantt", "journey")
KEY = re.compile(r"\b(sk-|AIza|ghp_|xox[bp]-|AKIA)[A-Za-z0-9_\-]{12,}")
LOGIN_IN_ADDRESS = re.compile(r"://([^/\s:@]+):([^/\s@]+)@")
PLACEHOLDER = re.compile(r"^(login|user|username|name|password|pass|pwd|secret|key|token|your[-_ ]?\w*)$", re.I)


def documents():
    return [*sorted(ROOT.glob("*.md")), *sorted((ROOT / "examples").glob("*.md"))]


def without_code(text):
    return re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)


def slug(heading):
    """How GitHub turns a heading into the part of a link after the #."""
    words = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return words.replace(" ", "-")


def headings(text):
    return [line.lstrip("#").strip() for line in without_code(text).splitlines() if re.match(r"#{1,6} ", line)]


def section(text, title):
    """The text under the first heading that contains `title`, up to the next heading of the same or a higher level."""
    lines = text.splitlines()
    for number, line in enumerate(lines):
        match = re.match(r"(#{1,6}) (.*)", line)
        if match and title.lower() in match.group(2).lower():
            level = len(match.group(1))
            body = []
            for later in lines[number + 1:]:
                again = re.match(r"(#{1,6}) ", later)
                if again and len(again.group(1)) <= level:
                    break
                body.append(later)
            return "\n".join(body)
    raise AssertionError(f"no heading containing {title!r}")


def test_every_document_the_plan_names_exists_and_says_something():
    for name in NAMED:
        path = ROOT / name
        assert path.is_file(), f"{name} is missing"
        filled = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        assert len(filled) >= 10, f"{name} has only {len(filled)} lines"


def test_every_link_between_documents_leads_to_a_file_and_a_heading_that_exist():
    broken = []
    for path in documents():
        for target in re.findall(r"\]\(([^)\s]+)\)", without_code(path.read_text(encoding="utf-8"))):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            file_part, _, anchor = target.partition("#")
            destination = path if not file_part else (path.parent / file_part)
            if not destination.exists():
                broken.append(f"{path.name} -> {target} (no such file)")
            elif anchor and destination.suffix == ".md":
                if anchor not in [slug(heading) for heading in headings(destination.read_text(encoding="utf-8"))]:
                    broken.append(f"{path.name} -> {target} (no such heading)")
    assert not broken, broken


def missing_sections(note_text, root):
    """Every `Name.md, section 'Title'` in the text must point to a document that exists and has a heading containing Title."""
    missing = []
    for name, title in sorted(set(re.findall(r"([\w.\-/]+\.md), section '([^']+)'", note_text))):
        path = root / name
        if not path.is_file():
            missing.append(f"{name} does not exist")
        elif not any(title.lower() in heading.lower() for heading in headings(path.read_text(encoding="utf-8"))):
            missing.append(f"{name} has no heading with '{title}'")
    return missing


def test_every_section_the_checklist_points_to_exists_in_the_document_it_names():
    text = (ROOT / "CHECKLIST.md").read_text(encoding="utf-8")
    cited = set(re.findall(r"([\w.\-/]+\.md), section '([^']+)'", text))
    assert len(cited) >= 40, "the checklist no longer cites sections: this test needs updating"
    assert not missing_sections(text, ROOT)


def test_the_section_check_notices_a_heading_that_is_not_there(tmp_path):
    (tmp_path / "A.md").write_text("# A\n\n## 6. Test results\n\ntext\n\n```\n## Hidden in code\n```\n", encoding="utf-8")
    note = "A.md, section 'Test results'; A.md, section 'Invented'; A.md, section 'Hidden in code'; B.md, section 'Any'"
    assert missing_sections(note, tmp_path) == ["A.md has no heading with 'Hidden in code'", "A.md has no heading with 'Invented'",
                                                "B.md does not exist"]


def test_the_final_report_quotes_the_checklist_counts_as_they_are():
    import importlib.util

    spec = importlib.util.spec_from_file_location("checklist_tool", ROOT / "scripts" / "checklist.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    rows, _ = tool.parse(tool.read())
    report = section((ROOT / "FINAL_REPORT.md").read_text(encoding="utf-8"), "Checklist counts")
    quoted = {name: int(number.replace(",", "")) for name, number in re.findall(r"^\| ([A-Za-z ]+?) \| ([\d,]+) \|$", report, flags=re.M)}
    assert quoted.pop("All", None) == len(rows), "the table must end with an All row that equals the number of requirements"
    assert quoted == tool.counts(rows), "FINAL_REPORT.md and CHECKLIST.md disagree: update the table (python scripts/checklist.py summary)"


def test_the_final_report_does_not_call_the_project_complete_while_rows_are_open():
    text = (ROOT / "FINAL_REPORT.md").read_text(encoding="utf-8")
    open_rows = re.findall(r"^\| \d\w-\d+ \|.*\| (Not started|In progress|Blocked) \|", (ROOT / "CHECKLIST.md").read_text(encoding="utf-8"), flags=re.M)
    if open_rows:
        assert text.splitlines()[2].startswith("**Status: not complete.**"), "rows are still open, so the report must say the project is not complete"


def test_every_diagram_is_a_closed_mermaid_block_of_a_known_kind():
    found = 0
    for path in documents():
        text = path.read_text(encoding="utf-8")
        fences = re.findall(r"^```", text, flags=re.M)
        assert len(fences) % 2 == 0, f"{path.name} has a code block that is never closed"
        for block in re.findall(r"^```mermaid[ \t]*\n(.*?)^```", text, flags=re.S | re.M):
            lines = [line for line in block.splitlines() if line.strip()]
            assert len(lines) >= 3, f"{path.name}: a diagram with almost nothing in it"
            assert lines[0].strip().startswith(DIAGRAMS), f"{path.name}: unknown diagram kind {lines[0]!r}"
            found += 1
    assert found >= 6


@pytest.mark.parametrize("name, title, kind", [
    ("GRADUATION_REPORT.md", "Use cases", "flowchart"),
    ("GRADUATION_REPORT.md", "Activity diagram", "flowchart"),
    ("GRADUATION_REPORT.md", "Data flow and trust boundaries", "flowchart"),
    ("ARCHITECTURE.md", "Parts", "flowchart"),
    ("ARCHITECTURE.md", "What happens in a run", "sequenceDiagram"),
    ("DATABASE_SCHEMA.md", "Local data model", "erDiagram"),
])
def test_each_kind_of_diagram_the_plan_asks_for_is_under_its_own_heading(name, title, kind):
    body = section((ROOT / name).read_text(encoding="utf-8"), title)
    blocks = re.findall(r"^```mermaid[ \t]*\n(.*?)^```", body, flags=re.S | re.M)
    assert any(block.strip().startswith(kind) for block in blocks), f"{name}, '{title}': no {kind} diagram"


def test_the_install_guide_names_only_files_that_exist():
    text = (ROOT / "INSTALLATION.md").read_text(encoding="utf-8")
    for name in ["start.bat", "start.sh", "launch.py", "requirements.txt", "requirements-dev.txt", "tests/windows_install.py",
                 "tests/linux_install.py", "app/migrations.py", "scripts/check_advisories.py"]:
        if name in text:
            assert (ROOT / name).is_file(), f"INSTALLATION.md names {name}, which does not exist"
    assert "start.bat" in text and "start.sh" in text


def test_no_document_holds_something_that_looks_like_a_key_or_a_password():
    for path in documents():
        text = path.read_text(encoding="utf-8")
        assert not KEY.search(text), f"{path.name} contains something shaped like an API key"
        for user, password in LOGIN_IN_ADDRESS.findall(text):
            assert PLACEHOLDER.match(user) and PLACEHOLDER.match(password), f"{path.name} has a login inside an address"


def test_the_key_check_notices_a_key_and_a_login_and_leaves_placeholders_alone():
    assert KEY.search("use " + "s" + "k-" + "abcdefghijklmnop1234" + " here")
    assert KEY.search("token " + "gh" + "p_" + "abcdefghijklmnopqrstuv")
    assert not KEY.search("kept as scrapedesk-2F-cloud-backup.tar.gz next to the project")
    assert LOGIN_IN_ADDRESS.findall("http://alice:hunter2@proxy.example:823") == [("alice", "hunter2")]
    assert PLACEHOLDER.match("LOGIN") and PLACEHOLDER.match("PASSWORD") and not PLACEHOLDER.match("hunter2")


def test_the_helpers_that_read_headings_agree_with_how_github_writes_links():
    assert slug("Phase 7C | Recovery (after 5b60769)") == "phase-7c--recovery-after-5b60769"
    assert slug("Use cases") == "use-cases"
    text = "# Top\n\n## One\nbody one\n### Deeper\ndeep\n## Two\nbody two\n"
    assert "body one" in section(text, "One") and "deep" in section(text, "One") and "body two" not in section(text, "One")
    assert headings(text) == ["Top", "One", "Deeper", "Two"]


def test_the_architecture_document_names_every_module_of_the_application():
    """The parts table is only worth reading while it lists what is really there: a module added to app/ or app/engine/ without
    a line in ARCHITECTURE.md fails here, so the document cannot silently fall behind the code again."""
    text = (ROOT / "ARCHITECTURE.md").read_text(encoding="utf-8")
    missing = []
    for folder in ("app", "app/engine"):
        for path in sorted((ROOT / folder).glob("*.py")):
            if path.name != "__init__.py" and not re.search(rf"(?<![A-Za-z0-9_]){re.escape(path.name)}", text):
                missing.append(f"{folder}/{path.name}")
    assert not missing, f"ARCHITECTURE.md does not mention: {missing}"
    for folder in ("app/files/", "app/demo/", "app/static/"):
        assert folder in text, f"ARCHITECTURE.md does not mention {folder}"
