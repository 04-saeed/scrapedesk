"""Origin-bound, encrypted cookie profiles. Only metadata leaves this module's public views."""

import json
import re
import time
import uuid
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, model_validator

from app import db, netguard, redact, vault

PREFIX = "browser-profile:"
ID = r"^[0-9a-f]{32}$"


class ProfileError(Exception):
    pass


def origin(url):
    try:
        target = netguard.check_url(url)
    except netguard.BlockedDestination:
        raise ProfileError("Use a permitted public HTTPS address.") from None
    if target.scheme != "https":
        raise ProfileError("Browser sessions require HTTPS.")
    return f"https://{target.host_header}"


class Login(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    address: str = Field(max_length=2000)
    profile_id: str | None = Field(default=None, pattern=ID)
    authorized: bool = False

    @model_validator(mode="after")
    def verify(self):
        if not self.authorized or not self.name.strip():
            raise ValueError("Name the profile and confirm authorization.")
        try:
            origin(self.address)
        except ProfileError as error:
            raise ValueError(str(error)) from None
        if "?" in self.address or "#" in self.address:
            raise ValueError("Open a login page without URL tokens, query parameters or fragments.")
        return self


def seal(login, cookies):
    site = origin(login.address)
    host = urlsplit(site).hostname
    kept = []
    for cookie in cookies:
        if cookie["domain"].lower().lstrip(".") != host or not cookie.get("value"):
            continue
        if cookie.get("partitionKey") or cookie.get("expires", -1) != -1 and cookie["expires"] <= time.time():
            continue
        kept.append({**cookie, "domain": host, "secure": True})
    if not kept or len(kept) > 200:
        raise ProfileError("No usable first-party cookie session found, or too many cookies.")
    record = {"id": login.profile_id or uuid.uuid4().hex, "name": login.name.strip(), "origin": site,
              "updated": db.now(), "status": "active", "cookies": kept}
    return vault.seal_private(json.dumps(record))


def unpack(token):
    try:
        return json.loads(vault.decrypt(token))
    except (vault.VaultError, ValueError, UnicodeError):
        raise ProfileError("The profile cannot be unlocked. Restore the original key or sign in again.") from None


def public(record):
    result = {key: record[key] for key in ("id", "name", "origin", "updated", "status")}
    if result["status"] == "active" and not live_cookies(record):
        result["status"] = "expired"
    return result


def live_cookies(record):
    return [c for c in record["cookies"] if c.get("expires", -1) == -1 or c["expires"] > time.time()]


def profiles():
    with db.connect() as conn:
        rows = conn.execute("SELECT key, value FROM meta WHERE key GLOB ?", (PREFIX + "*",)).fetchall()
    result = []
    for row in rows:
        identity = row["key"][len(PREFIX):]
        try:
            record = unpack(row["value"])
            if record["id"] != identity:
                raise ProfileError("Profile mismatch")
            result.append(public(record))
        except ProfileError:
            result.append({"id": identity, "name": "Locked profile", "origin": "", "status": "locked"})
    return result


def read(identity, url):
    if not re.fullmatch(ID, identity):
        raise ProfileError("Invalid profile identifier.")
    token = db.meta_get(PREFIX + identity)
    if not token:
        raise ProfileError("Session missing. Choose a saved browser profile.")
    record = unpack(token)
    if record["id"] != identity or record["origin"] != origin(url):
        raise ProfileError("The browser profile belongs to another origin.")
    return token, record


def save(token, login):
    if isinstance(token, bytes):
        token = token.decode("ascii")
    record = unpack(token)
    if record["origin"] != origin(login.address) or not re.fullmatch(ID, record["id"]):
        raise ProfileError("Unexpected browser profile.")
    if login.profile_id:
        if record["id"] != login.profile_id:
            raise ProfileError("Unexpected browser profile.")
        previous, _ = read(login.profile_id, login.address)
        replace(record["id"], previous, token)
    else:
        db.meta_set(PREFIX + record["id"], token)
    return public(record)


def replace(identity, previous, token):
    with db.connect(secure=True) as conn:
        changed = conn.execute("UPDATE meta SET value = ? WHERE key = ? AND value = ?",
                               (token, PREFIX + identity, previous)).rowcount
    if not changed:
        raise ProfileError("This session was removed or changed during the operation.")


def delete(identity):
    if not re.fullmatch(ID, identity):
        raise ProfileError("Invalid profile identifier.")
    with db.connect(secure=True) as conn:
        conn.execute("DELETE FROM meta WHERE key = ?", (PREFIX + identity,))


def for_run(identity, url):
    token, record = read(identity, url)
    if public(record)["status"] != "active":
        raise ProfileError("The browser session requires attention. Sign in again or check access permissions.")
    return token, live_cookies(record)


def mark(token, status):
    record = unpack(token)
    record["status"] = status
    replace(record["id"], token, vault.seal_private(json.dumps(record)))


def scrub(data, values):
    """Strip known cookie values before returning a sample or persisting extracted fields."""
    clean = redact.hide_known(data, values)
    for key, value in clean.items():
        if isinstance(value, str):
            for secret in values:
                if secret and (len(secret) >= 4 or value == secret):
                    value = value.replace(secret, redact.HIDDEN)
            clean[key] = value
    return clean
