"""Advisories that have no fixed release yet, and why ScrapeDesk is not exposed to them. SECURITY.md lists the same."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_nothing_in_the_app_runs_image_math_so_the_open_pillow_advisory_does_not_apply():
    """GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940) in Pillow 13.0.0, the latest release when this was written: a divide or
    modulo by -1 in PIL.ImageMath can crash the process. Only ImageMath reaches that code; nothing here uses it."""
    users = [str(path.relative_to(ROOT)) for path in (ROOT / "app").rglob("*.py")
             if "ImageMath" in path.read_text(encoding="utf8")]
    assert users == [], f"{users} use ImageMath: check the Pillow advisory GHSA-rr9w-vmjp-9cg9 and SECURITY.md first"
