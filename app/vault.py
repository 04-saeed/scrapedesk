"""Encrypted storage for API keys and other secret values.

What is protected
-----------------
The values of a scraper's API headers and parameters (an API key, a bearer token ...) are the
only secrets a person types into ScrapeDesk. They are never kept in the scraper's settings:
the settings hold the marker ******** where the value belongs, and the real value is
encrypted and kept in the `secrets` table. The dashboard can show that a value is saved, but
it cannot read it back - to change it, type a new one.

How it is encrypted
-------------------
Fernet from the `cryptography` package: AES-128-CBC with an HMAC-SHA256, so a changed value is
detected instead of silently decrypting to garbage.

Where the key lives
-------------------
1. The operating system's credential store (Windows Credential Manager, macOS Keychain, the
   Linux Secret Service). The key is then not stored next to the database at all.
2. If there is none (for example a Linux machine without a keyring), a key file
   `data/.secret_key` that only your user account can read. This is WEAKER: anyone who can
   read your data folder can read the key and the database. SECRET_STORE=os in the .env file
   forbids this fallback; SECRET_STORE=file always uses the file.

A database copied to another computer (or another user account) cannot be unlocked there: the
key stays behind. That is intended - the keys must be entered again. If the key is lost, saving
new keys starts a fresh one; the old values were unrecoverable anyway and are discarded.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app import config, db, redact

log = logging.getLogger("scrapedesk")

MARKER = db.SECRET_MARKER  # ******** : what a saved secret looks like in settings and in the dashboard
SERVICE, ACCOUNT = "ScrapeDesk", "master-key"
KEY_FILE_NAME = ".secret_key"
KEY_CHECK = "key_check"  # in the database: a known text encrypted with the key, to recognise the right key
KEY_CHECK_TEXT = b"ScrapeDesk key check"
GROUPS = {"api_headers": "header", "api_params": "param"}  # settings field -> slot prefix

_lock = threading.RLock()
_cipher: Fernet | None = None
_where = ""  # "os" or "file"


class VaultError(Exception):
    """A problem with the secret store, worded for the person using the app."""


class MissingSecret(VaultError):
    def __init__(self, name: str):
        super().__init__(f"Enter the value for '{name}' again. ScrapeDesk keeps saved keys hidden, and it has "
                         "no usable saved value for this name.")
        self.name = name


# ---------------------------------------------------------------- where the key lives

def key_file():
    return config.DATA_DIR / KEY_FILE_NAME


def _os_read() -> tuple[str, str | None]:
    """('ok', key or None) when the credential store answered, ('unavailable', None) when this computer
    has none (or SECRET_STORE=file), ('error', message) when it exists but could not be read just now."""
    if config.SECRET_STORE == "file":
        return "unavailable", None
    try:
        import keyring
        from keyring.errors import InitError, NoKeyringError
    except ImportError:
        return "unavailable", None
    try:
        return "ok", keyring.get_password(SERVICE, ACCOUNT)
    except (NoKeyringError, InitError):
        return "unavailable", None
    except Exception as error:  # noqa: BLE001 - a locked or failing store; the caller decides what that means
        return "error", str(error) or error.__class__.__name__


def _os_write(key: str) -> bool:
    try:
        import keyring

        keyring.set_password(SERVICE, ACCOUNT, key)
        return keyring.get_password(SERVICE, ACCOUNT) == key
    except Exception:  # noqa: BLE001
        return False


def _file_read() -> str | None:
    try:
        return key_file().read_text(encoding="ascii").strip() or None
    except OSError:
        return None


def _file_write(key: str) -> None:
    path = key_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # readable by this user only
    with os.fdopen(descriptor, "w", encoding="ascii") as handle:
        handle.write(key)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass  # Windows: the permissions of the data folder apply


def _opens(key: str, token: str | bytes) -> bool:
    try:
        Fernet(key.encode()).decrypt(token if isinstance(token, bytes) else token.encode())
        return True
    except (InvalidToken, ValueError):
        return False


def _load(create: bool) -> tuple[Fernet, str] | None:
    """The key to use: the one that opens what is already saved, else (if `create`) a new one."""
    check = db.meta_get(KEY_CHECK)  # None until a key has been made for this database
    state, os_value = _os_read()
    os_key = os_value if state == "ok" else None
    if config.SECRET_STORE == "os" and state != "ok":
        raise VaultError("SECRET_STORE=os is set in the .env file, but the operating system's credential store "
                         "can't be used right now" + (f" ({os_value})." if state == "error" else
                                                     " (this computer has none). Remove the setting to use a key file."))
    file_key = None if config.SECRET_STORE == "os" else _file_read()

    for where, key in (("os", os_key), ("file", file_key)):
        if key and (check is None or _opens(key, check)):
            if where == "file" and state == "ok" and os_key is None and _os_write(key):  # a credential store is now available:
                key_file().unlink(missing_ok=True)                                      # move the key there
                where = "os"
            return Fernet(key.encode()), where

    if not create:
        return None
    if state == "error" and check is not None:  # the real key may be in the store: don't replace it with a new one
        raise VaultError(f"The operating system's credential store could not be read ({os_value}). Unlock it or "
                         "try again - saved API keys can't be used until then.")
    # No key opens what is saved (or nothing is saved yet): start a new one.
    key = Fernet.generate_key().decode()
    where = "file"
    if state == "ok" and os_key is None and _os_write(key):  # an empty, working store: use it (never overwrite another key)
        where = "os"
    else:
        _file_write(key)
    if check is not None:
        log.warning("The key for the saved API keys was not found; a new one was made and the old, unreadable "
                    "values were discarded.")
    db.reset_secrets(KEY_CHECK, Fernet(key.encode()).encrypt(KEY_CHECK_TEXT).decode())
    return Fernet(key.encode()), where


def _cipher_for(create: bool) -> Fernet:
    global _cipher, _where
    with _lock:
        if _cipher is None:
            loaded = _load(create)
            if loaded is None:
                raise VaultError("The saved API keys can't be unlocked on this computer: their encryption key is "
                                 "missing (it is kept in the operating system's credential store, or in "
                                 "data/.secret_key). Open the scraper and enter the key again.")
            _cipher, _where = loaded
        return _cipher


def reset() -> None:
    """Forget the key held in memory (it is read again when needed). Used by tests."""
    global _cipher, _where
    with _lock:
        _cipher, _where = None, ""


def store_name() -> str:
    """Where the key lives: 'os' (credential store), 'file', or 'none' (no key has been made yet)."""
    try:
        _cipher_for(create=False)
    except VaultError:
        return "none"
    return _where


def ready() -> str:
    """Make sure there is a key (making one if needed) and say where it lives. Raises VaultError."""
    _cipher_for(create=True)
    return _where


def encrypt(value: str) -> bytes:
    return _cipher_for(create=True).encrypt(value.encode("utf-8"))


def seal_private(value: str) -> str:
    """Never replace an inaccessible API key store for a profile or checkpoint."""
    with _lock:
        cipher = _cipher_for(create=db.meta_get(KEY_CHECK) is None)
        return cipher.encrypt(value.encode("utf-8")).decode("ascii")


def decrypt(token: bytes | str) -> str:
    try:
        return _cipher_for(create=False).decrypt(token if isinstance(token, bytes) else token.encode()).decode("utf-8")
    except InvalidToken:
        raise VaultError("A saved API key can't be unlocked: it was saved with a different key (another computer "
                         "or another ScrapeDesk folder). Open the scraper and enter it again.") from None


# ---------------------------------------------------------------- settings <-> secrets

def slot(group: str, name: str) -> str:
    """Where a header or parameter value is kept in the secrets table."""
    return f"{GROUPS[group]}:{name}"


def _saved_for(settings: dict, scraper_id: int | None) -> dict[str, bytes]:
    from app import netguard

    if not scraper_id:
        return {}
    original, saved = db.credential_snapshot(scraper_id)
    requested = settings.get("start_url")
    if not saved or original == requested:
        return saved
    if original and requested:
        try:
            if netguard.check_url(original).origin == netguard.check_url(requested).origin:
                return saved
        except netguard.BlockedDestination:
            pass
    raise VaultError("Saved API values belong to a different destination. Remove them or enter new values.")


def protect(settings: dict, scraper_id: int | None) -> tuple[dict, dict[str, bytes]]:
    """Split a scraper's settings into (settings without secrets, encrypted secrets by slot).

    A value that is the marker means "keep what is saved for this name": it must exist and must
    still unlock. Any other value is a new secret. Empty values are not secrets and stay as they are.
    """
    clean = dict(settings)
    encrypted: dict[str, bytes] = {}
    kept: list[tuple[str, str]] = []
    for group in GROUPS:
        clean[group] = {}
        for name, value in (settings.get(group) or {}).items():
            if value == "":
                clean[group][name] = ""
                continue
            place = slot(group, name)
            if value == MARKER:
                kept.append((place, name))
            else:
                encrypted[place] = encrypt(value)  # first, so a lost key is replaced before the saved values are checked
            clean[group][name] = MARKER
    saved = _saved_for(settings, scraper_id) if kept else {}
    for place, name in kept:
        try:
            if place not in saved:
                raise MissingSecret(name)
            decrypt(saved[place])
        except VaultError:
            raise MissingSecret(name) from None
        encrypted[place] = saved[place]
    return clean, encrypted


def reveal(settings: dict, scraper_id: int | None) -> dict[str, dict[str, str]]:
    """The real values of a scraper's headers and parameters, as {"api_headers": {...}, "api_params": {...}}.
    Markers are looked up and decrypted; anything else (a value just typed, not yet saved) is used as it is."""
    saved = None
    revealed: dict[str, dict[str, str]] = {}
    for group in GROUPS:
        revealed[group] = {}
        for name, value in (settings.get(group) or {}).items():
            if value == MARKER:
                if saved is None:
                    saved = _saved_for(settings, scraper_id)
                place = slot(group, name)
                if place not in saved:
                    raise MissingSecret(name)
                try:
                    value = decrypt(saved[place])
                except VaultError as problem:
                    raise VaultError(f"'{name}': {problem}") from None
            revealed[group][name] = value
    return revealed


def revealed_copy(model: Any, scraper_id: int | None):
    """A copy of a settings model with the real header and parameter values in it."""
    return model.model_copy(update=reveal(model.model_dump(include={*GROUPS, "start_url"}), scraper_id))


def worker_payload(settings: dict, scraper_id: int | None) -> dict:
    """What a scraping worker receives on its standard input (never written to disk)."""
    values = reveal(settings, scraper_id)
    return {"headers": values["api_headers"], "params": values["api_params"]}


def secret_values(revealed: dict[str, dict[str, str]]) -> list[str]:
    """Every header and parameter value in `reveal()`'s result, for hiding them in text."""
    return [part for group in revealed.values() for value in group.values() if value
            for part in redact.secret_parts(value)]


def values_for(scraper_id: int | None) -> list[str]:
    """Every saved secret of a scraper, decrypted - for hiding them in text. Never raises."""
    found = []
    for token in (db.secret_rows(scraper_id).values() if scraper_id else []):
        try:
            found.extend(redact.secret_parts(decrypt(token)))
        except VaultError:
            continue
    return found
