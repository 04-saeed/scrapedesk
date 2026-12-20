"""Deterministic field selection and workflow advice from observed page structure."""

import re

from app.engine import details
from app.engine.extract import find_next_url

GROUPS = {
    "name": {"name", "title", "headline", "company"},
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
    words = set(re.findall(r"[^\W_]+", text.casefold()))
    def singular(word):
        if word.endswith("sses"):
            return word[:-2]
        if word.endswith("s") and len(word) > 3 and not word.endswith(("ss", "ies")):
            return word[:-1]
        return word
    return {singular(word) for word in words}


def advise(answer, wanted, page, mode):
    words = terms(wanted)
    requested = {key for key, group in GROUPS.items() if words & group}
    ranked = []
    for item in answer["suggestions"]:
        keep = []
        found = set()
        detail = ""
        for field in item["fields"]:
            name = field["name"]
            if field.get("type") == "link" and field.get("selector"):
                urls = {r[name] for r in item["rows"] if r.get(name)}
                if len(urls) >= 2 and all(details.permitted(u, page["url"], set()) for u in urls):
                    detail = field["selector"]
            tokens = terms(name)
            matches = {key for key in requested if tokens & GROUPS[key]}
            if matches or tokens & words:
                found |= matches
                keep.append(field)
        selected = keep or item["fields"]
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
            steps.append("No requested names matched. Review all detected columns.")
        if missing:
            steps.append("Not identified in this sample — " + ", ".join(sorted(missing)) + ".")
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
        steps.append("No repeated records found. Try a results page or an authorized API.")
    answer["advice"] = steps
    return answer
