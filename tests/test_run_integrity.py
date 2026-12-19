"""Exercise dispatcher and worker interleavings on a temporary SQLite database."""

from concurrent.futures import ThreadPoolExecutor

from app import db, jobs


def queued():
    db.init()
    scraper = db.create_scraper({}, None)
    return scraper, db.create_run(scraper, {}, "manual")


def test_late_worker_cannot_change_finished_run_or_recreate_deleted_data():
    scraper, run = queued()
    assert db.mark_running(run)
    db.set_pages(run, 2)
    assert db.add_item(run, {"name": "A"})
    db.finish_run(run, "stopped")
    assert not db.add_item(run, {"name": "B"})
    db.set_pages(run, 3)
    assert db.get_run(run)["pages"] == 2
    assert db.get_run(run)["items"] == 1
    db.delete_scraper(scraper)
    assert not db.add_item(run, {"name": "C"})
    assert db.all_items(run) == []
    with db.connect() as conn:
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_concurrent_duplicates_count_once():
    _, run = queued()
    assert db.mark_running(run)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda i: db.add_item(run, {"name": i % 5, "scraped_at": i}), range(40)))
    assert sum(results) == len(db.all_items(run)) == db.get_run(run)["items"] == 5


def test_process_launch_failure_does_not_strand_running_job(monkeypatch):
    _, run = queued()

    def unavailable(*args, **kwargs):
        raise OSError("sensitive details")

    monkeypatch.setattr(jobs.processes, "start", unavailable)
    dispatcher = jobs.Dispatcher()
    dispatcher._start_queued()
    assert db.get_run(run)["status"] == "failed"
    assert "sensitive" not in db.get_run(run)["message"]
    assert not dispatcher.workers
