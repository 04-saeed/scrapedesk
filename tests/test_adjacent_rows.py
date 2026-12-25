"""A listing whose facts sit in the table row below each headline (the layout of Hacker News), and the way a requested
column that is not there is explained. The page is invented; only its markup is modelled on the real thing."""

import re
from types import SimpleNamespace

import pytest

from app.engine import assistant, detect, smart
from app.engine.extract import extract_rows_with_links, looks_js_rendered
from app.main import preview_gaps
from app.models import FieldRule

URL = "https://news.example.org/news"
WANTED = "title, article URL, author, points, age and comments"


def kind_of(number: int) -> str:
    # The two jobs come after the twentieth record, so the first twenty (the part a detector looks at) all have a vote arrow.
    return "job" if number in (24, 29) else "ask" if number % 7 == 0 else "story"


def front_page(count=30, profile_class=' class="hnuser"', extras=0, base=""):
    """Stories link to other sites, "Ask" posts link to a page of their own (a relative address), jobs have no
    vote arrow, points, author or comments. Every headline row is followed by a differently shaped row of facts."""
    rows = []
    for number in range(1, count + 1):
        ident, kind = 1000 + number, kind_of(number)
        href = f"item?id={ident}" if kind == "ask" else f"https://site{number}.example.net/articles/{number}"
        site = "" if kind == "ask" else (f'<span class="sitebit comhead"> (<a href="from?site=site{number}.example.net">'
                                         f'<span class="sitestr">site{number}.example.net</span></a>)</span>')
        vote = "" if kind == "job" else (f'<a id="up_{ident}" href="vote?id={ident}&amp;how=up&amp;goto=news">'
                                          '<div class="votearrow" title="upvote"></div></a>')
        rows.append(f'<tr class="athing submission" id="{ident}"><td class="title"><span class="rank">{number}.</span></td>'
                    f'<td class="votelinks"><center>{vote}</center></td><td class="title"><span class="titleline">'
                    f'<a href="{href}">Title number {number}</a>{site}</span></td></tr>')
        padding = "".join(f'<span class="extra{n}">extra {n}</span>' for n in range(extras))
        if kind == "job":
            facts = f'<span class="age"><a href="item?id={ident}">{number} hours ago</a></span>'
        else:
            comments = "discuss" if number % 5 == 0 else f"{number * 3}&nbsp;comments"
            facts = (f'<span class="score" id="score_{ident}">{number * 10} points</span> by '
                     f'<a href="user?id=person{number}"{profile_class}>person{number}</a> '
                     f'<span class="age"><a href="item?id={ident}">{number} hours ago</a></span> | '
                     f'<a href="hide?id={ident}&amp;goto=news">hide</a> | <a href="item?id={ident}">{comments}</a>')
        rows.append(f'<tr><td colspan="2"></td><td class="subtext"><span class="subline">{facts}{padding}</span></td></tr>')
        rows.append('<tr class="spacer" style="height:5px"></tr>')
    return (f'<html><head>{base}<title>News</title></head><body><table id="hnmain"><tr><td><table class="itemlist">'
            + "".join(rows) + '<tr><td class="title"><a href="?p=2" class="morelink" rel="next">More</a></td></tr>'
            '</table></td></tr></table></body></html>')


def read_all(html, answer, url=URL):
    item = answer["suggestions"][0]
    rules = [FieldRule(**field) for field in item["fields"]]
    return item, [row for row, _ in extract_rows_with_links(html, url, item["item_selector"], rules)]


@pytest.mark.parametrize("profile_class", [' class="hnuser"', ""])
def test_every_requested_column_is_found_with_or_without_a_class_on_the_profile_link(profile_class):
    html = front_page(profile_class=profile_class)
    answer = assistant.advise({"suggestions": detect.detect(html, URL)}, WANTED, dict(html=html, url=URL), "http")
    item, rows = read_all(html, answer)
    assert item["count"] == len(rows) == 30
    assert {"title", "link", "author", "score", "age", "comments"} <= {field["name"] for field in item["fields"]}
    for number, row in enumerate(rows, start=1):
        assert row["title"] == f"Title number {number}"
        if kind_of(number) == "job":
            assert (row["author"], row["score"], row["comments"]) == ("", "", "")
            assert row["age"] == f"{number} hours ago"
        else:
            # each record gets the facts of its own row below, never those of a neighbour
            assert (row["author"], row["score"]) == (f"person{number}", f"{number * 10} points")
            assert row["age"] == f"{number} hours ago"


def test_the_headline_is_the_link_not_a_vote_hide_or_site_address():
    html = front_page()
    answer = assistant.advise({"suggestions": detect.detect(html, URL)}, WANTED, dict(html=html, url=URL), "http")
    _, rows = read_all(html, answer)
    for number, row in enumerate(rows, start=1):
        if kind_of(number) == "ask":
            assert row["link"] == f"https://news.example.org/item?id={1000 + number}"  # a relative address, made absolute
        else:
            assert row["link"] == f"https://site{number}.example.net/articles/{number}"
        assert not re.search(r"/(vote|hide|from|flag)\?", row["link"])


def test_relative_addresses_follow_the_base_of_the_page_in_every_kind_of_column():
    html = front_page(base='<base href="https://news.example.org/front/">')
    answer = assistant.advise({"suggestions": detect.detect(html, URL)}, WANTED, dict(html=html, url=URL), "http")
    item, rows = read_all(html, answer)
    assert rows[6]["link"] == "https://news.example.org/front/item?id=1007"
    assert item["rows"][0]["link"] == "https://site1.example.net/articles/1"
    attribute = [FieldRule(name="address", selector=".titleline a", type="attribute", attribute="href")]
    assert extract_rows_with_links(html, URL, "tr.athing", attribute)[6][0]["address"] == rows[6]["link"]
    assert extract_rows_with_links(html, URL, "tr.athing", attribute)[0][0]["address"] == rows[0]["link"]


def test_the_column_limit_does_not_push_a_requested_column_out():
    html = front_page(extras=10)  # ten more labelled values in every row of facts
    answer = assistant.advise({"suggestions": detect.detect(html, URL)}, WANTED, dict(html=html, url=URL), "http")
    assert {"author", "score", "age", "comments"} <= {field["name"] for field in answer["suggestions"][0]["fields"]}


def test_a_requested_column_that_is_not_there_is_explained_and_so_is_a_partly_empty_one():
    html = front_page()
    answer = assistant.advise({"suggestions": detect.detect(html, URL)}, WANTED + ", price", dict(html=html, url=URL), "http")
    advice = answer["advice"]
    assert "Not identified in this sample — price." in advice
    assert any(line.startswith("Why: no repeating value") for line in advice)
    assert any(line.startswith("What to do: pick the value yourself") for line in advice)
    partly = next(line for line in advice if line.startswith("Not filled in for every record"))
    for name in ("author", "score", "comments"):
        assert f"{name} (empty in 2 of 30)" in partly  # the two job posts, found by looking at every record
    assert "age (" not in partly  # a job post does have an age


def test_a_request_that_is_fully_met_says_nothing_is_missing():
    html = front_page(count=12)
    answer = assistant.advise({"suggestions": detect.detect(html, URL)}, "title and link", dict(html=html, url=URL), "http")
    assert not any(line.startswith(("Not identified", "Why:", "What to do:")) for line in answer["advice"])


def test_the_first_page_preview_names_empty_and_partly_empty_columns():
    settings = SimpleNamespace(
        fields=[SimpleNamespace(name="title"), SimpleNamespace(name="price"), SimpleNamespace(name="author")],
        detail_fields=[SimpleNamespace(name="phone"), SimpleNamespace(name="notes")])
    rows = [{"title": "a", "price": "", "author": "x", "phone": "1", "notes": ""},
            {"title": "b", "price": "", "author": "", "phone": "", "notes": ""},
            {"title": "c", "price": "", "author": "z"}]
    gaps = preview_gaps(rows, settings, rows[:2])  # only the first two rows had their detail page read
    assert gaps["empty_columns"] == ["price", "notes"]
    assert gaps["partly_empty_columns"] == [{"name": "author", "empty": 1, "of": 3}, {"name": "phone", "empty": 1, "of": 2}]
    assert preview_gaps([], settings, []) == {"empty_columns": [], "partly_empty_columns": []}


SHELL = '<html><head><title>Docs</title></head><body><main><p>{text}</p>{part}</main><script src="/app.js"></script></body></html>'


def test_smart_mode_says_why_it_chose_the_browser_for_an_empty_component():
    page = SHELL.format(text="Welcome to the catalogue. " * 20, part="<result-list></result-list>")
    assert looks_js_rendered(page)
    decision = smart.decide(200, "text/html", URL, page)
    assert (decision.mode, decision.classification) == ("browser", "js_rendered")
    assert "web components" in decision.reason and "almost no content" not in decision.reason


@pytest.mark.parametrize("part, script", [("<result-list>Filled in already</result-list>", True),
                                          ("<result-list></result-list>", False)])
def test_a_filled_in_component_or_a_page_without_a_script_is_not_called_javascript_built(part, script):
    page = SHELL.format(text="Welcome to the catalogue. " * 20, part=part)
    if not script:
        page = page.replace('<script src="/app.js"></script>', "")
    assert not looks_js_rendered(page)
    assert smart.decide(200, "text/html", URL, page).classification == "empty"
