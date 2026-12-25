"""Phone numbers written without a country code are read as American or Jordanian (PHONE_REGIONS)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from app import config
from app.engine import extract
from app.engine.extract import extract_rows, find_phone, normalize_phone
from app.models import FieldRule

ROOT = Path(__file__).resolve().parent.parent


def rules(*specs):
    return [FieldRule(name=n, selector=s, type=t) for n, s, t in specs]


@pytest.mark.parametrize("text, expected", [
    ("Call (414) 286-5840 today", "+1 414-286-5840"),
    ("Office: 414-286-5840", "+1 414-286-5840"),
    ("Sales: (904) 555-0142", "+1 904-555-0142"),
    ("Toll free 1-800-555-0123 ext 4", "+1 800-555-0123 ext. 4"),
    ("Call +1 414 286 5840", "+1 414-286-5840"),
])
def test_finds_american_numbers_written_the_usual_way(text, expected):
    assert find_phone(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("079 123 4567", "+962 7 9123 4567"),
    ("Tel 06 553 0000 Amman", "+962 6 553 0000"),
    ("+962 6 553 0000", "+962 6 553 0000"),
])
def test_still_finds_jordanian_numbers(text, expected):
    assert find_phone(text) == expected


def test_the_number_that_comes_first_in_the_text_wins():
    assert find_phone("Call (414) 286-5840 or 079 123 4567") == "+1 414-286-5840"
    assert find_phone("Call 079 123 4567 or (414) 286-5840") == "+962 7 9123 4567"


@pytest.mark.parametrize("text", [
    "Asking price $285,000 at 2910 North 9th Street",
    "Built in 1998, 3 bed / 2 bath, 1,450 sq ft",
    "No number here",
    "",
])
def test_prices_and_addresses_are_not_phone_numbers(text):
    assert find_phone(text) == ""


@pytest.mark.parametrize("raw, expected", [
    ("4142865840", "+1 414-286-5840"),
    ("(414) 286-5840", "+1 414-286-5840"),
    ("+962790123456", "+962 7 9012 3456"),
    ("0791234567", "+962 7 9123 4567"),
    ("call us", "call us"),
    ("  call us  ", "call us"),
])
def test_normalize_phone_handles_both_countries_and_keeps_text_it_cannot_read(raw, expected):
    assert normalize_phone(raw) == expected


def test_a_listing_row_can_hold_address_price_type_and_phone():
    html = ("<div class='home'><h3>2910 North 9th Street</h3><span class='price'>$500</span>"
            "<span class='type'>Single Family</span><p>Questions? Call (414) 286-5840.</p></div>")
    rows = extract_rows(html, "https://homes.test/", "div.home", rules(
        ("address", "h3", "text"), ("price", ".price", "text"), ("home_type", ".type", "text"),
        ("phone", "p", "phone")))
    assert rows == [{"address": "2910 North 9th Street", "price": "$500", "home_type": "Single Family",
                     "phone": "+1 414-286-5840"}]


def test_a_tel_link_without_a_plus_sign_is_read_too():
    html = "<div class='home'><a href='tel:4142865840'>Call</a></div>"
    rows = extract_rows(html, "https://homes.test/", "div.home", rules(("phone", "a", "phone")))
    assert rows[0]["phone"] == "+1 414-286-5840"


def test_default_countries_are_jordan_and_the_united_states(monkeypatch):
    monkeypatch.delenv("PHONE_REGIONS", raising=False)
    assert config._phone_regions("") == ("JO", "US")


def test_the_setting_can_name_other_countries_and_keeps_their_order(monkeypatch):
    assert config._phone_regions("us") == ("US",)
    assert config._phone_regions("GB, us ,GB") == ("GB", "US")


def test_an_unknown_country_code_is_reported_and_skipped(monkeypatch):
    monkeypatch.setattr(config, "CONFIG_WARNINGS", [])
    assert config._phone_regions("US,ZZ") == ("US",)
    assert len(config.CONFIG_WARNINGS) == 1 and "'ZZ'" in config.CONFIG_WARNINGS[0]


def test_a_setting_with_no_usable_code_falls_back_to_the_default(monkeypatch):
    monkeypatch.setattr(config, "CONFIG_WARNINGS", [])
    assert config._phone_regions("ZZ,QQ") == ("JO", "US")
    assert any("using JO,US instead" in w for w in config.CONFIG_WARNINGS)


def test_only_one_country_means_only_its_numbers_are_read_without_a_plus(monkeypatch):
    monkeypatch.setattr(extract, "PHONE_REGIONS", ("US",))
    assert find_phone("079 123 4567") == ""  # a Jordanian number in national form is not an American one
    assert find_phone("(414) 286-5840") == "+1 414-286-5840"
    assert find_phone("+962 7 9123 4567") == "+962 7 9123 4567"  # with a plus it is always right


def test_the_environment_setting_reaches_the_extractor(tmp_path):
    """A fresh program that starts with PHONE_REGIONS=US in its environment reads only American numbers without a plus."""
    code = ("from app.engine import extract; "
            "print(extract.PHONE_REGIONS, repr(extract.find_phone('079 123 4567')), repr(extract.find_phone('(414) 286-5840')))")
    environment = {**os.environ, "PHONE_REGIONS": "US", "DATA_DIR": str(tmp_path)}
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=environment, capture_output=True, text=True,
                          timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "('US',) '' '+1 414-286-5840'"
