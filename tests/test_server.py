"""The server, offline: EODHD is faked. The key must never be echoed back."""
import httpx
import pytest
from fastapi.testclient import TestClient

from trading_lab import prices
from trading_lab.server import app

KEY = "abc123SECRETkey.x"
client = TestClient(app, base_url="http://localhost")


def fake_eodhd(monkeypatch, handler):
    real = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))


def test_page_and_health_load():
    assert client.get("/api/health").json() == {"ok": True}
    assert "Trading Lab" in client.get("/").text


def test_other_host_names_are_refused():
    assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 400


def test_prices_come_back_in_cents_without_the_key(monkeypatch):
    def handler(req):
        assert req.url.path == "/api/eod/BHP.AU" and req.url.params["api_token"] == KEY
        return httpx.Response(200, json=[{"date": "2026-12-01", "open": 41.99, "close": 42.08, "volume": 10},
                                         {"date": "2026-12-02", "open": 0, "close": 42.5, "volume": 0}])
    fake_eodhd(monkeypatch, handler)
    r = client.get("/api/prices/eodhd?codes=BHP&from=2026-12-01", headers={"X-EODHD-Key": KEY})
    assert r.json() == {"prices": {"BHP": [["2026-12-01", 4199, 4208]]}, "missing": [], "message": None}
    assert KEY not in r.text


def test_wrong_key_is_a_friendly_error(monkeypatch):
    fake_eodhd(monkeypatch, lambda req: httpx.Response(401, text="Unauthenticated"))
    r = client.get("/api/prices/eodhd?codes=BHP", headers={"X-EODHD-Key": KEY})
    assert r.status_code == 400 and "didn’t accept" in r.json()["detail"] and KEY not in r.text


def test_network_errors_dont_leak_the_key(monkeypatch):
    def boom(req):
        raise httpx.ConnectError(f"failed: {req.url}")
    fake_eodhd(monkeypatch, boom)
    r = client.get("/api/prices/eodhd?codes=BHP", headers={"X-EODHD-Key": KEY})
    assert r.json()["missing"] == ["BHP"] and KEY not in r.text


@pytest.mark.parametrize("q", ["", "BHP;DROP", "A" * 9, ",".join(["BHP"] * 61), "BHP&from=1999-01-01", "BHP&from=nope"])
def test_bad_requests_are_refused(q):
    assert client.get(f"/api/prices/eodhd?codes={q}", headers={"X-EODHD-Key": KEY}).status_code == 400


def test_key_is_required():
    assert client.get("/api/prices/eodhd?codes=BHP").status_code == 400
    assert client.post("/api/eodhd/check", headers={"X-EODHD-Key": "a b"}).status_code == 400


def test_index_ticker():
    assert prices.ticker("XJO") == "AXJO.INDX"
    assert prices.ticker("BHP") == "BHP.AU"


@pytest.mark.parametrize("status,body,expected", [
    (200, {"name": "Jo", "email": "jo@example.com", "dailyRateLimit": 20}, {"ok": True, "plan": "free"}),
    (200, {"name": "Jo", "email": "jo@example.com", "dailyRateLimit": 100000}, {"ok": True, "plan": "paid"}),
    (401, "Unauthenticated", {"ok": False, "plan": None}),
])
def test_key_check_returns_only_the_plan(monkeypatch, status, body, expected):
    reply = httpx.Response(status, json=body) if isinstance(body, dict) else httpx.Response(status, text=body)
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: reply)
    assert client.post("/api/eodhd/check", headers={"X-EODHD-Key": KEY}).json() == expected


def test_key_check_when_eodhd_is_having_trouble(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: httpx.Response(500, text="oops"))
    assert client.post("/api/eodhd/check", headers={"X-EODHD-Key": KEY}).status_code == 502
