"""Saved API keys are encrypted, and the key that unlocks them is protected and never silently lost or replaced."""

import os
import sqlite3

import keyring
import keyring.backends.fail
import pytest
from keyring.backend import KeyringBackend

from app import config, db, vault

SECRET = "Sup3r-Secret-Value-4471"
SETTINGS = {"name": "api", "api_headers": {"X-Api-Key": SECRET, "Accept": ""}, "api_params": {"token": "second-value-9902"}}


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A private data folder, the key kept in a file (the credential store is not touched)."""
    data = tmp_path / "data"
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(config, "DB_PATH", data / "scrapedesk.db")
    monkeypatch.setattr(config, "LOG_DIR", data / "logs")
    monkeypatch.setattr(config, "SECRET_STORE", "file")
    vault.reset()
    db.init()
    yield data
    vault.reset()


class FakeStore(KeyringBackend):
    """An in-memory stand-in for Windows Credential Manager / macOS Keychain."""

    priority = 1

    def __init__(self):
        super().__init__()
        self.items: dict = {}
        self.error: Exception | None = None

    def get_password(self, service, username):
        if self.error:
            raise self.error
        return self.items.get((service, username))

    def set_password(self, service, username, password):
        if self.error:
            raise self.error
        self.items[(service, username)] = password

    def delete_password(self, service, username):
        self.items.pop((service, username), None)


@pytest.fixture
def os_store(world, monkeypatch):
    store = FakeStore()
    previous = keyring.get_keyring()
    keyring.set_keyring(store)
    monkeypatch.setattr(config, "SECRET_STORE", "auto")
    yield store
    keyring.set_keyring(previous)


@pytest.fixture
def no_os_store(world, monkeypatch):
    previous = keyring.get_keyring()
    keyring.set_keyring(keyring.backends.fail.Keyring())  # what a computer without a credential store looks like
    monkeypatch.setattr(config, "SECRET_STORE", "auto")
    yield
    keyring.set_keyring(previous)


def save(settings=None, scraper_id=None):
    """Save settings the way the API does; returns the scraper id."""
    clean, encrypted = vault.protect(dict(settings or SETTINGS), scraper_id)
    if scraper_id:
        db.update_scraper(scraper_id, clean, None, encrypted)
        return scraper_id
    return db.create_scraper(clean, None, encrypted)


def database_bytes(data) -> bytes:
    return b"".join(path.read_bytes() for path in data.glob("scrapedesk.db*"))


# ---------------------------------------------------------------- what is stored

def test_a_saved_value_is_encrypted_and_comes_back(world):
    clean, encrypted = vault.protect(SETTINGS, None)
    assert clean["api_headers"] == {"X-Api-Key": vault.MARKER, "Accept": ""}
    assert clean["api_params"] == {"token": vault.MARKER}
    assert all(SECRET.encode() not in token for token in encrypted.values())
    scraper_id = db.create_scraper(clean, None, encrypted)
    assert SECRET.encode() not in database_bytes(world)
    revealed = vault.reveal(db.get_scraper(scraper_id)["config"], scraper_id)
    assert revealed["api_headers"] == {"X-Api-Key": SECRET, "Accept": ""}
    assert revealed["api_params"] == {"token": "second-value-9902"}
    assert vault.worker_payload(clean, scraper_id) == {"headers": revealed["api_headers"], "params": revealed["api_params"]}


@pytest.mark.parametrize("url", ["https://other.example.org/items", "http://shop.example.org/items",
                                 "https://shop.example.org:8443/items"])
def test_saved_slots_cannot_follow_a_destination_change(world, url):
    scraper = save({**SETTINGS, "start_url": "https://shop.example.org/items"})
    snapshot = db.get_scraper(scraper)["config"]
    changed = {**snapshot, "start_url": url}
    for action in (vault.protect, vault.reveal, vault.worker_payload):
        with pytest.raises(vault.VaultError, match="different destination"):
            action(changed, scraper)
    # Replacing all values is permitted. A paused job must not receive those replacements.
    save({"start_url": url, "api_headers": {"X-Api-Key": "replacement"}}, scraper)
    with pytest.raises(vault.VaultError, match="different destination"):
        vault.worker_payload(snapshot, scraper)


def test_saved_slots_allow_same_origin_path_changes(world):
    scraper = save({**SETTINGS, "start_url": "https://shop.example.org/items"})
    changed = {**db.get_scraper(scraper)["config"], "start_url": "https://SHOP.example.org:443/list"}
    assert vault.worker_payload(changed, scraper)["headers"]["X-Api-Key"] == SECRET


def test_two_encryptions_of_the_same_value_differ(world):
    assert vault.encrypt(SECRET) != vault.encrypt(SECRET)


def test_settings_with_a_readable_key_cannot_be_saved_at_all(world):
    with pytest.raises(db.PlaintextSecret):
        db.create_scraper(SETTINGS, None)
    scraper_id = save()
    with pytest.raises(db.PlaintextSecret):
        db.update_scraper(scraper_id, SETTINGS, None)
    with pytest.raises(db.PlaintextSecret):
        db.create_run(scraper_id, SETTINGS, "manual")
    assert SECRET.encode() not in database_bytes(world)


def test_a_placeholder_keeps_what_is_saved(world):
    scraper_id = save()
    stored = db.get_scraper(scraper_id)["config"]
    again = save({**stored, "name": "renamed"}, scraper_id)
    assert vault.reveal(db.get_scraper(again)["config"], again)["api_headers"]["X-Api-Key"] == SECRET


def test_a_placeholder_needs_a_saved_value_under_the_same_name(world):
    scraper_id = save()
    stored = db.get_scraper(scraper_id)["config"]
    renamed = {**stored, "api_headers": {"X-Other": vault.MARKER}}
    with pytest.raises(vault.MissingSecret) as problem:
        vault.protect(renamed, scraper_id)
    assert "X-Other" in str(problem.value)
    with pytest.raises(vault.MissingSecret):
        vault.protect(stored, None)  # a new scraper has nothing saved yet


def test_a_new_value_replaces_the_old_one_and_removed_entries_are_forgotten(world):
    scraper_id = save()
    stored = db.get_scraper(scraper_id)["config"]
    save({**stored, "api_headers": {"X-Api-Key": "replacement-value-1"}, "api_params": {}}, scraper_id)
    assert vault.reveal(db.get_scraper(scraper_id)["config"], scraper_id)["api_headers"] == {"X-Api-Key": "replacement-value-1"}
    assert set(db.secret_rows(scraper_id)) == {"header:X-Api-Key"}


def test_deleting_a_scraper_deletes_its_keys(world):
    scraper_id = save()
    other = save({"name": "other", "api_headers": {"X": "another-secret-1"}})
    assert db.secret_rows(scraper_id)
    db.delete_scraper(scraper_id)
    assert db.secret_rows(scraper_id) == {} and db.secret_rows(other)
    with sqlite3.connect(config.DB_PATH) as connection:
        assert connection.execute("SELECT COUNT(*) FROM secrets WHERE scraper_id = ?", (scraper_id,)).fetchone()[0] == 0


def test_saved_values_for_hiding_them_never_raise(world):
    scraper_id = save()
    assert SECRET in vault.values_for(scraper_id)
    config.DATA_DIR.joinpath(".secret_key").unlink()
    vault.reset()
    assert vault.values_for(scraper_id) == []


# ---------------------------------------------------------------- where the key lives

@pytest.mark.skipif(os.name == "nt", reason="Windows uses the permissions of the data folder instead")
def test_the_key_file_is_readable_by_this_user_only(world):
    save()
    assert oct((world / ".secret_key").stat().st_mode & 0o777) == "0o600"


def test_the_key_goes_into_the_credential_store_when_there_is_one(os_store, world):
    scraper_id = save()
    assert ("ScrapeDesk", "master-key") in os_store.items
    assert not (world / ".secret_key").exists()
    assert vault.store_name() == "os"
    vault.reset()  # a new process: the key is read from the store again
    assert vault.reveal(db.get_scraper(scraper_id)["config"], scraper_id)["api_headers"]["X-Api-Key"] == SECRET
    assert os_store.items[("ScrapeDesk", "master-key")].encode() not in database_bytes(world)


def test_without_a_credential_store_a_key_file_is_used(no_os_store, world):
    save()
    assert (world / ".secret_key").exists() and vault.store_name() == "file"


def test_the_os_only_setting_refuses_the_file(no_os_store, world, monkeypatch):
    monkeypatch.setattr(config, "SECRET_STORE", "os")
    with pytest.raises(vault.VaultError, match="SECRET_STORE=os"):
        vault.encrypt(SECRET)
    assert not (world / ".secret_key").exists()


def test_a_key_file_moves_into_a_credential_store_that_appears_later(os_store, world, monkeypatch):
    monkeypatch.setattr(config, "SECRET_STORE", "file")
    scraper_id = save()
    assert (world / ".secret_key").exists() and not os_store.items
    monkeypatch.setattr(config, "SECRET_STORE", "auto")
    vault.reset()
    assert vault.reveal(db.get_scraper(scraper_id)["config"], scraper_id)["api_headers"]["X-Api-Key"] == SECRET
    assert ("ScrapeDesk", "master-key") in os_store.items and not (world / ".secret_key").exists()
    assert vault.store_name() == "os"


# ---------------------------------------------------------------- a key that does not fit, is lost, or can't be read

def test_values_saved_with_another_key_cannot_be_read(world):
    scraper_id = save()
    from cryptography.fernet import Fernet

    (world / ".secret_key").write_text(Fernet.generate_key().decode(), encoding="ascii")
    vault.reset()
    with pytest.raises(vault.VaultError):
        vault.reveal(db.get_scraper(scraper_id)["config"], scraper_id)


def test_a_lost_key_is_replaced_when_the_values_are_entered_again(world):
    first = save()
    second = save({"name": "second", "api_headers": {"X": "second-secret-77"}})
    (world / ".secret_key").unlink()
    vault.reset()
    stored = db.get_scraper(first)["config"]
    with pytest.raises(vault.MissingSecret):  # keeping the hidden values is no longer possible
        vault.protect(stored, first)
    with pytest.raises(vault.VaultError):
        vault.reveal(stored, first)
    # entering them again starts a fresh key; what could never be opened again is dropped
    save({**stored, "api_headers": {"X-Api-Key": "typed-again-123"}, "api_params": {}}, first)
    assert vault.reveal(db.get_scraper(first)["config"], first)["api_headers"] == {"X-Api-Key": "typed-again-123"}
    assert db.secret_rows(second) == {}
    with pytest.raises(vault.MissingSecret):
        vault.reveal(db.get_scraper(second)["config"], second)


def test_an_unreadable_credential_store_never_causes_a_new_key(os_store, world):
    scraper_id = save()
    original = os_store.items[("ScrapeDesk", "master-key")]
    os_store.error = RuntimeError("the keychain is locked")
    vault.reset()
    with pytest.raises(vault.VaultError, match="locked"):
        vault.encrypt("a new value")
    assert not (world / ".secret_key").exists()
    os_store.error = None
    vault.reset()
    assert os_store.items[("ScrapeDesk", "master-key")] == original
    assert vault.reveal(db.get_scraper(scraper_id)["config"], scraper_id)["api_headers"]["X-Api-Key"] == SECRET


def test_another_programs_key_in_the_store_is_never_overwritten(os_store, world, monkeypatch):
    from cryptography.fernet import Fernet

    monkeypatch.setattr(config, "SECRET_STORE", "file")
    scraper_id = save()  # this folder's key is in its key file
    stranger = Fernet.generate_key().decode()
    os_store.items[("ScrapeDesk", "master-key")] = stranger  # another ScrapeDesk folder's key
    monkeypatch.setattr(config, "SECRET_STORE", "auto")
    vault.reset()
    assert vault.reveal(db.get_scraper(scraper_id)["config"], scraper_id)["api_headers"]["X-Api-Key"] == SECRET
    (world / ".secret_key").unlink()  # now this folder loses its key: the new one must not replace the stranger's
    vault.reset()
    vault.encrypt("fresh value")
    assert os_store.items[("ScrapeDesk", "master-key")] == stranger
    assert (world / ".secret_key").exists()
