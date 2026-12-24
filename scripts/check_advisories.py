"""Check public dependency pins against PyPI release metadata. Never submit local paths."""
import re
from pathlib import Path

import httpx


def main():
    root = Path(__file__).resolve().parents[1]
    checked = issues = missing = 0
    with httpx.Client(base_url="https://pypi.org", trust_env=False, timeout=12) as client:
        for file in ("requirements.txt", "requirements-dev.txt"):
            for line in (root / file).read_text(encoding="utf8").splitlines():
                if not line.strip() or line.startswith("#") or line == "-r requirements.txt":
                    continue
                pin = re.fullmatch(r"([A-Za-z0-9_-]+)==([0-9]+(?:\.[0-9]+)*)", line.strip())
                if not pin:
                    print("Unsupported requirement in", file)
                    missing += 1
                    continue
                name, version = pin.groups()
                try:
                    response = client.get(f"/pypi/{name}/{version}/json")
                    response.raise_for_status()
                    data = response.json()
                    if data["info"]["version"] != version or not isinstance(data["vulnerabilities"], list):
                        raise ValueError
                    active = [v["id"] for v in data["vulnerabilities"] if not v.get("withdrawn")]
                    if data["info"].get("yanked"):
                        active.append("yanked")
                except (httpx.HTTPError, KeyError, ValueError, TypeError) as error:
                    print(name, version, type(error).__name__, getattr(getattr(error, "response", None), "status_code", ""))
                    missing += 1
                    continue
                checked += 1
                if active:
                    print(name, version, *active)
                    issues += 1
    print("Checked", checked, "flagged", issues, "unverified", missing)
    return 2 if missing or not checked else int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
