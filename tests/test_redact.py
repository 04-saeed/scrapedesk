"""Secrets must not appear in logs, error messages, run records or anything else that is shown or saved."""

import io
import subprocess
import sys

import pytest
from conftest import ROOT

from app import config, redact


@pytest.fixture(autouse=True)
def nothing_registered():
    redact.forget_registered()
    yield
    redact.forget_registered()


# ---------------------------------------------------------------- patterns (secrets ScrapeDesk does not know about)

HIDDEN_CASES = [
    ("GET https://api.example.com/v1/items?page=2&api_key=abcd1234efgh&limit=5", "abcd1234efgh"),
    ("https://api.example.com/v1?apikey=abcd1234efgh", "abcd1234efgh"),
    ("https://x.test/?access_token=tok_live_9f8e7d6c", "tok_live_9f8e7d6c"),
    ("https://x.test/?sig=0a1b2c3d4e5f", "0a1b2c3d4e5f"),
    ("https://maps.test/?q=cafe&key=plainvalue99", "plainvalue99"),
    ("Authorization: Bearer abcdefghijklmnop123456", "abcdefghijklmnop123456"),
    ("Authorization: Basic dXNlcjpwYXNzd29yZA==", "dXNlcjpwYXNzd29yZA=="),
    ("authorization:  Token  abcdefghijklmnop", "abcdefghijklmnop"),
    ("X-Api-Key: my-very-secret-key", "my-very-secret-key"),
    ("Cookie: session=abc123def456; theme=dark", "abc123def456"),
    ("Set-Cookie: sid=zzzz9999; Path=/", "zzzz9999"),
    ("headers={'X-Api-Key': 'my-very-secret-key', 'Accept': 'application/json'}", "my-very-secret-key"),
    ('{"password": "hunter2!", "name": "bob"}', "hunter2!"),
    ("password=correct-horse-battery", "correct-horse-battery"),
    ("client_secret: s3cr3t-value-123", "s3cr3t-value-123"),
    ("proxy http://login:p%40ss-word@gw.example.test:823 failed", "p%40ss-word"),
    ("https://user:pw-1234@example.com/path", "pw-1234"),
    # Made-up look-alikes. They are written in two pieces so that no whole token appears in the source file:
    # secret scanners (including GitHub's push protection) would otherwise flag them as real keys.
    ("aws key AKIA" "IOSFODNN7EXAMPLE here", "AKIA" "IOSFODNN7EXAMPLE"),
    ("openai sk-" "abcdefghijklmnopqrstuvwx used", "sk-" "abcdefghijklmnopqrstuvwx"),
    ("google AIza" "SyA-abcdefghijklmnopqrstuvwxyz123456 used", "AIza" "SyA-abcdefghijklmnopqrstuvwxyz123456"),
    ("github ghp_" "abcdefghijklmnopqrstuvwxyz0123456789 used", "ghp_" "abcdefghijklmnopqrstuvwxyz0123456789"),
    ("slack xoxb-" "1234567890-abcdefghij used", "xoxb-" "1234567890-abcdefghij"),
    ("jwt eyJ" "hbGciOiJIUzI1NiJ9.eyJ" "zdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U ok",
     "dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"),
    ("-----BEGIN RSA PRIV" "ATE KEY-----\nMIIEvQIBADANBg\n-----END RSA PRIV" "ATE KEY-----", "MIIEvQIBADANBg"),
]


@pytest.mark.parametrize(("text", "secret"), HIDDEN_CASES)
def test_things_that_look_like_secrets_are_hidden(text, secret):
    assert secret not in redact.redact(text)


UNCHANGED_CASES = [
    "Crawled (200) <GET https://books.toscrape.com/catalogue/page-2.html> (referer: None)",
    "The key field must be one of the columns",
    "Using key field: title, 3 columns",
    "this token is not valid, try again. The password field is required.",
    "Spider closed (finished) after 3 pages, 60 items",
    "https://example.com/products?page=2&sort=price&category=books",
    "mailto:someone@example.com and //host/path@thing",
]


@pytest.mark.parametrize("text", UNCHANGED_CASES)
def test_ordinary_text_is_left_alone(text):
    assert redact.redact(text) == text


def test_hiding_is_repeatable():
    once = redact.redact("Authorization: Bearer abcdefghijklmnop123456 and ?api_key=zzzzzzzz")
    assert redact.redact(once) == once and "[hidden]" in once


# ---------------------------------------------------------------- values ScrapeDesk knows

def test_known_values_are_hidden_in_every_spelling():
    redact.register("pa ss/word+1")
    for spelling in ("pa ss/word+1", "pa%20ss%2Fword%2B1", "pa+ss%2Fword%2B1"):
        assert spelling not in redact.redact(f"it failed with {spelling} in the address")


def test_a_registered_value_is_hidden_even_when_nothing_around_it_looks_secret():
    redact.register("zebra-giraffe-4411")
    assert redact.redact("the value zebra-giraffe-4411 appears") == "the value [hidden] appears"


def test_extra_values_apply_to_one_call_only():
    assert "orange-pelican-77" not in redact.redact("a orange-pelican-77 b", extra=["orange-pelican-77"])
    assert "orange-pelican-77" in redact.redact("a orange-pelican-77 b")


def test_very_short_values_are_not_treated_as_secrets():
    redact.register("ab")
    assert redact.redact("a lab is a place") == "a lab is a place"


def test_the_proxy_password_and_ai_key_from_the_settings_are_hidden(monkeypatch):
    monkeypatch.setattr(config, "PROXY_URL", "http://login:p%40ss-word@gw.example.test:823")
    monkeypatch.setattr(config, "AI_API_KEY", "key-123456")
    log = "proxy http://login:p%40ss-word@gw.example.test:823 auth p@ss-word key key-123456 ok"
    assert redact.redact(log) == "proxy [hidden] auth [hidden] key [hidden] ok"
    assert config.hide_secrets(log) == "proxy [hidden] auth [hidden] key [hidden] ok"


# ---------------------------------------------------------------- sample rows

def test_sample_rows_hide_only_the_exact_secrets_that_are_known():
    rows = [{"token": "BTC", "note": "hello Bearer abcdefgh12345678", "n": 3, "tags": ["a", "x-secret-9999"]},
            {"password": "plain words", "url": "https://example.test/?api_key=not-known-to-us"}]
    shown = redact.hide_known(rows, ["Bearer abcdefgh12345678", "abcdefgh12345678", "x-secret-9999"])
    assert shown[0] == {"token": "BTC", "note": "hello [hidden]", "n": 3, "tags": ["a", "[hidden]"]}
    # no guessing from the names or the look of a value: a column called password is the person's own data
    assert shown[1] == rows[1]
    assert rows[0]["note"].endswith("12345678")  # the original is not changed


def test_sample_rows_hide_every_spelling_of_a_known_secret_and_the_registered_ones():
    redact.register("sample-secret value/1")
    shown = redact.hide_known({"a": "x sample-secret%20value%2F1 y", "b": "sample-secret value/1"})
    assert shown == {"a": "x [hidden] y", "b": "[hidden]"}


# ---------------------------------------------------------------- structured data

def test_structured_data_is_cleaned_by_name_and_by_content():
    data = {"api_key": "abc12345", "note": "fine", "Authorization": "Bearer abcdefghijklmnop",
            "nested": {"url": "https://x.test/?token=zzzz9999", "list": ["ok", "password=abc12345"]}, "count": 3}
    cleaned = redact.redact_data(data)
    assert cleaned["api_key"] == "[hidden]" and cleaned["Authorization"] == "[hidden]"
    assert cleaned["note"] == "fine" and cleaned["count"] == 3
    assert "zzzz9999" not in str(cleaned) and "abc12345" not in str(cleaned)
    assert data["api_key"] == "abc12345"  # the original is untouched


def test_empty_secret_fields_stay_empty():
    assert redact.redact_data({"api_key": "", "token": None}) == {"api_key": "", "token": None}


def test_query_parameters_can_be_removed_from_an_address():
    url = "https://api.test/v1?page=2&api_key=SECRET&x=1"
    assert redact.strip_query_parameters(url, ["api_key"]) == "https://api.test/v1?page=2&x=1"
    assert redact.strip_query_parameters(url, []) == url
    assert redact.strip_query_parameters("https://api.test/v1", ["api_key"]) == "https://api.test/v1"


# ---------------------------------------------------------------- a process's own output

def test_a_wrapped_stream_hides_what_is_written():
    target = io.StringIO()
    redact.register("walrus-secret-5521")
    stream = redact.RedactingStream(target)
    stream.write("the walrus-secret-5521 is here\n")
    stream.flush()
    assert target.getvalue() == "the [hidden] is here\n"


SCRIPT = """
import logging, sys
from app import redact
redact.install_in_this_process()
redact.register("walrus-secret-5521")
logging.basicConfig(level=logging.INFO)
print("printed walrus-secret-5521")
print("to stderr walrus-secret-5521", file=sys.stderr)
logging.getLogger("x").info("logged walrus-secret-5521 and ?api_key=other-key-9988")
try:
    raise RuntimeError("crash walrus-secret-5521")
except RuntimeError:
    logging.getLogger("x").exception("failed")
raise SystemExit("exit walrus-secret-5521")
"""


def test_everything_a_process_prints_is_cleaned():
    result = subprocess.run([sys.executable, "-c", SCRIPT], cwd=ROOT, capture_output=True, text=True, timeout=60)
    output = result.stdout + result.stderr
    assert "printed [hidden]" in output and "logged [hidden]" in output and "crash [hidden]" in output
    assert "walrus-secret-5521" not in output and "other-key-9988" not in output
