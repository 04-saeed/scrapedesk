"""Shareable diagnostics built exclusively from fixed text and numeric counters."""

from app import __version__


# What went wrong with a data file, in fixed words. The importer's own message says it in detail where the person chose
# the file; a shareable report carries only these lines, never the message, which may name a file or an address.
FILE_RULES = (
    (("web page, not a data file",), "This address is a web page, not a file",
     "The address gave a page instead of a data file. Pages like this often list the datasets they offer.",
     "Open the scraper and choose Look at the file: it lists the files the page links to. Check whether the publisher "
     "also has an official API."),
    (("protected with a password", "password-protected"), "The file is password protected",
     "ScrapeDesk does not open protected files.",
     "Save an unprotected copy in the program that made the file, or ask the publisher for one, then use that copy."),
    (("pictures (a scan)", "tesseract", "ocr "), "The pages are scans and need OCR",
     "The pages are pictures, so there is no text to read.",
     "Install the free Tesseract program and tick OCR in the scraper, or ask the publisher for the data as CSV or Excel."),
    (("zip bomb", "looks like a bomb", "did not open it", "did not read it", "too many layers", "entries overlap"),
     "The file was refused as unsafe",
     "Its structure matches files built to fill a disk or hide other files, so ScrapeDesk stopped before opening it.",
     "Do not open it elsewhere. Ask the publisher for another copy, or use another source."),
    (("limit of", "max_", "more than the limit", "ran for more than", "used more than"), "The file is over a size limit",
     "The file, or something inside it, is bigger than a safety limit set in the .env file.",
     "Choose a smaller file, or a range of pages or rows. Raise the limit in .env only for a file you trust."),
    (("doesn't recognise", "picture, not a data file", "only zip archives", "can't be read."),
     "This kind of file is not supported",
     "ScrapeDesk reads CSV, TSV, Excel (.xlsx), JSON, XML, PDF and ZIP files.",
     "Save the data as Excel (.xlsx) or CSV from the program that made it, then use that file."),
    (("no longer has the column", "tick at least one column"), "The chosen columns no longer fit the file",
     "The file's columns changed since the scraper was saved.",
     "Open the scraper, preview the file again and choose its columns."),
    (("no longer there",), "The uploaded file is gone",
     "The copy that was uploaded was deleted or never finished arriving.",
     "Upload the file again and select it in the scraper."),
    (("removed every row", "every row was a duplicate", "no rows", "no data rows", "no table", "no text was found",
      "no records", "is empty", "has no pages", "has no files"), "No usable rows were found in the file",
     "The file has no rows, or the filters, the sheet, the header row or the table method left none.",
     "Preview the file again. Check the sheet, the header row, the row filters and, for a PDF, the table method."),
    (("damaged", "isn't valid", "can't be read as", "binary data", "cut off", "nested too deeply", "isn't a list of records"),
     "The file could not be read",
     "The file is damaged, cut short or is not the kind of file its name says.",
     "Download it again, or open it in its own program and save a fresh copy as CSV or Excel."),
)
FILE_FALLBACK = ("The file could not be imported", "The importer stopped before it had read the whole file.",
                 "Open the scraper, preview the file again and read the message shown there.")


def file_guidance(message):
    for phrases, *answer in FILE_RULES:
        if any(phrase in message for phrase in phrases):
            return tuple(answer)
    return None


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
                "Respect the restriction. Check the publisher’s official API or downloadable datasets, "
                "or use another authorized source of the same information.")
    found = file_guidance(message) if run["config"].get("mode") == "file" else None
    if found:  # a file's own wording first: a count such as "5,401 files" must not be read as an HTTP status
        return found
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
    if run["config"].get("mode") == "file" and status in ("failed", "partial"):
        return FILE_FALLBACK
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
                "Stop automated requests. Check whether the publisher offers an authorized API or dataset, "
                "or use another authorized source of the same information.")
    if status == "interrupted":
        return ("Run interrupted", "The worker stopped before finishing its saved work.",
                "Check disk space and credential availability. Review saved rows before resuming.")
    return ("Run ended early", "The worker could not complete the request or extraction.",
            "Check the local log, confirm the address and preview one page before retrying.")


def report(run, meter):
    result = {"version": __version__, "run": int(run["id"]), "pages": int(run["pages"]),
              "rows": int(run["items"]), "diagnosis": guidance(run)}
    for key, value, allowed in (
        ("engine", run["config"].get("mode"), ("http", "browser", "api", "file")),
        ("status", run["status"], ("queued", "running", "completed", "partial", "failed", "blocked",
                                    "paused", "stopped", "interrupted", "waiting_auth", "waiting_verification")),
    ):
        result[key] = value if value in allowed else "unknown"
    if meter:
        result["metrics"] = {k: meter[k] for k in ("bytes", "requests", "success", "failed", "seconds", "duplicates")
                             if type(meter.get(k)) in (int, float)}
    return result
