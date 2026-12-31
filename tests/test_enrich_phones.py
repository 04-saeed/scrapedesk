"""Offline only. Run with the Python environment used by the lead pipeline."""
import json

import pytest

pd = pytest.importorskip("pandas")
from scripts import enrich_phones as pipeline

ADDRESS = "123 Example St, Example City, TX 78212"
PHONE = "+12105550123"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("SKIPTRACE_API_KEY", "secret-test-token")
    monkeypatch.setenv("APIFY_ACTOR_ID", "thermostatic~skiptrace")
    monkeypatch.setattr(pipeline.requests, "post", lambda *a, **k: pytest.fail("Unexpected network call"))


def respond(monkeypatch, body, status=201, kind="application/json"):
    def post(url, **kwargs):
        assert "secret-test-token" not in url
        assert kwargs["headers"]["Authorization"] == "Bearer secret-test-token"
        assert kwargs["json"] == {"street_citystatezip": ["123 Example St; Example City TX 78212"]}
        assert not kwargs["allow_redirects"]
        result = pipeline.requests.Response()
        result.status_code = status
        result.headers["Content-Type"] = kind
        result._content = body.encode()
        return result
    monkeypatch.setattr(pipeline.requests, "post", post)


@pytest.mark.parametrize("body,status,kind,diagnostic", [
    ("[]", 201, "application/json", "empty dataset"),
    ("secret-test-token", 401, "text/plain", "401"),
    ("<html>secret-test-token", 200, "text/html", "non-JSON"),
    ("{", 201, "application/json", "invalid JSON"),
    ('[{"unexpected":"secret-test-token"}]', 201, "application/json", "unexpected"),
    ('[{"phones":[{"number":"invalid"}]}]', 201, "application/json", "no valid"),
])
def test_retry_without_negative_cache(monkeypatch, capsys, body, status, kind, diagnostic):
    respond(monkeypatch, body, status, kind)
    queue = pd.DataFrame([dict(address=ADDRESS, norm_addr="test")])
    cache = {}
    assert pipeline.enrich(queue, cache) == 1
    assert cache == {}
    output = capsys.readouterr().out
    assert diagnostic in output and "secret-test-token" not in output


def test_positive_only(monkeypatch):
    respond(monkeypatch, json.dumps([{"phones": [{"number": PHONE}]}]))
    queue = pd.DataFrame([dict(address=ADDRESS, norm_addr="test")])
    cache = {"test": ""}
    assert pipeline.enrich(queue, cache) == 1
    assert not cache["test"]
    queue["verified_business_phone"] = PHONE
    assert pipeline.enrich(queue, cache) == 1
    assert cache == {"test": PHONE}
    assert pipeline.enrich(queue, cache) == 0


def test_timeout(monkeypatch, capsys):
    def timeout(*args, **kwargs):
        raise pipeline.requests.Timeout("secret-test-token")
    monkeypatch.setattr(pipeline.requests, "post", timeout)
    assert not pipeline.lookup_phone_api({"address": ADDRESS})
    assert "secret-test-token" not in capsys.readouterr().out
