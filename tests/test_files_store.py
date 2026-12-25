"""Where uploaded files and short-lived downloads live (app/files/store.py)."""

import hashlib
import json
import time

import pytest

from app import config, db
from app.files import store
from app.files.errors import FileProblem
from app.files.limits import MEGABYTE


@pytest.fixture
def database():
    db.init()


def upload(name="permits.csv", content=b"id,city\n1,Amman\n", limit=MEGABYTE, pieces=1):
    sender = store.Upload(name, limit)
    size = max(1, len(content) // pieces)
    for start in range(0, len(content), size):
        sender.write(content[start:start + size])
    return sender.finish()


# ---------------------------------------------------------------- the name a person sees

@pytest.mark.parametrize("raw, expected", [
    ("permits.csv", "permits.csv"),
    ("../../etc/passwd", "passwd"),
    ("..\\..\\Windows\\win.ini", "win.ini"),
    ("C:\\Users\\dvd\\Desktop\\report.xlsx", "report.xlsx"),
    ("/var/data/report.json", "report.json"),
    ("a/b/c/", "file"),  # nothing after the last slash: the default name
    ("report\x00.csv", "report.csv"),
    ("re\x07port\r\n.csv", "report.csv"),
    ("evil\u202egnp.csv", "evilgnp.csv"),  # the right-to-left override that makes "csv.png" read like "png.csv"
    ('a<b>c:d"e|f?g*.csv', "abcdefg.csv"),
    ("  spaced   out  .csv ", "spaced out .csv"),
    ("...", "file"),
    ("", "file"),
    ("ملف المشاريع.csv", "ملف المشاريع.csv"),  # non-Latin names are kept
])
def test_a_file_name_is_cleaned_for_showing_and_for_headers(raw, expected):
    assert store.display_name(raw) == expected


def test_a_very_long_name_is_cut_but_keeps_its_ending():
    name = store.display_name("x" * 500 + ".xlsx")
    assert len(name) <= store.MAX_NAME and name.endswith(".xlsx")
    assert len(store.display_name("y" * 500)) == store.MAX_NAME


def test_names_are_normalised_so_the_same_name_looks_the_same():
    assert store.display_name("cafe\u0301.csv") == store.display_name("caf\u00e9.csv")


# ---------------------------------------------------------------- the name on disk

@pytest.mark.parametrize("bad", ["", "../x", "..", "a" * 31, "a" * 33, "A" * 32, "g" * 32, "0123456789abcdef0123456789abcde/",
                                 "0123456789abcdef0123456789abcdef.csv", "../0123456789abcdef0123456789abcdef", None])
def test_only_ids_made_by_scrapedesk_name_a_file_on_disk(bad):
    assert not store.valid_id(bad)
    with pytest.raises(FileProblem) as caught:
        store.path_for(bad)
    assert caught.value.code == "missing"


def test_a_good_id_names_a_file_inside_the_upload_folder():
    file_id = "0123456789abcdef0123456789abcdef"
    assert store.valid_id(file_id)
    assert store.path_for(file_id) == config.UPLOAD_DIR / file_id


def test_locating_a_file_needs_the_record_and_the_file(database):
    record = upload()
    path, found = store.locate(record["id"])
    assert path.is_file() and found["name"] == "permits.csv"
    path.unlink()
    with pytest.raises(FileProblem) as caught:
        store.locate(record["id"])
    assert "missing from the data folder" in caught.value.message
    with pytest.raises(FileProblem):
        store.locate("0123456789abcdef0123456789abcdef")  # a valid id nobody uploaded
    with pytest.raises(FileProblem):
        store.locate("../../etc/passwd")


# ---------------------------------------------------------------- uploading

def test_an_upload_becomes_a_stored_file_and_a_record(database):
    content = (b"id,city\n" + b"1,Amman\n" * 5000)
    record = upload("My Permits.csv", content, pieces=7)
    assert record["name"] == "My Permits.csv" and record["size"] == len(content)
    assert record["sha256"] == hashlib.sha256(content).hexdigest()
    assert store.path_for(record["id"]).read_bytes() == content
    assert not list(config.UPLOAD_DIR.glob("*.part")), "the part file must be gone"
    assert store.valid_id(record["id"])


def test_the_stored_name_never_comes_from_the_person(database):
    record = upload("../../../outside.csv")
    assert record["name"] == "outside.csv"
    assert [entry.name for entry in config.UPLOAD_DIR.iterdir()] == [record["id"]]
    assert not (config.UPLOAD_DIR.parent.parent / "outside.csv").exists()


def test_two_uploads_of_the_same_file_are_two_files(database):
    first, second = upload(), upload()
    assert first["id"] != second["id"] and len(db.list_files()) == 2


def test_an_upload_over_the_limit_is_refused_and_nothing_is_kept(database):
    sender = store.Upload("big.csv", 1000)
    sender.write(b"x" * 600)
    with pytest.raises(FileProblem) as caught:
        sender.write(b"x" * 600)
    assert caught.value.code == "too_large" and "MAX_UPLOAD_MB" in caught.value.message
    sender.abort()  # the caller aborts too, as the API does: that must be harmless
    assert list(config.UPLOAD_DIR.iterdir()) == [] and db.list_files() == []


def test_an_upload_of_exactly_the_limit_is_accepted(database):
    record = upload("exact.csv", b"x" * 1000, limit=1000)
    assert record["size"] == 1000


def test_an_empty_upload_is_refused_and_leaves_nothing(database):
    sender = store.Upload("empty.csv", 1000)
    with pytest.raises(FileProblem) as caught:
        sender.finish()
    assert "empty" in caught.value.message and caught.value.code == "missing"
    assert list(config.UPLOAD_DIR.iterdir()) == [] and db.list_files() == []


def test_an_upload_that_is_given_up_leaves_nothing(database):
    sender = store.Upload("half.csv", 1000)
    sender.write(b"abc")
    assert list(config.UPLOAD_DIR.glob("*.part"))
    sender.abort()
    assert list(config.UPLOAD_DIR.iterdir()) == [] and db.list_files() == []


def test_if_the_record_cannot_be_saved_the_file_is_not_kept(database, monkeypatch):
    def broken(*args):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(db, "add_file", broken)
    sender = store.Upload("x.csv", 1000)
    sender.write(b"abc")
    with pytest.raises(RuntimeError):
        sender.finish()
    assert list(config.UPLOAD_DIR.iterdir()) == []


# ---------------------------------------------------------------- deleting and listing

def scraper_using(file_id, name="Permits"):
    return db.create_scraper({"name": name, "mode": "file", "file_id": file_id}, None)


def test_a_file_is_deleted_only_when_asked_and_not_in_use(database):
    keep, drop = upload("keep.csv"), upload("drop.csv")
    store.delete(drop["id"])
    assert not store.path_for(drop["id"]).exists() and db.get_file(drop["id"]) is None
    assert store.path_for(keep["id"]).is_file() and db.get_file(keep["id"])


def test_a_file_a_scraper_reads_cannot_be_deleted(database):
    record = upload()
    scraper_using(record["id"], "Open permits")
    with pytest.raises(store.InUse) as caught:
        store.delete(record["id"])
    assert "Open permits" in str(caught.value) and caught.value.scrapers[0]["name"] == "Open permits"
    assert store.path_for(record["id"]).is_file() and db.get_file(record["id"])


def test_deleting_an_unknown_or_malformed_id_is_refused_and_touches_nothing(database):
    record = upload()
    for bad in ("../" + record["id"], "0123456789abcdef0123456789abcdef", ""):
        with pytest.raises(FileProblem):
            store.delete(bad)
    assert store.path_for(record["id"]).is_file()


def test_the_listing_says_what_uses_each_file_and_whether_it_is_still_there(database):
    first, second = upload("a.csv"), upload("b.csv")
    scraper_using(first["id"], "Uses A")
    store.path_for(second["id"]).unlink()
    listed = {entry["name"]: entry for entry in store.listing()}
    assert [s["name"] for s in listed["a.csv"]["used_by"]] == ["Uses A"] and listed["a.csv"]["present"] is True
    assert listed["b.csv"]["used_by"] == [] and listed["b.csv"]["present"] is False


# ---------------------------------------------------------------- what an unfinished app leaves behind

def test_unfinished_parts_are_removed_at_start_but_real_uploads_are_not(database):
    record = upload()
    (config.UPLOAD_DIR / ("a" * 32 + ".part")).write_bytes(b"half")
    assert store.leftovers() == ["a" * 32 + ".part"]
    assert [entry.name for entry in config.UPLOAD_DIR.iterdir()] == [record["id"]]
    assert store.leftovers() == []


def test_the_work_space_is_emptied_and_each_import_gets_its_own_folder():
    first, second = store.work_folder("run1"), store.work_folder("run1")
    assert first != second and first.parent == config.TEMP_DIR
    (first / "inner").mkdir()
    (first / "inner" / "x.bin").write_bytes(b"x")
    (config.TEMP_DIR / "loose.part").write_bytes(b"y")
    store.clean_temp()
    assert list(config.TEMP_DIR.iterdir()) == []
    store.clean_temp()  # nothing to do: still fine
    config.TEMP_DIR.rmdir()
    store.clean_temp()  # no folder at all: still fine


# ---------------------------------------------------------------- downloads kept for a preview

TOKEN = "0123456789abcdef0123456789abcdef"


def kept(token=TOKEN, content=b"a,b\n1,2\n", name="x.csv"):
    config.TEMP_DIR.mkdir(parents=True, exist_ok=True)
    source = config.TEMP_DIR / f"download-{token[:6]}.bin"
    source.write_bytes(content)
    return store.cache_put(token, source, {"name": name, "content_type": "text/csv", "url": "https://x.test/a.csv"}), source


def test_a_kept_download_can_be_found_again_and_the_original_is_moved():
    path, source = kept()
    assert not source.exists() and path.read_bytes() == b"a,b\n1,2\n"
    found, info = store.cache_get(TOKEN)
    assert found == path and info["name"] == "x.csv" and info["content_type"] == "text/csv"
    assert store.cache_get("f" * 32) is None


def test_a_kept_download_expires_after_an_hour():
    kept()
    meta = config.CACHE_DIR / TOKEN / "meta.json"
    info = json.loads(meta.read_text())
    info["created"] = time.time() - store.CACHE_SECONDS - 5
    meta.write_text(json.dumps(info))
    assert store.cache_get(TOKEN) is None
    assert not (config.CACHE_DIR / TOKEN).exists(), "an expired download is removed, not just ignored"


def test_only_the_newest_few_downloads_are_kept():
    tokens = [f"{n:032x}" for n in range(1, 6)]
    for number, token in enumerate(tokens):
        kept(token)
        meta = config.CACHE_DIR / token / "meta.json"
        info = json.loads(meta.read_text())
        info["created"] = time.time() - (10 - number)  # later tokens are newer
        meta.write_text(json.dumps(info))
    store.prune_cache()
    remaining = sorted(entry.name for entry in config.CACHE_DIR.iterdir())
    assert remaining == tokens[-store.CACHE_ENTRIES:]


def test_a_broken_cache_entry_does_not_stop_pruning():
    kept()
    (config.CACHE_DIR / TOKEN / "meta.json").write_text("{not json")
    (config.CACHE_DIR / "stray-file.txt").write_text("hi")
    store.prune_cache()
    assert store.cache_get(TOKEN) is None


@pytest.mark.parametrize("bad", ["", "../x", "..", "x" * 32, "0123456789ABCDEF0123456789abcdef", "a" * 31])
def test_a_cache_name_that_scrapedesk_did_not_make_is_refused(bad):
    with pytest.raises(FileProblem):
        store.cache_get(bad)
    with pytest.raises(FileProblem):
        store.cache_put(bad, config.TEMP_DIR / "none", {})


def test_clearing_the_cache_removes_every_download():
    kept(TOKEN)
    kept("f" * 32)
    (config.CACHE_DIR / "stray.txt").write_text("x")
    store.clear_cache()
    assert list(config.CACHE_DIR.iterdir()) == []
    config.CACHE_DIR.rmdir()
    store.clear_cache()  # no folder: still fine


def test_putting_a_download_in_the_cache_again_replaces_the_old_one():
    kept(content=b"old")
    kept(content=b"new")
    assert store.cache_get(TOKEN)[0].read_bytes() == b"new"


def test_the_files_on_disk_never_escape_the_data_folder(database):
    """Whatever name a person gives, everything ScrapeDesk writes for an upload is inside data/uploads."""
    hostile = ["../../../../tmp/x.csv", "/etc/cron.d/job", "..\\..\\x", "con.csv", "a\x00b", "\u202etxt.csv"]
    for name in hostile:
        upload(name)
    stored = list(config.UPLOAD_DIR.iterdir())
    assert len(stored) == len(hostile)
    for entry in stored:
        assert entry.resolve().parent == config.UPLOAD_DIR.resolve()
        assert store.valid_id(entry.name)
    outside = [entry for entry in config.DATA_DIR.rglob("*")
               if config.UPLOAD_DIR not in entry.parents and entry != config.UPLOAD_DIR and entry.is_file()]
    assert not [entry.name for entry in outside if entry.suffix in (".csv", ".part") or entry.name in ("job", "x")]
