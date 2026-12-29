"""The server, offline: EODHD is faked. The key must never be echoed back."""
import httpx
import pytest
from fastapi.testclient import TestClient

from trading_lab import prices
from trading_lab.server import app

KEY = "abc123SECRETkey.x"
client = TestClient(app, base_url="http://localhost", headers={"X-Lab": "1"})


def fake_eodhd(monkeypatch, handler):
    real = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))


def test_page_and_health_load():
    assert client.get("/api/health").json()["ok"] is True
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


def test_other_websites_cannot_make_changes():
    for path in ("/api/quit", "/api/data/delete", "/api/data/start"):
        assert TestClient(app, base_url="http://localhost").post(path).status_code == 403


@pytest.fixture
def lab(tmp_path, monkeypatch):
    from trading_lab import database, panel
    monkeypatch.setenv("LAB_DATA_DIR", str(tmp_path))
    database.close(); panel.forget()
    yield database.connect()
    database.close(); panel.forget()


def fill(con):
    """A small made-up market from 2004 to 2024, saved the way a download saves it."""
    import numpy as np
    from datetime import date, timedelta
    from trading_lab import clean, database, setup_job
    closed, rng = set(clean.holidays()), np.random.default_rng(3)
    days = [d for i in range(7600) if (d := date(2004, 1, 1) + timedelta(days=i)).weekday() < 5 and d.isoformat() not in closed]
    for code, kind in (("AAA", "share"), ("BBB", "share"), ("CCC", "share"), ("STW", "ETF")):
        con.execute("INSERT INTO companies VALUES (?, ?, ?, ?, true, false)", [code + ".AU", code, code, kind])
        px = 10 * np.exp(np.cumsum(rng.normal(0, .01, len(days))))
        rows = [{"date": d.isoformat(), "open": p, "high": p, "low": p, "close": p, "adjusted_close": p, "volume": 1e6} for d, p in zip(days, px)]
        setup_job.save_batch(con, [(code + ".AU", {"eod": rows, "div": [], "splits": []})])
    import json
    database.set_setting(con, "report", json.dumps(clean.run(con))); database.set_setting(con, "ready", "yes"); database.set_setting(con, "as_of", days[-1].isoformat())


def test_running_every_suggested_test_then_the_final_check(lab):
    fill(lab)
    listed = client.get("/api/tests").json()
    for s in listed["suggested"]:
        early = client.post("/api/tests/run", json={"rule": s["rule"], "name": s["title"], "period": "check"})
        assert early.status_code == 400 and "practice years first" in early.json()["detail"]
        r = client.post("/api/tests/run", json={"rule": s["rule"], "name": s["title"], "period": "practice"})
        assert r.status_code == 200, r.text
        got = client.get(f"/api/tests/{r.json()['id']}").json()
        assert got["result"]["start"][:4] == "2005" and got["result"]["end"][:4] == "2022" and got["check_id"] is None
        assert client.post("/api/tests/run", json={"rule": s["rule"], "name": s["title"], "period": "check"}).status_code == 200
        assert client.get(f"/api/tests/{r.json()['id']}").json()["check_id"]
    after = client.get("/api/tests").json()
    assert after["tried"] == len(listed["suggested"]) and len(after["saved"]) == 2 * after["tried"]


def test_no_prices_means_no_tests(lab):
    r = client.post("/api/tests/run", json={"rule": {}, "name": "", "period": "practice"})
    assert r.status_code == 409


def test_a_free_plan_cannot_start_the_download(lab, monkeypatch):
    monkeypatch.setattr(prices, "check_key", lambda k: {"ok": True, "plan": "free"})
    r = client.post("/api/data/start", json={"kind": "download"}, headers={"X-EODHD-Key": KEY})
    assert r.status_code == 400 and "free one" in r.json()["detail"]


def test_deleting_prices_keeps_saved_tests(lab):
    fill(lab)
    rule = client.get("/api/tests").json()["suggested"][0]["rule"]
    client.post("/api/tests/run", json={"rule": rule, "name": "x", "period": "practice"})
    assert client.post("/api/data/delete").status_code == 200
    assert client.get("/api/data").json()["ready"] is False and len(client.get("/api/tests").json()["saved"]) == 1


def test_terms_say_what_matters():
    text = client.get("/terms.txt").text
    for needed in ("Last updated: ", "doesn't charge for the Lab", "comes without any real share prices", "affiliate links", "Not financial advice"):
        assert needed in text
    assert text.isascii()   # the Windows installer shows this file too
