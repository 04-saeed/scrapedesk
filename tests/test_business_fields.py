"""The business columns a scraper can be told to collect, and what it does when a page does not have a value.

Everything runs against the practice page /demo/places (made-up businesses; every address ends in .test), through the real
application and the worker. Nothing here touches a live site, and none of it was run on Windows."""

import pytest

COLUMNS = [  # (column, selector, type) the way a person fills in the "What to collect" step
    ("Business name", "h3.name", "text"),
    ("Phone", "a.phone", "phone"),
    ("Email", "a.email", "email"),
    ("Website", "a.website", "link"),
    ("Address", "span.street", "text"),
    ("City", "span.city", "text"),
    ("State", "span.state", "text"),
    ("ZIP code", "span.zip", "text"),
    ("Country", "span.country", "text"),
    ("Industry", "span.industry", "text"),
    ("Category", "span.category", "text"),
    ("Description", "p.description", "text"),
    ("Product name", "span.product", "text"),
    ("Price", "span.price", "text"),
    ("Rating", "span.rating", "text"),
    ("Social link", "ul.social a", "link"),
]

FIRST = {  # the one record that has every column
    "Business name": "Cedar Labs Consulting", "Phone": "+962 7 9012 3456", "Email": "contact@cedarlabs.test",
    "Website": "https://cedarlabs.test", "Address": "12 Rainbow St", "City": "Amman", "State": "Amman Governorate",
    "ZIP code": "11181", "Country": "Jordan", "Industry": "Technology", "Category": "Software",
    "Description": "Software consulting for small firms.", "Product name": "Systems audit", "Price": "250 JOD",
    "Rating": "4.6 / 5", "Social link": "https://social.example.test/cedarlabs",
}


@pytest.fixture(scope="module")
def rows(server):
    config = {"start_url": server.url + "/demo/places", "name": "Business columns", "mode": "http", "delay": 0.1,
              "item_selector": "article.place", "key_field": "Business name",
              "fields": [{"name": name, "selector": selector, "type": kind} for name, selector, kind in COLUMNS]}
    created = server.client.post("/api/scrapers", json=config)
    assert created.status_code == 201, created.text
    run = server.run_to_end(created.json()["id"])
    assert (run["status"], run["items"]) == ("completed", 3), run
    found = server.client.get(f"/api/runs/{run['id']}/items").json()["rows"]
    return {row["Business name"]: row for row in found}


@pytest.mark.parametrize("column", [name for name, _, _ in COLUMNS])
def test_every_business_column_can_be_collected(rows, column):
    assert rows["Cedar Labs Consulting"][column] == FIRST[column]


def test_a_value_the_page_does_not_have_stays_empty(rows):
    """Nothing is borrowed from the record next to it and nothing is invented."""
    studio = rows["Wadi Studio"]
    for column in ("Phone", "Website", "Product name", "Price", "Rating", "Social link"):
        assert studio[column] in ("", None), (column, studio[column])
    assert studio["Email"] == "studio@wadistudio.test" and studio["City"] == "Irbid"
    minimal = rows["Aqaba Systems"]
    for column in ("Email", "Website", "Address", "State", "ZIP code", "Industry", "Description", "Product name", "Price",
                   "Rating", "Social link"):
        assert minimal[column] in ("", None), (column, minimal[column])
    assert minimal["Phone"] == "+962 3 201 7744" and minimal["Country"] == "Jordan"


def test_the_preview_shows_the_same_columns_before_anything_is_saved(server):
    body = {"start_url": server.url + "/demo/places", "mode": "http", "item_selector": "article.place",
            "fields": [{"name": name, "selector": selector, "type": kind} for name, selector, kind in COLUMNS]}
    response = server.client.post("/api/preview", json=body)
    assert response.status_code == 200, response.text
    first = response.json()["rows"][0]
    assert {key: first[key] for key in FIRST} == FIRST
