"""Check public dependency pins against PyPI release metadata. Never submit local paths."""
import argparse
import re
from importlib import metadata
from pathlib import Path

import httpx
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


def installed_graph(pins):
    """Traverse activated dependencies only. Revisit a package for newly activated extras."""
    pending = [Requirement(line) for line in pins]
    releases = {}
    visited = set()
    while pending:
        req = pending.pop()
        name = canonicalize_name(req.name)
        dist = metadata.distribution(name)
        if req.url or dist.read_text("direct_url.json") or "+" in dist.version:
            raise ValueError("Local or direct dependency requires separate review")
        if not req.specifier.contains(dist.version, prereleases=True):
            raise ValueError("Installed dependency does not satisfy requirements")
        releases[name] = dist.version
        for extra in {"", *req.extras}:
            if (name, extra) in visited:
                continue
            visited.add((name, extra))
            for spec in dist.requires or ():
                child = Requirement(spec)
                if not child.marker or child.marker.evaluate({"extra": extra}):
                    pending.append(child)
    return [f"{name}=={version}" for name, version in sorted(releases.items())]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--installed", action="store_true", help="Include active transitive dependencies")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    pins = [line.strip() for file in ("requirements.txt", "requirements-dev.txt")
            for line in (root / file).read_text(encoding="utf8").splitlines()
            if line.strip() and not line.startswith("#") and line != "-r requirements.txt"]
    if args.installed:
        try:
            pins = installed_graph(pins)
        except (ValueError, metadata.PackageNotFoundError):
            print("Cannot verify installed graph. Check version pins and package origins.")
            return 2
    checked = issues = missing = 0
    with httpx.Client(base_url="https://pypi.org", trust_env=False, timeout=12) as client:
        for line in pins:
            pin = re.fullmatch(r"([A-Za-z0-9_.-]+)==([0-9]+(?:\.[0-9]+)*(?:\.post\d+)?)", line)
            if not pin:
                print("Unsupported requirement")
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
