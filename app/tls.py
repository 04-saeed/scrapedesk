"""Which certificate authorities ScrapeDesk trusts when it checks a website's HTTPS certificate.

Fast mode (Scrapy) used to load HTTPS pages without checking the certificate. It now checks it every
time, and there is no switch that turns the check off - not per scraper, not in .env.

What is trusted:

* The list of public certificate authorities that ships with the `certifi` package (the same list
  Mozilla's Firefox uses). It is the same on Windows, macOS and Linux, so a site that loads on one
  loads on the others. (OpenSSL, which Python's HTTPS code is built on, has no certificate list of
  its own on Windows, so "use the system's list" would trust nothing there.)
* Optionally, extra authorities the computer's owner adds in `.env`:
    CA_BUNDLE=path\\to\\file.pem          certificates to trust in addition (for example the one your
                                           university or company uses to inspect HTTPS traffic)
    TRUST_SYSTEM_CERTIFICATES=1            also trust what the operating system trusts (on Windows,
                                           the "Trusted Root Certification Authorities" store)
  This only ADDS trust the owner chose. It never accepts a certificate that does not verify.

Chromium (Browser mode) has always checked certificates with the operating system's own list, so
a site that needs the owner's extra authority in Fast mode already works there.
"""

from __future__ import annotations

import hashlib
import logging
import os
import ssl
import sys
from pathlib import Path

import certifi
from cryptography import x509
from cryptography.hazmat.primitives import serialization

from app import config

log = logging.getLogger(__name__)

PEM_BEGIN = "-----BEGIN CERTIFICATE-----"


def read_certificates(path: Path) -> tuple[list[bytes], str]:
    """The certificates in a PEM file as DER bytes, and a problem description ("" if none).
    Anything that does not parse as a certificate makes the whole file unusable: trusting half
    of a file the owner meant to be read whole would be a surprise."""
    try:
        raw = path.read_bytes()
    except OSError as problem:
        return [], f"{path} could not be read ({problem.strerror or problem})."
    if len(raw) > 5 * 1024 * 1024:
        return [], f"{path} is larger than 5 MB, which is not a certificate list."
    try:
        found = x509.load_pem_x509_certificates(raw)
    except ValueError:
        found = []
    if not found:
        return [], f"{path} does not contain a PEM certificate (it should contain lines starting with {PEM_BEGIN})."
    return [cert.public_bytes(serialization.Encoding.DER) for cert in found], ""


def system_certificates() -> list[bytes]:
    """Certificates the operating system trusts for web servers, as DER bytes."""
    found: list[bytes] = []
    if sys.platform == "win32":
        for store in ("ROOT", "CA"):
            try:
                entries = ssl.enum_certificates(store)  # type: ignore[attr-defined]
            except (OSError, AttributeError):
                continue
            for der, encoding, trust in entries:
                # the same rule Python's own ssl module applies when it loads the Windows store
                if encoding == "x509_asn" and (trust is True or ssl.Purpose.SERVER_AUTH.oid in trust):
                    found.append(bytes(der))
        return found
    context = ssl.create_default_context()
    context.load_default_certs()
    return [bytes(der) for der in context.get_ca_certs(binary_form=True)]


def _pem(der: bytes) -> str:
    return ssl.DER_cert_to_PEM_cert(der)


def _public_list() -> str:
    return Path(certifi.where()).read_text(encoding="ascii")


def problems() -> list[str]:
    """Settings the owner made that cannot be used. Shown at start-up; the unusable setting is ignored,
    which can only make the check stricter."""
    found = []
    if config.CA_BUNDLE:
        _, problem = read_certificates(Path(config.CA_BUNDLE))
        if problem:
            found.append(f"CA_BUNDLE is ignored: {problem}")
    return found


def build_bundle() -> tuple[str, dict]:
    """The text of the certificate list to use, and a summary of where its parts came from."""
    parts = [_public_list()]
    summary = {"public": True, "extra_file": 0, "system": 0}
    if config.CA_BUNDLE:
        extra, problem = read_certificates(Path(config.CA_BUNDLE))
        if problem:
            log.warning("CA_BUNDLE is ignored: %s", problem)
        else:
            parts.extend(_pem(der) for der in extra)
            summary["extra_file"] = len(extra)
    if config.TRUST_SYSTEM_CERTIFICATES:
        system = system_certificates()
        parts.extend(_pem(der) for der in system)
        summary["system"] = len(system)
    return "\n".join(part.strip() + "\n" for part in parts), summary


def trust_folder() -> Path:
    return config.DATA_DIR / "tls"


def bundle_file() -> str:
    """Path of the certificate list to use. With nothing added it is certifi's own file; with extras,
    a combined file in the data folder (rewritten only when its content changes)."""
    if not config.CA_BUNDLE and not config.TRUST_SYSTEM_CERTIFICATES:
        return certifi.where()
    text, _ = build_bundle()
    folder = trust_folder()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "ca-bundle.pem"
    content = text.encode("ascii")
    digest = hashlib.sha256(content).hexdigest()
    try:
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == digest:
            return str(target)
    except OSError:
        pass
    temporary = folder / f"ca-bundle.{os.getpid()}.tmp"
    temporary.write_bytes(content)  # hash and write identical bytes on Windows
    os.replace(temporary, target)
    return str(target)


def apply_to_environment() -> str:
    """Point OpenSSL (and so Twisted, which Scrapy uses) at exactly the list above.

    OpenSSL looks for trusted certificates in a file and in a folder, and both can come from environment
    variables. Setting both makes the trusted list exactly what is described at the top of this file,
    whatever else happens to be installed or configured on the computer. Called once, by the worker
    process, before any connection is made.
    """
    path = bundle_file()
    empty = trust_folder() / "no-certificates"
    empty.mkdir(parents=True, exist_ok=True)
    os.environ["SSL_CERT_FILE"] = path
    os.environ["SSL_CERT_DIR"] = str(empty)
    return path


# ---------------------------------------------------------------- explaining a failed check

EXTRA_TRUST_HELP = (
    "If you are on a company or university network that inspects HTTPS traffic, ask your IT department for its "
    "certificate file and set CA_BUNDLE in the .env file to its path (or set TRUST_SYSTEM_CERTIFICATES=1 on Windows). "
    "ScrapeDesk will not read pages whose certificate it cannot verify, and there is no setting to skip the check."
)

# What the two engines say when the check fails. Fast mode: Twisted / OpenSSL, which reports only
# "certificate verify failed" (it does not say whether the certificate was self-signed, expired or from an
# unknown authority). Browser mode: Chromium, which names the exact reason.
_REASONS = [
    # (words found in the error text, what to tell the person)
    (("ERR_CERT_DATE_INVALID",),
     "The website's security certificate has expired (or is not valid yet). The site's owner has to renew it; "
     "ScrapeDesk will not read a page whose certificate is not valid."),
    (("DNSMismatch", "IPAddressMismatch", "hostname mismatch", "ERR_CERT_COMMON_NAME_INVALID", "VerificationError"),
     "The website's security certificate was issued for a different website name than the address you entered. "
     "Check the address for a typo, or contact the site's owner."),
    (("ERR_CERT_AUTHORITY_INVALID",),
     "The website's security certificate is not trusted: it is self-signed, or was issued by an authority "
     "ScrapeDesk does not know. " + EXTRA_TRUST_HELP),
    (("ERR_CERT_REVOKED",), "The website's security certificate has been revoked by the authority that issued it."),
    (("ERR_CERT_",), "The website's security certificate was rejected (the browser reported: {code})."),
    (("certificate verify failed", "unable to get local issuer", "unable to get issuer", "self-signed",
      "self signed", "certificate has expired"),
     "The website's security certificate could not be verified. The usual causes are a self-signed certificate, "
     "an expired one, or one issued by an authority ScrapeDesk does not know. " + EXTRA_TRUST_HELP),
]


def explain_failure(description: str) -> str:
    """A plain-language explanation if an error text is a failed certificate check, else ''."""
    lowered = description.lower()
    for words, message in _REASONS:
        found = next((word for word in words if word.lower() in lowered), None)
        if found:
            code = ""
            if "{code}" in message:
                position = description.find("ERR_CERT_")
                code = description[position:].split()[0].rstrip(".,;:)'\"") if position >= 0 else found
            return message.format(code=code) if "{code}" in message else message
    return ""
