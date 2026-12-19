import time

import pytest

from app.models import ScraperConfig


def settings(url):
    return dict(start_url=url, item_selector="article.product-card", fields=[{"name": "title"}], delay=20)


def test_legacy_default_and_bounds():
    values = settings("https://shop.test/")
    assert ScraperConfig(**values).max_runtime_seconds == 0
    for limit in (-1, 604801):
        with pytest.raises(ValueError, match="max_runtime_seconds"):
            ScraperConfig(**values, max_runtime_seconds=limit)


def test_dispatcher_stops_real_worker_at_deadline(server):
    data = settings(server.url + "/demo/shop")
    response = server.client.post("/api/scrapers", json=dict(data, max_runtime_seconds=2))
    assert response.status_code == 201
    run = server.run_to_end(response.json()["id"], timeout=30)
    assert run["status"] == "stopped" and "Time limit" in run["message"]
    time.sleep(1)
    assert server.client.get(f"/api/runs/{run['id']}").json()["status"] == "stopped"
