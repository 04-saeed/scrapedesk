"""API keys through the running app: saved encrypted, shown only as a placeholder, usable by runs and tests,
and absent from every response, record, log and result."""

import json
import sqlite3
import time
import uuid

import pytest

from app import vault

KEY = "demo-secret-key"  # the practice API (/demo/api/...) only answers to this key
FIELDS = [{"name": "name", "path": "name"}, {"name": "city", "path": "city"}]
MARKER = vault.MARKER


def settings(server, path="/demo/api/businesses", **extra):
    return {"name": "secret test " + uuid.uuid4().hex[:6], "start_url": server.url + path, "mode": "api",
            "api_item_path": "results", "api_fields": FIELDS, "delay": 0.1, **extra}


def create(server, path="/demo/api/businesses", **extra):
    response = server.client.post("/api/scrapers", json=settings(server, path, **extra))
    assert response.status_code == 201, response.text
    return response.json()


def stored_bytes(server) -> bytes:
    """Everything in the database file and its log, as an attacker who copied them would see it."""
    return b"".join(path.read_bytes() for path in server.database.parent.glob("scrapedesk.db*"))


# ---------------------------------------------------------------- saving

def test_a_new_scraper_keeps_its_keys_encrypted_and_shows_only_a_placeholder(server):
    header, param = "hdr-" + uuid.uuid4().hex, "prm-" + uuid.uuid4().hex
    scraper = create(server, api_headers={"X-Demo-Key": header, "Accept": "application/json"}, api_params={"token": param})
    shown = [scraper["config"], server.client.get(f"/api/scrapers/{scraper['id']}").json()["config"],
             next(s["config"] for s in server.client.get("/api/scrapers").json() if s["id"] == scraper["id"])]
    for config in shown:
        assert config["api_headers"] == {"X-Demo-Key": MARKER, "Accept": MARKER}
        assert config["api_params"] == {"token": MARKER}
    everything = stored_bytes(server)
    assert header.encode() not in everything and param.encode() not in everything
    assert server.client.get("/api/meta").json()["secret_store"] == "file"  # tests never use the real credential store


def test_a_saved_key_survives_editing_and_a_typed_one_replaces_it(server):
    scraper = create(server, api_headers={"X-Demo-Key": KEY})
    assert server.run_to_end(scraper["id"])["items"] == 3  # the practice API only answers to the right key

    stored = server.client.get(f"/api/scrapers/{scraper['id']}").json()["config"]
    renamed = server.client.put(f"/api/scrapers/{scraper['id']}", json={**stored, "name": "renamed"})
    assert renamed.status_code == 200 and renamed.json()["config"]["api_headers"] == {"X-Demo-Key": MARKER}
    assert server.run_to_end(scraper["id"])["status"] == "completed"  # the placeholder kept the saved key

    server.client.put(f"/api/scrapers/{scraper['id']}", json={**stored, "api_headers": {"X-Demo-Key": "a-wrong-key-123"}})
    assert server.run_to_end(scraper["id"])["status"] == "blocked"  # the typed value replaced it

    server.client.put(f"/api/scrapers/{scraper['id']}", json={**stored, "api_headers": {"X-Demo-Key": KEY}})
    assert server.run_to_end(scraper["id"])["status"] == "completed"

    server.client.put(f"/api/scrapers/{scraper['id']}", json={**stored, "api_headers": {}})  # entry removed
    assert server.run_to_end(scraper["id"])["status"] == "blocked"


def test_a_placeholder_without_a_saved_key_is_refused_with_advice(server):
    scraper = create(server, api_headers={"X-Demo-Key": KEY})
    stored = server.client.get(f"/api/scrapers/{scraper['id']}").json()["config"]
    renamed = server.client.put(f"/api/scrapers/{scraper['id']}", json={**stored, "api_headers": {"X-Renamed": MARKER}})
    assert renamed.status_code == 422 and "Enter the value for 'X-Renamed' again" in renamed.json()["detail"]
    fresh = server.client.post("/api/scrapers", json=settings(server, api_headers={"X-Demo-Key": MARKER}))
    assert fresh.status_code == 422 and "Enter the value for 'X-Demo-Key' again" in fresh.json()["detail"]
    # a refused save changed nothing
    assert server.client.get(f"/api/scrapers/{scraper['id']}").json()["config"]["api_headers"] == {"X-Demo-Key": MARKER}
    assert server.run_to_end(scraper["id"])["status"] == "completed"


def test_deleting_a_scraper_removes_its_keys(server):
    import sqlite3

    scraper = create(server, api_headers={"X-Demo-Key": KEY})
    with sqlite3.connect(server.database) as database:
        assert database.execute("SELECT COUNT(*) FROM secrets WHERE scraper_id = ?", (scraper["id"],)).fetchone()[0] == 1
    assert server.client.delete(f"/api/scrapers/{scraper['id']}").status_code == 204
    with sqlite3.connect(server.database) as database:
        assert database.execute("SELECT COUNT(*) FROM secrets WHERE scraper_id = ?", (scraper["id"],)).fetchone()[0] == 0


# ---------------------------------------------------------------- Test, Auto-detect

def test_saved_key_cannot_be_retargeted_in_builder(server):
    scraper = create(server, api_headers={"X-Demo-Key": KEY})
    sid = scraper["id"]
    path = f"/api/scrapers/{sid}"
    original = server.client.get(path).json()["config"]
    changed = {**original, "start_url": "http://127.0.0.1:1/demo/api/products"}
    for reply in (server.client.post(f"/api/preview?scraper_id={sid}", json=changed),
                  server.client.post(f"/api/detect?scraper_id={sid}", json=changed),
                  server.client.put(path, json=changed)):
        assert reply.status_code == 422
        assert "different destination" in reply.text and KEY not in reply.text
    assert server.client.get(path).json()["config"] == original


def test_testing_a_saved_scraper_uses_its_saved_keys(server):
    scraper = create(server, api_headers={"X-Demo-Key": KEY})
    on_screen = server.client.get(f"/api/scrapers/{scraper['id']}").json()["config"]  # what the dashboard holds
    preview = server.client.post(f"/api/preview?scraper_id={scraper['id']}", json=on_screen)
    assert preview.status_code == 200 and preview.json()["count"] == 3, preview.text
    detect = server.client.post(f"/api/detect?scraper_id={scraper['id']}", json={
        "start_url": on_screen["start_url"], "mode": "api", "api_headers": on_screen["api_headers"]})
    assert detect.status_code == 200 and detect.json()["suggestions"][0]["item_path"] == "results", detect.text


def test_testing_with_a_placeholder_but_no_scraper_asks_for_the_value(server):
    on_screen = settings(server, api_headers={"X-Demo-Key": MARKER})
    for path in ("/api/preview", "/api/preview?scraper_id=999999"):
        answer = server.client.post(path, json=on_screen)
        assert answer.status_code == 422 and "Enter the value for 'X-Demo-Key' again" in answer.json()["detail"]
    detect = server.client.post("/api/detect", json={"start_url": on_screen["start_url"], "mode": "api",
                                                     "api_headers": {"X-Demo-Key": MARKER}})
    assert detect.status_code == 422


def test_a_key_typed_into_the_form_works_before_anything_is_saved(server):
    typed = server.client.post("/api/preview", json=settings(server, api_headers={"X-Demo-Key": KEY}))
    assert typed.status_code == 200 and typed.json()["count"] == 3
    unsaved = server.client.get("/api/scrapers").json()
    assert all(KEY not in json.dumps(scraper["config"]) for scraper in unsaved)


# ---------------------------------------------------------------- nothing leaks

def test_the_key_is_not_in_the_run_record_the_log_or_the_saved_rows(server):
    scraper = create(server, "/demo/api/businesses-cursor", api_params={"api_key": KEY}, api_pagination="cursor_path",
                     api_page_param="cursor", api_cursor_path="next_cursor", max_pages=5)
    run = server.run_to_end(scraper["id"])
    assert (run["status"], run["items"]) == ("completed", 8), run
    assert run["config"]["api_params"] == {"api_key": MARKER} and KEY not in json.dumps(run)
    assert KEY not in server.client.get(f"/api/runs/{run['id']}/log").json()["log"]
    log_file = server.database.parent / "logs" / f"run_{run['id']}.log"
    assert KEY.encode() not in log_file.read_bytes()  # the worker hid it before it was written
    rows = server.client.get(f"/api/runs/{run['id']}/items", params={"limit": 50}).json()["rows"]
    assert len(rows) == 8 and all(KEY not in row["source_url"] and "api_key" not in row["source_url"] for row in rows)
    assert all("cursor=" in row["source_url"] or "businesses-cursor" in row["source_url"] for row in rows)  # still says where it came from
    for fmt in ("csv", "json"):
        assert KEY.encode() not in server.client.get(f"/api/runs/{run['id']}/export", params={"format": fmt}).content
    assert KEY.encode() not in stored_bytes(server)


def test_error_responses_do_not_repeat_the_request(server):
    secret = "echo-me-not-" + uuid.uuid4().hex
    bad_address = {**settings(server, api_headers={"X-Demo-Key": secret}), "start_url": "not a web address"}
    for path in ("/api/scrapers", "/api/preview"):
        answer = server.client.post(path, json=bad_address)
        assert answer.status_code == 422 and secret not in answer.text
        assert all(set(problem) <= {"type", "loc", "msg"} for problem in answer.json()["detail"])  # no "input", no "ctx"
    blocked = server.client.post("/api/preview", json={**bad_address, "start_url": "http://169.254.169.254/latest"})
    assert blocked.status_code == 422 and secret not in blocked.text


def test_a_failing_test_does_not_put_the_key_in_the_error(server):
    secret = "err-key-" + uuid.uuid4().hex
    answer = server.client.post("/api/preview", json=settings(server, "/demo/api/does-not-exist",
                                                              api_headers={"Authorization": f"Bearer {secret}"}))
    assert answer.status_code == 422 and secret not in answer.text


def test_the_run_log_hides_keys_even_if_a_log_file_has_one(server):
    scraper = create(server, api_headers={"X-Demo-Key": KEY})
    run = server.run_to_end(scraper["id"])
    log_file = server.database.parent / "logs" / f"run_{run['id']}.log"
    log_file.write_text(f"old line\nX-Demo-Key: {KEY}\nGET https://x.test/?api_key=zzzz-leftover-9\nAuthorization: Bearer abcdefghijkl\n")
    shown = server.client.get(f"/api/runs/{run['id']}/log").json()["log"]
    assert "old line" in shown
    assert KEY not in shown and "zzzz-leftover-9" not in shown and "abcdefghijkl" not in shown


# ---------------------------------------------------------------- what may be typed in

@pytest.mark.parametrize(("headers", "message"), [
    ({"Host": "evil.example"}, "can't be set here"),
    ({"Content-Length": "5"}, "can't be set here"),
    ({"Transfer-Encoding": "chunked"}, "can't be set here"),
    ({"Bad Name": "x"}, "isn't a valid header name"),
    ({"X-One": "a\r\nX-Injected: yes"}, "line breaks"),
    ({"X-One": "a\x00b"}, "line breaks or control characters"),
])
def test_unsafe_headers_are_refused(server, headers, message):
    answer = server.client.post("/api/scrapers", json=settings(server, api_headers=headers))
    assert answer.status_code == 422 and message in json.dumps(answer.json())


def test_a_parameter_needs_a_name(server):
    answer = server.client.post("/api/scrapers", json=settings(server, api_params={" ": "x"}))
    assert answer.status_code == 422 and "needs a name" in json.dumps(answer.json())


def test_a_scheduled_run_gets_the_saved_key_too(server):
    scraper = create(server, api_headers={"X-Demo-Key": KEY}, schedule_minutes=60)
    with sqlite3.connect(server.database) as database:  # the schedule is due now
        database.execute("UPDATE scrapers SET next_run_at = '2000-01-01T00:00:00' WHERE id = ?", (scraper["id"],))
    run = None
    for _ in range(100):
        runs = server.client.get("/api/runs", params={"scraper_id": scraper["id"]}).json()
        if runs and runs[0]["status"] not in ("queued", "running"):
            run = runs[0]
            break
        time.sleep(0.3)
    assert run and run["source"] == "schedule", run
    assert (run["status"], run["items"]) == ("completed", 3), run  # the practice API only answers to the right key
    assert KEY not in server.client.get(f"/api/runs/{run['id']}/log").json()["log"]
    assert run["config"]["api_headers"] == {"X-Demo-Key": MARKER}  # the run's own copy of the settings holds no key
    assert KEY.encode() not in stored_bytes(server)
    assert len(server.client.get("/api/runs", params={"scraper_id": scraper["id"]}).json()) == 1  # and it ran once
