"""Rules and reports written by AI, with the AI companies faked. The key must never be saved or echoed back."""
import json

import anthropic
import httpx2
import openai
import httpx
import pytest

from tests.test_server import client
from tests.test_setup import con  # noqa: F401  (a fixture)
from trading_lab import ai_report as ai

KEY = "sk-test-SECRET-0123456789abcdef"
HEADS = {p: {"X-AI-Provider": p, "X-AI-Key": KEY} for p in ai.MODELS}
RULE = {"universe": "liquid", "codes": "", "signal": "dip", "look": "month", "volx": 3, "dip_pct": 10, "recover_on": False, "freq": "month", "hold_n": 3,
        "hold_unit": "months", "stop_on": False, "stop_pct": 15, "top_n": 10, "cash": 10000}
DRAFT = {"can_test": True, "reason": "", "name": "Dips", "rule": RULE, "assumed": ["Checks monthly."], "left_out": []}
REPORT = {"summary": "It returned 4.2% a year.", "hypothesis_check": "", "against_index_fund": "The fund returned 6.51%.", "how_it_got_there": "Brokerage was $1,235.",
          "could_be_luck": "It finished 40 trades.", "be_careful": ["Tax isn’t counted."], "try_next": ["Run the final check."]}
RESULT = {"start": "2005-01-04", "end": "2006-12-29", "years": 1.98, "cash": 10000, "final": 10858.0, "total_pct": 8.58, "cagr_pct": 4.21, "worst_fall_pct": -22.0,
          "bench_final": 11344.0, "bench_total_pct": 13.44, "bench_cagr_pct": 6.51, "bench_worst_fall_pct": -9.0, "buys": 41, "sells": 40, "trades": 81,
          "brokerage": 1234.56, "exits": {"hold": 40, "stop": 0, "recovered": 0, "stopped_trading": 0}, "win_rate_pct": 52.5, "avg_held": 8.1, "mode": "clean",
          "few_failures_before": None, "holding": [], "trade_list": [{"code": "AAA", "bought": "2005-02-01", "sold": "2005-05-02", "spent": 1000, "got": 1100, "pct": 10.0, "why": "hold"}],
          "curve": {"dates": ["2005-01-04", "2005-12-30", "2006-12-29"], "strategy": [10000, 12000, 10858], "bench": [10000, 10500, 11344]}}


def fake(monkeypatch, provider, answers, status=200, stop=None):
    """Fakes the company's web address, so the real libraries build the request and read the reply."""
    seen, web = [], httpx2 if provider == "claude" else (httpx2 if openai.DefaultHttpxClient.__mro__[1].__module__.startswith("httpx2") else httpx)

    def handler(req):
        seen.append((req, json.loads(req.content or b"{}")))
        if status != 200:
            return web.Response(status, json={"type": "error", "error": {"type": "x", "message": "no " + KEY, "code": None}})
        text = json.dumps(answers[min(len(seen), len(answers)) - 1])
        if provider == "claude":
            return web.Response(200, json={"id": "m", "type": "message", "role": "assistant", "model": ai.MODELS[provider], "stop_reason": stop or "end_turn", "stop_sequence": None,
                                           "content": [{"type": "text", "text": text}], "usage": {"input_tokens": 1, "output_tokens": 1}})
        return web.Response(200, json={"id": "r", "object": "response", "created_at": 0, "model": ai.MODELS[provider], "status": stop or "completed", "parallel_tool_calls": False, "tool_choice": "auto", "tools": [],
                                       "output": [{"type": "message", "id": "o", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": text, "annotations": []}]}]})

    make = anthropic.Anthropic if provider == "claude" else openai.OpenAI
    monkeypatch.setattr(ai, "_client", lambda p, key, timeout: make(api_key=key, base_url=ai.URLS[p], max_retries=0, http_client=web.Client(transport=web.MockTransport(handler))))
    return seen


def save(con, period="practice", key="k"):  # noqa: F811
    return con.execute("INSERT INTO tests (id, name, rule, rule_key, period, result) VALUES (nextval('test_ids'), 'Dips', ?, ?, ?, ?) RETURNING id",
                       [json.dumps(RULE), key, period, json.dumps(RESULT)]).fetchone()[0]


@pytest.mark.parametrize("p", ai.MODELS)
def test_own_words_become_a_checked_rule(monkeypatch, p):
    seen = fake(monkeypatch, p, [DRAFT])
    r = client.post("/api/ai-rule", json={"idea": "Buy shares that fell 10%"}, headers=HEADS[p]).json()
    assert r["can_test"] and r["rule"]["dip_pct"] == 10 and "volx" not in r["rule"]     # tidied by the same check as the form
    assert seen[0][0].url.host == {"claude": "api.anthropic.com", "openai": "api.openai.com"}[p]
    assert seen[0][1]["model"] == ai.MODELS[p]


def test_an_idea_the_lab_cant_test_says_so(monkeypatch):
    fake(monkeypatch, "claude", [{**DRAFT, "can_test": False, "reason": "It has no company accounts."}])
    assert client.post("/api/ai-rule", json={"idea": "Buy cheap P/E shares"}, headers=HEADS["claude"]).json() == {"can_test": False, "reason": "It has no company accounts."}


def test_settings_outside_the_limits_never_reach_the_form(monkeypatch):
    fake(monkeypatch, "openai", [{**DRAFT, "rule": {**RULE, "top_n": 500}}])
    r = client.post("/api/ai-rule", json={"idea": "Hold 500 shares at once"}, headers=HEADS["openai"]).json()
    assert r["can_test"] is False and "between 1 and 50" in r["reason"]


@pytest.mark.parametrize("p", ai.MODELS)
def test_a_report_is_saved_with_its_test_and_deleted_with_it(monkeypatch, con, p):  # noqa: F811
    seen, i = fake(monkeypatch, p, [REPORT]), save(con)
    assert client.get(f"/api/tests/{i}").json()["report"] is None
    assert client.post(f"/api/tests/{i}/report", headers=HEADS[p]).json() == {"ok": True}
    got = client.get(f"/api/tests/{i}")
    assert got.json()["report"]["summary"] == REPORT["summary"] and got.json()["report"]["unmatched_numbers"] == [] and len(seen) == 1
    assert KEY not in got.text and KEY not in str(con.execute("SELECT * FROM test_reports").fetchall()) and KEY not in json.dumps(seen[0][1])
    client.post(f"/api/tests/{i}/delete")
    assert con.execute("SELECT count(*) FROM test_reports").fetchone()[0] == 0


def test_made_up_numbers_get_one_retry_then_a_warning(monkeypatch, con):  # noqa: F811
    bad = {**REPORT, "summary": "It returned 73.9% a year."}
    seen, i = fake(monkeypatch, "claude", [bad, REPORT]), save(con)
    client.post(f"/api/tests/{i}/report", headers=HEADS["claude"])
    assert len(seen) == 2 and client.get(f"/api/tests/{i}").json()["report"]["unmatched_numbers"] == []
    fake(monkeypatch, "claude", [bad])
    client.post(f"/api/tests/{i}/report", headers=HEADS["claude"])
    assert client.get(f"/api/tests/{i}").json()["report"]["unmatched_numbers"] == ["73.9"]


def test_facts_worked_out_by_hand(con):  # noqa: F811
    f = ai.build_facts("Dips", "check", RULE, RESULT, [], 3, RESULT)
    assert f["by_year"] == [{"year": 2005, "test_pct": 20.0, "index_fund_pct": 5.0}, {"year": 2006, "test_pct": -9.5, "index_fund_pct": 8.0}]
    assert f["gap"] == {"dollars_ahead_of_index_fund": -486.0, "points_a_year_ahead_of_index_fund": -2.3, "years_ahead_of_index_fund": 1, "years_compared": 2}
    assert f["trades_shown"].startswith("the latest 1 of 40") and f["same_rule_on_practice_years"]["cagr_pct"] == 4.21


def test_a_result_without_an_index_fund_still_works():
    r = {**RESULT, "curve": {**RESULT["curve"], "bench": None}, **{k: None for k in RESULT if k.startswith("bench_")}}
    f = ai.build_facts("Dips", "practice", RULE, r, [], 1, None)
    assert "gap" not in f and f["by_year"][0]["index_fund_pct"] is None


@pytest.mark.parametrize("p", ai.MODELS)
@pytest.mark.parametrize("status,says", [(401, "didn’t accept"), (404, "can’t use the AI model"), (429, "limit"), (500, "having trouble")])
def test_problems_are_in_plain_words_without_the_key(monkeypatch, con, p, status, says):  # noqa: F811
    fake(monkeypatch, p, [REPORT], status=status)
    r = client.post(f"/api/tests/{save(con)}/report", headers=HEADS[p])
    assert r.status_code == 502 and says in r.json()["detail"] and KEY not in r.text


@pytest.mark.parametrize("p,stop", [("claude", "refusal"), ("claude", "max_tokens"), ("openai", "incomplete")])
def test_an_unfinished_answer_is_never_saved(monkeypatch, con, p, stop):  # noqa: F811
    fake(monkeypatch, p, [REPORT], stop=stop)
    i = save(con)
    assert client.post(f"/api/tests/{i}/report", headers=HEADS[p]).status_code == 502
    assert client.get(f"/api/tests/{i}").json()["report"] is None


def test_a_key_is_needed():
    assert client.post("/api/ai-rule", json={"idea": "Buy shares that fell"}).status_code == 400
    assert client.post("/api/ai-key/check", headers={"X-AI-Provider": "claude", "X-AI-Key": "short"}).status_code == 400


def test_the_ai_is_told_every_setting():
    from trading_lab import backtest
    for s in backtest.SIGNALS + backtest.UNIVERSES:
        assert s in ai.SETTINGS
    fields = ai.Rule.model_fields
    assert set(fields["signal"].annotation.__args__) == set(backtest.SIGNALS) and set(fields["universe"].annotation.__args__) == set(backtest.UNIVERSES)
