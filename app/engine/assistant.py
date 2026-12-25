"""Deterministic field selection and workflow advice from observed page structure."""

import re

from app.engine import details
from app.engine.detect import menu_only
from app.engine.extract import extract_rows, find_next_url
from app.models import FieldRule

CHECKED_ROWS = 500  # how many records are looked at for values that are missing from some of them

GROUPS = {
    "name": {"name", "title", "headline", "company"},
    "score": {"point", "score", "vote"},
    "comments": {"comment", "reply", "replies", "discussion"},
    "author": {"author", "user", "username", "creator", "submitter"},
    "age": {"age", "time", "timestamp", "date", "posted"},
    "description": {"description", "snippet", "summary"},
    "price": {"price", "cost", "amount"},
    "phone": {"phone", "telephone", "tel"},
    "email": {"email", "mail"},
    "address": {"address", "location"},
    "link": {"link", "url", "href"},
    "website": {"website", "homepage"},
    "image": {"image", "photo", "picture"},
    "category": {"category", "categories", "industry"},
}


def terms(text):
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text)
    words = set(re.findall(r"[^\W_]+", text.casefold()))
    def singular(word):
        if word.endswith("sses"):
            return word[:-2]
        if word.endswith("s") and len(word) > 3 and not word.endswith(("ss", "ies")):
            return word[:-1]
        return word
    return {singular(word) for word in words}


def field_terms(text):
    # Treat email addresses as one concept, separate from physical addresses.
    words = terms(text)
    if words & GROUPS["email"]:
        words.discard("address")
    return words


def request_terms(text):
    parts = re.split(
        r"\b(?:without|excluding|exclude|except|omit|skip|but not|do not include)\b",
        text, maxsplit=1, flags=re.I,
    )
    include, exclude = parts[0], parts[1] if len(parts) > 1 else ""

    def keywords(phrase):
        phrase = re.sub(r"\be-?mails?\s+address(?:es)?\b", "email", phrase, flags=re.I)
        return terms(phrase) - {"and", "or", "the", "a", "an", "business", "public", "number", "product"}

    excluded = keywords(exclude)
    for group in GROUPS.values():
        if group & excluded:
            excluded.update(group)
    return keywords(include) - excluded, excluded


def _partly_empty(item, page, mode):
    """(name, empty records, records) for each column that has a value in some records and not in others.

    Looks at every record on the page (up to CHECKED_ROWS), not just the few shown as a sample."""
    fields, rows = item["fields"], item["rows"]
    if mode != "api" and page.get("html") and item.get("item_selector"):
        try:
            rows = extract_rows(page["html"], page["url"], item["item_selector"],
                                [FieldRule(**field) for field in fields])[:CHECKED_ROWS]
        except (ValueError, KeyError, TypeError):
            rows = item["rows"]
    found = []
    for field in fields:
        blank = sum(1 for row in rows if not row.get(field["name"]))
        if rows and 0 < blank < len(rows):
            found.append((field["name"], blank, len(rows)))
    return found


def advise(answer, wanted, page, mode):
    words, excluded = request_terms(wanted)
    requested = {key for key, group in GROUPS.items() if words & group}
    had_records = bool(answer["suggestions"])
    ranked = []
    for item in answer["suggestions"]:
        keep = []
        eligible = []
        found = set()
        detail = ""
        for field in item["fields"]:
            name = field["name"]
            tokens = field_terms(name)
            if tokens & excluded:
                continue
            eligible.append(field)
            if field.get("type") == "link" and field.get("selector"):
                urls = {r[name] for r in item["rows"] if r.get(name)}
                if len(urls) >= 2 and all(details.permitted(u, page["url"], set()) for u in urls):
                    detail = field["selector"]
            matches = {key for key in requested if tokens & GROUPS[key]}
            if matches or tokens & words:
                found |= matches
                keep.append(field)
        selected = keep or eligible
        if not selected:
            continue
        rows = [{field["name"]: row.get(field["name"], "") for field in selected} for row in item["rows"]]
        ranked.append((len(found), len(keep), {**item, "fields": selected, "rows": rows,
                       "detail_candidate": detail if requested - found or words & {"detail", "profile"} else ""},
                       requested - found))
    ranked.sort(key=lambda entry: entry[:2], reverse=True)
    answer["suggestions"] = [entry[2] for entry in ranked]
    steps = []
    if ranked:
        _, matched, first, missing = ranked[0]
        if mode == "api":
            steps.append("Read the selected fields from the repeating JSON array.")
        else:
            steps.append(f"Extract {first['count']} records using the detected {first['kind']} structure.")
        if not matched:
            steps.append("No requested names matched. Review the remaining detected columns.")
        if missing:
            steps.append("Not identified in this sample — " + ", ".join(sorted(missing)) + ".")
            steps.append("Why: no repeating value in these records is named, labelled or marked like that, so nothing was "
                         "guessed. The page may not show it in the list, or it may only be on each item's own page.")
            steps.append("What to do: pick the value yourself with the visual sample, or open each item's page (deep "
                         "scraping) if the site allows it.")
        if partly := _partly_empty(first, page, mode):
            steps.append("Not filled in for every record — " + ", ".join(
                f"{name} (empty in {blank} of {total})" for name, blank, total in partly) + ". Records without a "
                "value keep an empty cell; nothing is filled in from another record.")
        if first["detail_candidate"]:
            steps.append("Distinct links on this site may lead to details. Verify permission and preview a sample.")
        if answer.get("next_button_selector"):
            steps.append("Use the detected Next button within the page limit.")
        elif answer.get("load_more_selector"):
            steps.append("Use Browser mode for the detected Load More button.")
        elif mode != "api" and find_next_url(page["html"], page["url"]):
            steps.append("Follow the detected next-page link within the page limit.")
        steps.append("Test the columns before saving.")
    else:
        if excluded and had_records:
            steps.append("No fields remained after exclusions. Review the description.")
        elif mode != "api" and menu_only(page["html"]):
            steps.append("This page looks like a navigation menu or an index of links, not a list of records. "
                         "Open the page that lists the items you want.")
        else:
            steps.append("No repeated records found. Try a results page or an authorized API.")
    answer["advice"] = steps
    return answer
