import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from playwright.sync_api import sync_playwright

from app import config, db, main, vault
from app.engine import ai

KEY = "synthetic-test-provider-key"
ANSWER = json.dumps({"item_selector": "li", "fields": [{"name": "title"}]})


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(config, "SECRET_STORE", "file")
    monkeypatch.setattr(config, "AI_BASE_URL", "https://provider.example/v1")
    monkeypatch.setattr(config, "AI_API_KEY", "")
    vault.reset()
    db.init()
    yield
    vault.reset()


@pytest.mark.parametrize("provider,endpoint", [
    ("ollama", "http://127.0.0.1:11434/v1/chat/completions"),
    ("openai", "https://api.openai.com/v1/chat/completions"),
    ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"),
    ("claude", "https://api.anthropic.com/v1/messages"),
])
def test_fixed_provider_request(provider, endpoint):
    url, headers, body = ai.request_data(ai.Settings(provider=provider, model="demo", api_key=KEY), "sample")
    assert url == endpoint and body["model"] == "demo"
    assert body["messages"][-1] == {"role": "user", "content": "sample"}
    assert ("Authorization" in headers) == (provider != "ollama")
    if provider == "claude":
        assert headers["anthropic-version"] and body["system"] and body["max_tokens"] == 1024


def test_endpoint_binding_and_key_mask(store, monkeypatch):
    saved = main.update_ai_settings(ai.Settings(provider="compatible", api_key=KEY, model="test"))
    assert saved["has_key"] and saved["enabled"]
    assert KEY not in json.dumps(saved) and KEY not in db.meta_get("ai-settings")
    ai.save_settings(ai.Settings(provider="compatible", model="new", api_key="********"))
    assert ai.settings().api_key == KEY
    with pytest.raises(ValueError):
        ai.save_settings(ai.Settings(provider="openai", model="new", api_key="********"))
    monkeypatch.setattr(config, "AI_BASE_URL", "https://another.example/v1")
    assert not ai.available() and not ai.settings().api_key
    monkeypatch.setattr(config, "AI_BASE_URL", "http://untrusted.example/v1")
    assert not ai.Settings(provider="compatible", model="test").ready()


def test_ai_cache_daily_quota_and_cost(store, monkeypatch):
    ai.save_settings(ai.Settings(provider="claude", api_key=KEY, model="demo", input_rate=2, output_rate=4, limit=1))
    calls = []

    def fake_send(selected, prompt):
        calls.append(prompt)
        return {"content": [{"type": "text", "text": ANSWER}], "usage": {"input_tokens": 100, "output_tokens": 25}}

    monkeypatch.setattr(ai, "send", fake_send)
    for _ in range(2):
        assert ai.suggest("<ul><li>hidden</li></ul>", "product title").item_selector == "li"
    assert len(calls) == 1 and "hidden" not in calls[0]
    with pytest.raises(ai.UsageLimit):
        ai.suggest("<p>different</p>", "product title")
    stats = main.ai_settings()["usage"]
    assert stats["hits"] == 1 and stats["requests"] == 1
    assert stats["estimated_usd"] == pytest.approx(0.0003)
    assert (stats["input"], stats["output"]) == (100, 25)


def test_atomic_daily_limit(store):
    selected = ai.Settings(provider="ollama", model="test", limit=3)

    def claim(_):
        try:
            ai.usage(selected, reserve=True)
            return True
        except ai.UsageLimit:
            return False

    with ThreadPoolExecutor(5) as pool:
        assert sum(pool.map(claim, range(10))) == 3


def test_browser_mock_connection_and_usage(server):
    assert server.client.post("/api/ai/test").status_code == 409
    before = server.client.get("/api/ai/settings").json()
    assert before["provider"] == "compatible" and not before["has_key"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.on("dialog", lambda dialog: dialog.accept())
            page.goto(server.url + "/#/ai")
            with page.expect_response(lambda r: "/api/ai/test?" in r.url) as response:
                page.get_by_role("button", name="Test saved connection").click()
            assert response.value.ok
            assert response.value.json()["usage"]["requests"] == before["usage"]["requests"] + 1
            page.get_by_text("Received a valid selector response.", exact=True).wait_for()
        finally:
            browser.close()
