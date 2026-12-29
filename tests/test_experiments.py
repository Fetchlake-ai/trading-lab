"""Experiments keep every version, results remember which version they came from, and benchmarks add up by hand."""
import json

import numpy as np
import pytest

from tests.test_ai_report import REPORT, RESULT, fake, HEADS
from tests.test_backtest import market, rule
from tests.test_server import client
from tests.test_setup import con  # noqa: F401  (a fixture)
from trading_lab import ai_link, backtest as bt, server

X = {"title": "Dips", "question": "Do big shares bounce back?", "hypothesis": "Yes, people sell too fast.", "approach": "",
     "rule": {"universe": "top200", "signal": "dip", "dip_pct": 10, "freq": "month", "top_n": 10, "hold_n": 3, "hold_unit": "months", "cash": 10000}, "benchmark": {"kind": "index"}}


def new(**k):
    return client.post("/api/experiments", json={**X, **k})


@pytest.fixture
def ran(con, monkeypatch):  # noqa: F811
    """Running saves a ready-made result, so these tests don't need prices."""
    calls = []

    def run(r, name, period, benchmark=None):
        calls.append((bt.normalise(r), period, benchmark))
        return con.execute("INSERT INTO tests (id, name, rule, rule_key, period, result) VALUES (nextval('test_ids'), ?, ?, ?, ?, ?) RETURNING id",
                           [name, json.dumps(bt.normalise(r)), bt.rule_hash(bt.normalise(r)), period, json.dumps(RESULT)]).fetchone()[0]
    monkeypatch.setattr(server, "_run_test", run)
    return calls


def test_every_change_is_a_version_and_results_keep_theirs(ran):
    i = new().json()["id"]
    t = client.post(f"/api/experiments/{i}/run", json={"period": "practice"}).json()["id"]
    assert client.post(f"/api/experiments/{i}", json=X).json()["changed"] is False          # nothing new, so no version
    r = client.post(f"/api/experiments/{i}", json={**X, "hypothesis": "No.", "note": "Changed my mind", "rule": {**X["rule"], "dip_pct": 20}}).json()
    assert r["version_no"] == 2
    e = client.get(f"/api/experiments/{i}").json()
    assert e["hypothesis"] == "No." and e["versions"][1]["settings"]["hypothesis"] == X["hypothesis"]
    assert e["versions"][0]["note"] == "Changed my mind. Changed: hypothesis, size of the fall (after seeing a result)"
    assert e["runs"][0]["version_no"] == 1 and e["runs"][0]["benchmark_pct"] == RESULT["bench_total_pct"]
    assert client.get(f"/api/tests/{t}").json()["experiment"]["hypothesis"] == X["hypothesis"]    # as written when it ran


def test_the_final_check_uses_the_version_that_was_tested(ran):
    i = new().json()["id"]
    client.post(f"/api/experiments/{i}", json={**X, "rule": {**X["rule"], "dip_pct": 30}})
    client.post(f"/api/experiments/{i}/run", json={"period": "check", "version_no": 1})
    assert ran[-1][0]["dip_pct"] == 10 and ran[-1][1] == "check"


def test_a_list_of_codes_survives_saving_and_running(ran):
    i = new(rule={**X["rule"], "universe": "codes", "codes": "BHP, CBA"}).json()["id"]
    client.post(f"/api/experiments/{i}/run", json={})
    assert ran[-1][0]["codes"] == ["BHP", "CBA"]


def test_deleting_removes_only_its_own_results(ran, con):  # noqa: F811
    a, b = new().json()["id"], new(title="Other").json()["id"]
    for i in (a, b):
        client.post(f"/api/experiments/{i}/run", json={})
    client.post(f"/api/experiments/{a}/delete")
    assert [x["title"] for x in client.get("/api/experiments").json()] == ["Other"]
    assert con.execute("SELECT count(*) FROM tests").fetchone()[0] == 1 and client.get(f"/api/experiments/{a}").status_code == 404


@pytest.mark.parametrize("bad", [{"title": " "}, {"question": ""}, {"hypothesis": ""}, {"question": "x" * 1001}, {"benchmark": {"kind": "share", "code": "B HP"}},
                                 {"benchmark": {"kind": "moon"}}, {"rule": {}}, {"rule": {**X["rule"], "signal": "random"}, "benchmark": {"kind": "random"}}])
def test_unfinished_experiments_are_refused(con, bad):  # noqa: F811
    assert new(**bad).status_code == 400 and client.get("/api/experiments").json() == []


def test_holding_one_share_worked_out_by_hand():
    p = market({"AAA": [10, 12, 6, 15], "BBB": [np.nan, 5, 5, 5]})
    dates = [p.day(0).isoformat(), p.day(3).isoformat()]
    v = bt.compare(p, rule(), 0, 3, {"kind": "share", "code": "AAA"}, dates)
    assert (v["final"], v["total_pct"], v["worst_fall_pct"], v["curve"]) == (15000, 50, -50, [10000, 15000])
    for code, says in (("BBB", "no prices at the start"), ("VAS", "isn’t in your price history")):
        with pytest.raises(bt.RuleError, match=says):
            bt.compare(p, rule(), 0, 3, {"kind": "share", "code": code}, dates)


def test_the_random_benchmark_is_the_same_rule_with_random_shares():
    px = {c: 10 * np.exp(np.cumsum(np.random.default_rng(i).normal(0, .02, 200))) for i, c in enumerate(("AAA", "BBB", "CCC"))}
    p, dip = market(px), rule(signal="dip", dip_pct=5, recover_on=True)
    r = bt.backtest(p, dip, 60, 199)
    v = bt.compare(p, dip, 60, 199, {"kind": "random"}, r["curve"]["dates"])
    assert v["final"] == bt.backtest(p, rule(), 60, 199)["final"] and len(v["curve"]) == len(r["curve"]["dates"])
    assert bt.compare(p, dip, 60, 199, {"kind": "index"}, []) is None


@pytest.mark.parametrize("p", ["claude", "openai"])
def test_the_report_is_told_the_hypothesis_and_benchmark(monkeypatch, ran, con, p):  # noqa: F811
    i = new().json()["id"]
    t = client.post(f"/api/experiments/{i}/run", json={}).json()["id"]
    versus = {"kind": "share", "code": "BHP", "label": "Holding BHP", "final": 12000, "total_pct": 20, "cagr_pct": 9.6, "worst_fall_pct": -30, "curve": [1, 2, 3]}
    con.execute("UPDATE tests SET result = ? WHERE id = ?", [json.dumps({**RESULT, "versus": versus}), t])
    seen = fake(monkeypatch, p, [{**REPORT, "hypothesis_check": "It doesn’t fit. Holding BHP made 9.6% a year."}])
    assert client.post(f"/api/tests/{t}/report", headers=HEADS[p]).status_code == 200
    sent = seen[0][0].content.decode()
    assert "people sell too fast" in sent and "Holding BHP" in sent
    r = client.get(f"/api/tests/{t}").json()["report"]
    assert r["hypothesis_check"].startswith("It doesn’t fit") and r["unmatched_numbers"] == []


def test_claude_sends_a_complete_experiment(monkeypatch, con):  # noqa: F811
    sent = []
    monkeypatch.setattr(ai_link, "ask", lambda m, path, body=None: sent.append((path, body)) or {})
    ai_link.create_experiment("Dips", "Do they bounce?", "Yes", "dip", compare_with="share", compare_with_code="BHP", stop_loss_percent=10)
    path, body = sent[0]
    assert path == "/experiments" and new(**body).status_code == 200
    e = client.get("/api/experiments/1").json()
    assert e["benchmark"] == {"kind": "share", "code": "BHP"} and e["rule"]["stop_pct"] == 10


def test_claude_is_refused_until_connected(con):  # noqa: F811
    assert client.get("/api/ai/experiments/1").status_code == 403 and client.post("/api/ai/experiments", json=X).status_code == 403
