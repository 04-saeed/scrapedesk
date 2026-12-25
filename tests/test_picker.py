import json
import re

import pytest
from parsel import Selector
from playwright.sync_api import sync_playwright

from app.engine.extract import select
from app.engine.picker import snapshot


URL = "https://shop.example.org/"


def test_equivalent_selectors_and_safe_samples():
    html = """<article><h2>Example</h2><a href="/a">One</a><a href="/b">Two</a>
      <img src="/i.jpg" onerror="secretScript"><script>secretCode</script>
      <a href="mailto:desk@example.org">Office</a><a href="tel:+962790123456">Phone</a>
      <form><textarea>secretText</textarea><input value="secretValue"></form>
      <div hidden>secretMessage</div><p style="display: none">secretStyle</p></article>"""
    sample = snapshot(html, URL, "article")
    card, = sample["cards"]
    assert "secret" not in json.dumps(sample)
    item = Selector(text=html).css("article")[0]
    for node in card:
        assert select(item, node["css"])[0].root is select(item, node["xpath"])[0].root
    assert {key for node in card for key in node["values"]} == {"email", "phone", "image", "link", "text"}
    assert any(node["values"].get("link") == URL + "b" for node in card)


def test_table_sample_and_bounds():
    table = '<table><tr><th>Title</th><th>Price</th></tr>' + '<tr><td>A</td><td>5</td></tr>' * 30 + '</table>'
    result = snapshot(table, URL, "")
    assert len(result["cards"]) == 6
    assert result["cards"][0][-1]["xpath"] == "./td[2]"
    assert result["cards"][0][0]["label"] == "Whole item"
    with pytest.raises(ValueError):
        snapshot(table, URL, "td::text")


def test_pick_field_and_preview_in_chromium(server):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1200, "height": 900})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(30000)
            page.goto(server.url + "/#/new")
            page.get_by_label("Page address").fill(server.url + "/demo/shop")
            page.get_by_role("button", name="Pick a column visually").click()
            dialog = page.get_by_role("dialog")
            dialog.locator(".picker-value").filter(has_text="12.50 JOD").last.click()
            assert dialog.locator('[aria-pressed="true"]').count() == 6
            assert dialog.get_by_label("Field selector").input_value().startswith(":scope >")
            dialog.get_by_label("Selector language").select_option("xpath")
            assert dialog.get_by_label("Field selector").input_value().startswith("./")
            page.set_viewport_size({"width": 390, "height": 800})
            assert dialog.evaluate("d => d.scrollWidth <= d.clientWidth")
            dialog.get_by_label("New column name").fill("price")
            dialog.get_by_role("button", name="Add to columns").click()
            with page.expect_response(lambda r: r.url.endswith("/api/preview")) as response:
                page.get_by_role("button", name="Test on first page").click()
            assert response.value.json()["rows"][0] == {"price": "12.50 JOD"}
            assert not errors
        finally:
            browser.close()


def value_button(dialog, tag, value):
    """The sample button of one element: its small label is the tag, so a parent that merely contains the text is not it."""
    return dialog.locator(".picker-value").filter(has=dialog.page.locator("small", has_text=re.compile(f"^{tag}$"))).filter(has_text=value).first


def open_picker(page, server, path, item_selector=""):
    page.set_default_timeout(30000)
    page.goto(server.url + "/#/new")
    page.get_by_label("Page address").fill(server.url + path)
    if item_selector:
        page.get_by_placeholder("article.product", exact=True).fill(item_selector)
    page.get_by_role("button", name="Pick a column visually").click()
    return page.get_by_role("dialog")


def test_the_picker_shows_the_count_the_examples_the_selector_the_type_and_the_preview(server):
    """Six identical shop cards: clicking one price finds the same place in every card and says so."""
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1200, "height": 900})
            dialog = open_picker(page, server, "/demo/shop")
            dialog.locator(".picker-value").filter(has_text="12.50 JOD").last.click()
            assert dialog.locator(".picker-count").inner_text() == "6 of 6 sample items match"
            examples = dialog.locator(".picker-examples li").all_inner_texts()
            assert len(examples) == 3 and all(examples), "the first three values the selector finds"
            assert dialog.get_by_label("Field selector").input_value(), "the selector is shown"
            assert dialog.get_by_label("New column name").input_value().startswith("column_"), "a free column name is suggested"
            assert dialog.get_by_label("Extract as").input_value() == "text"
            dialog.get_by_label("Selector language").select_option("xpath")
            assert dialog.get_by_label("Field selector").input_value().startswith("./")
            dialog.get_by_label("Field selector").fill("./nothing-here")
            assert dialog.locator(".picker-count").inner_text().startswith("Custom selector"), "an edited selector is not claimed to match"
        finally:
            browser.close()


def test_a_phone_number_clicked_on_the_business_page_is_added_as_a_phone_column(server):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1200, "height": 900})
            dialog = open_picker(page, server, "/demo/places", "article.place")
            value_button(dialog, "a", "+962 7 9012 3456").click()
            dialog.get_by_label("Extract as").select_option("phone")
            assert dialog.locator(".picker-count").inner_text().endswith("of 3 sample items match")
            dialog.get_by_label("New column name").fill("phone")
            dialog.get_by_role("button", name="Add to columns").click()
            with page.expect_response(lambda r: r.url.endswith("/api/preview")) as response:
                page.get_by_role("button", name="Test on first page").click()
            assert response.value.json()["rows"][0]["phone"] == "+962 7 9012 3456"
        finally:
            browser.close()


@pytest.mark.parametrize("tag, value, kind", [
    ("h3", "Cedar Labs Consulting", "text"), ("a", "contact@cedarlabs.test", "email"), ("a", "+962 7 9012 3456", "phone"),
    ("a", "Website", "link"), ("span", "Systems audit", "text"), ("span", "250 JOD", "text"), ("Whole item", "Cedar Labs", "text")])
def test_the_picker_offers_the_kind_of_value_that_was_clicked(server, tag, value, kind):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1200, "height": 900})
            dialog = open_picker(page, server, "/demo/places", "article.place")
            value_button(dialog, tag, value).click()
            offered = dialog.get_by_label("Extract as").locator("option").evaluate_all("o => o.map(x => x.value)")
            assert kind in offered, offered
            assert dialog.locator(".picker-count").inner_text().endswith("sample items match")
        finally:
            browser.close()
