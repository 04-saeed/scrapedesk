"""Opt-in controlled workload. Run pytest -s tests/benchmark_workflows.py."""
import time

from app import db, explorer


def observe(server, settings, expected, recover=False):
    response = server.client.post("/api/scrapers", json=settings)
    response.raise_for_status()
    scraper = response.json()["id"]
    begin = time.perf_counter()
    rid = server.client.post(f"/api/scrapers/{scraper}/run").json()["run_id"]
    path = f"/api/runs/{rid}"
    samples = []
    paused = False
    try:
        while time.perf_counter() - begin < 120:
            run = server.client.get(path).json()
            if run.get("resources"):
                samples.append(run["resources"])
            if run["status"] not in ("queued", "running"):
                break
            if recover and not paused and run["items"] and run["status"] == "running":
                server.client.post(path + "/pause").raise_for_status()
                server.client.post(path + "/resume").raise_for_status()
                paused = True
            time.sleep(0.15)
        elapsed = time.perf_counter() - begin
        assert run["status"] == "completed" and run["items"] == expected and paused == recover
        assert samples
        print(settings["mode"], recover, run["pages"], expected, round(elapsed, 3),
              round(expected * 60 / elapsed, 1), round(max(s["rss_bytes"] for s in samples) / 2**20, 1),
              max(s["cpu_seconds"] for s in samples), len(samples))
        return server.client.get(path + "/items").json()["rows"]
    finally:
        server.client.post(path + "/stop")
        server.client.delete(f"/api/scrapers/{scraper}")


def test_local_engines(server):
    shop = {"start_url": server.url + "/demo/shop", "mode": "http", "item_selector": "article.product-card",
            "max_pages": 3, "fields": [{"name": "title", "selector": "h3"},
                                        {"name": "price", "selector": "p.price"}], "delay": 0.1}
    api = {"start_url": server.url + "/demo/api/businesses-cursor", "mode": "api",
           "api_item_path": "results", "api_fields": [{"name": "name", "path": "name"}],
           "api_params": {"api_key": "demo-secret-key"}, "api_pagination": "cursor_path",
           "api_page_param": "cursor", "api_cursor_path": "next_cursor", "delay": 0.1}
    for _ in range(3):
        static = observe(server, shop, 18)
        browser = observe(server, dict(shop, mode="browser"), 18)
        assert [(r["title"], r["price"]) for r in static] == [(r["title"], r["price"]) for r in browser]
        observe(server, api, 8)
    recovered = observe(server, dict(shop, delay=2), 18, recover=True)
    assert [r["title"] for r in recovered] == [r["title"] for r in static]


def test_large_dataset():
    db.init()
    scraper = db.create_scraper({}, None)
    run = db.create_run(scraper, {}, "manual")
    assert db.mark_running(run)
    db.save_meter(run, {"bytes": 0})
    start = time.perf_counter()
    for page in range(100):
        batch = [{"name": f"record-{i:06}", "group": str(i % 10)}
                 for i in range(page * 1000, (page + 1) * 1000)]
        assert db.save_page(run, batch + batch[:100], page + 1, "synthetic")
    written = time.perf_counter()
    assert db.get_run(run)["items"] == 100000
    assert db.read_meter(run)["duplicates"] == 10000
    view = explorer.View(field="group", match="equals", value="3", sort="name", direction="desc")
    result = view.page(run, "", ["name", "group"], 5000, 50)
    filtered = time.perf_counter()
    assert result["total"] == 10000 and result["rows"][0]["name"] == "record-049993"
    with db.connect() as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    print("write and view seconds", round(written-start, 3), round(filtered-written, 3))
