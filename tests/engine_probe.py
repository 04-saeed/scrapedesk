"""Runs ONE real fetch with the scraping engine and prints what happened as a JSON line.

The security tests start this as a separate process: Twisted's reactor can only run once per
process, and a separate process lets a test change what DNS answers without touching real DNS.

    python tests/engine_probe.py '<json>'

    {"source": {...fields of a PageSource...},
     "dns":    {"some.name": [["1.2.3.4"], ["127.0.0.1"]]}}   # answers for each successive lookup of a name
"""

import json
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pydantic import ValidationError  # noqa: E402

from app.engine.spider import Outcome  # noqa: E402
from app.engine.worker import crawl  # noqa: E402
from app.models import PageSource  # noqa: E402


def fake_dns(answers: dict, lookups: dict):
    real = socket.getaddrinfo

    def getaddrinfo(host, port, *args, **kwargs):
        if host not in answers:
            return real(host, port, *args, **kwargs)
        count = lookups.get(host, 0)
        lookups[host] = count + 1
        sequence = answers[host]
        addresses = sequence[min(count, len(sequence) - 1)]
        return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "",
                 (ip, port, 0, 0) if ":" in ip else (ip, port)) for ip in addresses]

    socket.getaddrinfo = getaddrinfo


def main() -> None:
    spec = json.loads(sys.argv[1])
    lookups: dict[str, int] = {}
    fake_dns(spec.get("dns", {}), lookups)
    try:
        source = PageSource.model_validate(spec["source"], context={"stored": True})
    except ValidationError as error:
        print("PROBE:" + json.dumps({"invalid": error.errors()[0]["msg"]}))
        return
    outcome = Outcome()
    crawl(source, outcome, fetch_only=True, wait_for=spec.get("wait_for", ""))
    page = outcome.page
    print("PROBE:" + json.dumps({
        "error": outcome.error, "blocked": outcome.blocked, "lookups": lookups,
        "page": page and {"url": page["url"], "status": page["status"], "html": page["html"][:2000]},
    }))


if __name__ == "__main__":
    main()
