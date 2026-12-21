import json
import socket
import ssl

import pytest
from conftest import FakeServices, SecureSite
from fastapi import HTTPException

from app import db, delivery, netguard, tls


def test_tls_post_pinned_no_redirect(fake_services, monkeypatch):
    seen = []
    dial = socket.create_connection

    def connect(address, timeout):
        assert address == ("8.8.8.8", 443)
        return dial(("127.0.0.1", FakeServices.secure_port), timeout)

    def receive(handler):
        seen.append((handler.path, handler.headers["Authorization"], handler.rfile.read(2)))
        handler.send_response(307)
        handler.send_header("Location", "https://shop.example.test/again")
        handler.end_headers()

    monkeypatch.setattr(SecureSite, "do_POST", receive, raising=False)
    monkeypatch.setattr(tls, "bundle_file", lambda: FakeServices.trusted_certificate)
    monkeypatch.setattr(socket, "create_connection", connect)
    monkeypatch.setattr(netguard, "resolve", lambda *_: ["8.8.8.8"])
    assert netguard.deliver_once("https://shop.example.test/path?a=b", "POST", "abcd", b"[]") == 307
    with pytest.raises(ssl.SSLCertVerificationError):
        netguard.deliver_once("https://wrong.example.test/", "POST", "abcd", b"[]")
    assert seen == [("/path?a=b", "Bearer abcd", b"[]")]


@pytest.mark.parametrize("url", ["https://127.0.0.1", "https://example.org", "http://example.org",
                                 "https://user:password@example.org", "https://example.org:444"])
def test_no_private_or_mixed(url, monkeypatch):
    monkeypatch.setattr(netguard, "resolve", lambda *_: ["8.8.8.8", "127.0.0.1"])
    monkeypatch.setattr(socket, "create_connection", lambda *_a, **_kw: pytest.fail("unexpected dial"))
    with pytest.raises(netguard.BlockedDestination):
        netguard.deliver_once(url, "HEAD", "", None)


@pytest.mark.parametrize("kind", ["sheets", "webhook", "rest"])
def test_review_and_transfer(kind, monkeypatch):
    calls = []
    monkeypatch.setattr(netguard, "deliver_once", lambda *args: calls.append(args) or 200)
    monkeypatch.setattr(db, "secret_rows", lambda _: {})
    sample = {"private": "excluded-column-value", "title": "=1+1", "token": "secret-text"}
    monkeypatch.setattr(db, "iter_items", lambda *_: iter([sample]))
    run = dict(id=1, scraper_id=2, status="completed")
    cols = ["title", "token"]
    req = delivery.Transfer(kind=kind, action="test", token="secret-text", columns=cols,
                            destination="sheet_1" if kind == "sheets" else "https://example.org/receive")
    with pytest.raises(HTTPException):
        delivery.deliver(run, req, cols)
    assert not calls
    req.confirmed = True
    delivery.deliver(run, req, cols)
    assert calls[0][1] == ("GET" if kind == "sheets" else "HEAD")
    assert calls[0][-1] is None
    req.action = "send"
    req.expected_rows = 2
    with pytest.raises(HTTPException):
        delivery.deliver(run, req, cols)
    assert len(calls) == 1
    req.expected_rows = 1
    delivery.deliver(run, req, cols)
    url, method, token, body = calls[1]
    assert method == "POST" and token == "secret-text"
    assert b"secret-text" not in body and b"excluded-column-value" not in body
    data = json.loads(body)
    if kind == "sheets":
        assert "valueInputOption=RAW" in url
        assert data == {"values": [cols, ["=1+1", "[hidden]"]]}
    else:
        rows = [{"title": "=1+1", "token": "[hidden]"}]
        assert data == ({"event": "export", "rows": rows} if kind == "webhook" else rows)
