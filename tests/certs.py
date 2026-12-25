"""Throw-away certificate authorities and certificates, so the tests can run real HTTPS servers.

    authority = Authority(folder)                      # a made-up certificate authority
    good = authority.issue("secure.test")              # a certificate for that name, signed by it
    old = authority.issue("secure.test", expired=True)
    alone = self_signed("secure.test", folder)         # not signed by any authority

`authority.pem` is the file a person would put in CA_BUNDLE; the files returned by issue() hold a
private key and a certificate chain, ready for ssl.SSLContext.load_cert_chain().
"""

import itertools
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

_counter = itertools.count(1)


def _key():
    return ec.generate_private_key(ec.SECP256R1())


def _pem_key(key) -> bytes:
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption())


def _name(common_name: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])


def _names(hosts: tuple[str, ...]) -> x509.SubjectAlternativeName:
    return x509.SubjectAlternativeName([x509.DNSName(host) for host in hosts])


class Authority:
    def __init__(self, folder: Path, name: str = "ScrapeDesk test authority"):
        self.folder = folder
        self.key = _key()
        now = datetime.now(UTC)
        self.certificate = (
            x509.CertificateBuilder().subject_name(_name(name)).issuer_name(_name(name))
            .public_key(self.key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=2)).not_valid_after(now + timedelta(days=5))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(self.key.public_key()), critical=False)
            .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                         content_commitment=False, key_encipherment=False, data_encipherment=False,
                                         key_agreement=False, encipher_only=False, decipher_only=False),
                           critical=True)
            .sign(self.key, hashes.SHA256()))
        self.pem = folder / f"authority-{next(_counter)}.pem"
        self.pem.write_bytes(self.certificate.public_bytes(serialization.Encoding.PEM))

    def issue(self, *hosts: str, expired: bool = False) -> Path:
        """A server certificate for `hosts`, signed by this authority. `expired` makes one that ran out yesterday."""
        key = _key()
        now = datetime.now(UTC)
        start, end = (now - timedelta(days=3), now - timedelta(days=1)) if expired else (now - timedelta(days=1),
                                                                                         now + timedelta(days=2))
        certificate = (
            x509.CertificateBuilder().subject_name(_name(hosts[0])).issuer_name(self.certificate.subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(start).not_valid_after(end)
            .add_extension(_names(hosts), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            # Python 3.13 and newer verify strictly, as browsers do: a certificate needs to say who signed it
            # (every real certificate does). Without these two a perfectly good test certificate is refused.
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(self.key.public_key()), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(self.key, hashes.SHA256()))
        path = self.folder / f"server-{next(_counter)}.pem"
        path.write_bytes(_pem_key(key) + certificate.public_bytes(serialization.Encoding.PEM))
        return path


def self_signed(host: str, folder: Path) -> Path:
    """A certificate that vouches for itself - what a test server or a misconfigured site presents."""
    key = _key()
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder().subject_name(_name(host)).issuer_name(_name(host))
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=2))
        .add_extension(_names((host,)), critical=False)
        .sign(key, hashes.SHA256()))
    path = folder / f"self-signed-{next(_counter)}.pem"
    path.write_bytes(_pem_key(key) + certificate.public_bytes(serialization.Encoding.PEM))
    return path
