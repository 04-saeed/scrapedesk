"""Shareable diagnostics built exclusively from fixed text and numeric counters."""

from app import __version__


def guidance(run):
    status = run["status"]
    message = run["message"].casefold()
    if status == "waiting_verification":
        return ("Manual verification requested", "The site paused automated access.",
                "Complete permitted verification in the browser before resuming. Stop if automation is prohibited.")
    if status == "waiting_auth" or "session expired" in message:
        return ("Sign-in needed", "The saved session is missing or expired.",
                "Open Browser sessions, sign in manually on the same site and select the renewed session.")
    if status not in {"failed", "blocked", "partial", "interrupted"}:
        return None
    if "robots.txt" in message:
        return ("Restricted by robots.txt", "The site rules exclude this page.",
                "Respect the restriction. Check the publisher’s official API or downloadable datasets.")
    if "429" in message or "too many requests" in message or "retry-after" in message:
        return ("Request rate limited", "The service asked clients to slow down.",
                "Wait for the requested interval, then increase Seconds between requests and reduce the page limit.")
    if "401" in message or "403" in message:
        return ("Access denied", "Credentials or granted permissions may be insufficient.",
                "Verify authorized scopes and expiration in the provider dashboard. Stop if access is denied.")
    if "certificate" in message:
        return ("TLS verification failed", "The connection could not establish a trusted server identity.",
                "Check the hostname and system clock. Ask the site owner to correct the certificate.")
    if "proxy" in message:
        return ("Proxy unavailable", "The configured route could not serve this request.",
                "Review the route, login and bandwidth budget under Proxy settings before testing it.")
    if "nothing matched" in message or "no rows" in message:
        if run["config"].get("mode") == "api":
            return ("No matching records", "The JSON item path or field paths may no longer match.",
                    "Inspect the response tree and select the array of records, then preview its fields.")
        return ("No matching elements", "Selectors may have changed or content may require JavaScript.",
                "Test the first page. Select a repeated content block outside navigation menus. Try Browser mode for dynamic content.")
    if "pagination" in message or "next page" in message:
        return ("Pagination stopped", "The configured next step may be missing or repeating a page.",
                "Inspect the next link or API cursor and test with a two-page limit.")
    if status == "blocked":
        return ("Site refused access", "The response indicated an access restriction or a challenge.",
                "Stop automated requests. Check whether the publisher offers an authorized API or dataset.")
    if status == "interrupted":
        return ("Run interrupted", "The worker stopped before finishing its saved work.",
                "Check disk space and credential availability. Review saved rows before resuming.")
    return ("Run ended early", "The worker could not complete the request or extraction.",
            "Check the local log, confirm the address and preview one page before retrying.")


def report(run, meter):
    result = {"version": __version__, "run": int(run["id"]), "pages": int(run["pages"]),
              "rows": int(run["items"]), "diagnosis": guidance(run)}
    for key, value, allowed in (
        ("engine", run["config"].get("mode"), ("http", "browser", "api")),
        ("status", run["status"], ("queued", "running", "completed", "partial", "failed", "blocked",
                                    "paused", "stopped", "interrupted", "waiting_auth", "waiting_verification")),
    ):
        result[key] = value if value in allowed else "unknown"
    if meter:
        result["metrics"] = {k: meter[k] for k in ("bytes", "requests", "success", "failed", "seconds", "duplicates")
                             if type(meter.get(k)) in (int, float)}
    return result
