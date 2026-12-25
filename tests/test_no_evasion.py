"""ScrapeDesk does not get around the protections a website puts up, and this test reads the source to keep it that way.

It fails if code or a dependency for any of these appears:
  - solving or skipping CAPTCHAs (solver services, "stealth" or "undetected" browser packages),
  - hiding that the browser is automated (the webdriver flag, a faked fingerprint, a random browser identity),
  - rotating proxies or addresses to avoid being blocked,
  - bypassing a paywall or a sign-in.
When a site asks for a person (a challenge, a sign-in, a check), the run stops or waits for that person.
The ideas are listed in DEVELOPMENT_PLAN.md (3B-27) and SECURITY.md. This is a source check, not a test against a real site."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN = {
    "a CAPTCHA solving service": r"2captcha|anti-?captcha|capsolver|deathbycaptcha|capmonster|solve_?captcha|captcha_?solver",
    "a stealth or undetected browser": r"playwright[-_]stealth|puppeteer[-_]extra|undetected[-_]?(chrome|playwright)"
                                       r"|\bstealth\.(min\.)?js\b|selenium[-_]stealth|rebrowser",
    "hiding the automation flag": r"AutomationControlled|navigator\.webdriver|enable-automation|\bwebdriver\b\s*[:=]\s*(false|undefined)",
    "a faked fingerprint": r"canvas[-_ ]?fingerprint|webgl[-_ ]?(vendor|spoof)|fake[-_]?useragent|random[-_]?user[-_]?agent"
                           r"|fake_useragent|user_agent_rotat|rotate[-_]?user[-_]?agent",
    "rotating proxies to avoid blocks": r"proxy[-_ ]?rotat|rotating[-_ ]?proxy|rotate[-_ ]?proxies|proxy[-_ ]?pool|scrapy[-_]rotating[-_]proxies",
    "a paywall bypass": r"paywall[-_ ]?bypass|bypass[-_ ]?paywall|archive\.(is|ph|today)|12ft\.io|removepaywall",
    "a Cloudflare bypass": r"cloudscraper|flaresolverr|cf[-_]?clearance|undetected_chromedriver|curl[-_]cffi",
}


def sources():
    for path in sorted((ROOT / "app").rglob("*")):
        if path.suffix in {".py", ".js", ".html"} and "__pycache__" not in path.parts:
            yield path
    for name in ("requirements.txt", "requirements-dev.txt", "run.py", "launch.py", "start.sh", "start.bat", "settings.bat"):
        if (ROOT / name).exists():
            yield ROOT / name


def comment_free(text: str) -> str:
    """Words in comments and doc strings that explain what is NOT done do not count; code and settings do."""
    kept = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(("#", "//", "*", "/*")):
            continue
        kept.append(line.split("  # ", 1)[0])
    return "\n".join(kept)


def test_no_evasion_tooling_is_in_the_code_or_the_dependencies():
    found = []
    for path in sources():
        text = comment_free(path.read_text(encoding="utf-8", errors="replace"))
        for what, pattern in FORBIDDEN.items():
            for match in re.finditer(pattern, text, re.IGNORECASE):
                line = text.count("\n", 0, match.start()) + 1
                found.append(f"{path.relative_to(ROOT).as_posix()}:{line}: {what} ({match.group(0)!r})")
                break
    assert not found, "These look like ways to get around a site's protections, which ScrapeDesk does not do:\n" + "\n".join(found)


def test_the_browser_is_started_as_it_is_without_hiding_that_it_is_automated():
    """The launch options come from the user's settings and the resource guard; none of them change how the browser introduces itself."""
    launch_files = [p for p in sources() if p.suffix == ".py" and "launch(" in p.read_text(encoding="utf-8")]
    assert launch_files, "the browser is no longer started anywhere: this test needs updating"
    for path in launch_files:
        text = path.read_text(encoding="utf-8")
        assert "--disable-blink-features" not in text, path.name
        assert "user_agent=" not in text.replace("user_agent=None", ""), f"{path.name} sets its own browser identity"
        assert "add_init_script" not in text, f"{path.name} injects a script before the page loads"


def test_a_challenge_stops_the_run_instead_of_being_answered():
    from app.engine.extract import looks_like_challenge
    from app.engine.spider import Outcome

    assert looks_like_challenge("<title>Just a moment...</title>")
    assert Outcome(run_id=1).blocked is False
    spider_source = (ROOT / "app/engine/spider.py").read_text(encoding="utf-8")
    assert "outcome.blocked = True" in spider_source, "a recognised challenge is recorded as a block, not clicked through"


EXAMPLES = {
    "a CAPTCHA solving service": ["import twocaptcha  # via 2captcha", "client = AntiCaptcha()", "capsolver.solve(page)"],
    "a stealth or undetected browser": ["from playwright_stealth import stealth_sync", "puppeteer-extra-plugin-stealth", "undetected-chromedriver"],
    "hiding the automation flag": ['args=["--disable-blink-features=AutomationControlled"]', "navigator.webdriver", "webdriver: false"],
    "a faked fingerprint": ["from fake_useragent import UserAgent", "canvas fingerprint noise", "random_user_agent()"],
    "rotating proxies to avoid blocks": ["proxy_rotation = True", "rotating-proxy list", "proxy pool"],
    "a paywall bypass": ["open the paywall-bypass page", "https://archive.ph/newest/", "12ft.io"],
    "a Cloudflare bypass": ["import cloudscraper", "flaresolverr", "cf_clearance cookie"],
}


def test_each_rule_recognises_what_it_is_for():
    """A rule that matches nothing would let the first test pass for the wrong reason."""
    assert set(EXAMPLES) == set(FORBIDDEN)
    for what, samples in EXAMPLES.items():
        for sample in samples:
            assert re.search(FORBIDDEN[what], sample, re.IGNORECASE), (what, sample)


def test_comments_that_say_what_is_not_done_do_not_count():
    assert comment_free("# we never use 2captcha\nx = 1  # no stealth\n") == "x = 1"
