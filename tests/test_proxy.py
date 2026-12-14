"""Tests for taking the client address from trusted proxies."""

import pytest
from werkzeug.test import Client

import app as app_module

PROXY_ADDR = "172.18.0.3"
CLIENT_ADDR = "203.0.113.7"


def remote_addr_seen(count, forwarded_for=None):
    """
    Send a request "from" PROXY_ADDR through trust_proxies(..., count)
    and return the REMOTE_ADDR that the wrapped app saw.
    """
    seen = {}

    def wsgi_app(environ, start_response):
        seen["addr"] = environ["REMOTE_ADDR"]
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [b"ok"]

    headers = {}
    if forwarded_for is not None:
        headers["X-Forwarded-For"] = forwarded_for
    client = Client(app_module.trust_proxies(wsgi_app, count))
    client.get("/", headers=headers,
               environ_base={"REMOTE_ADDR": PROXY_ADDR})
    return seen["addr"]


@pytest.mark.parametrize("value, expected", [
    (None, 0),
    ("", 0),
    ("0", 0),
    ("1", 1),
    ("2", 2),
])
def test_trusted_proxy_count(monkeypatch, value, expected):
    if value is None:
        monkeypatch.delenv("TRUSTED_PROXY_COUNT", raising=False)
    else:
        monkeypatch.setenv("TRUSTED_PROXY_COUNT", value)
    assert app_module.trusted_proxy_count() == expected


@pytest.mark.parametrize("value", ["-1", "one", "1.5"])
def test_trusted_proxy_count_rejects_bad_values(monkeypatch, value):
    monkeypatch.setenv("TRUSTED_PROXY_COUNT", value)
    with pytest.raises(ValueError, match="TRUSTED_PROXY_COUNT"):
        app_module.trusted_proxy_count()


def test_no_trusted_proxies_ignores_forwarded_for():
    assert remote_addr_seen(0, CLIENT_ADDR) == PROXY_ADDR


def test_trusted_proxy_supplies_client_address():
    assert remote_addr_seen(1, CLIENT_ADDR) == CLIENT_ADDR


def test_only_the_trusted_hop_is_believed():
    # A client can send its own X-Forwarded-For; the proxy appends the
    # real client address, which is the only one to trust
    spoofed = f"198.51.100.99, {CLIENT_ADDR}"
    assert remote_addr_seen(1, spoofed) == CLIENT_ADDR


def test_missing_forwarded_for_keeps_proxy_address():
    assert remote_addr_seen(1) == PROXY_ADDR
