"""The test engine on small made-up markets where the right answer can be worked out by hand."""
from datetime import date, timedelta
import json
from pathlib import Path

import numpy as np
import pytest

from trading_lab import backtest as bt
from trading_lab.panel import Panel

RULE = {"universe": "all", "signal": "random", "freq": "month", "top_n": 1, "hold_n": 5, "hold_unit": "days", "cash": 10000}


def market(columns: dict, start=date(2020, 1, 1), volume=1e6):
    """columns: code -> closes (nan = no trade). Opens equal closes, so fills are easy to check."""
    n = len(next(iter(columns.values())))
    days, d = [], start
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    c = np.array(list(columns.values()), dtype=np.float32).T
    from trading_lab.panel import ffill
    return Panel(np.array(days, dtype="datetime64[D]"), list(columns), list(columns), c.copy(), ffill(c),
                 np.where(np.isnan(c), np.nan, c * volume), np.where(np.isnan(c), np.nan, 1.0), np.full(n, 100.0))


def rule(**k):
    return bt.normalise({**RULE, **k})


def test_buys_at_the_next_open_and_sells_after_the_hold_with_brokerage():
    p = market({"AAA": [10, 11, 12, 13, 14, 15, 16, 17, 18, 19]})
    r = bt.backtest(p, rule(), 0, 9)
    # check on day 0, buy at day 1's open (11), hold 5 days, sell at day 6's open (16)
    t = r["trade_list"][0]
    spend = 10000 - 19.95
    assert (t["bought"], t["sold"]) == (p.day(1).isoformat(), p.day(6).isoformat())
    assert t["got"] == pytest.approx(spend * 16 / 11 - 29.95, abs=.02)
    assert r["brokerage"] == pytest.approx(19.95 + 29.95) and r["final"] == pytest.approx(t["got"], abs=.02)


def test_future_prices_never_change_a_decision():
    rng = np.random.default_rng(1)
    a = {c: 10 * np.exp(np.cumsum(rng.normal(0, .03, 400))) for c in ("AAA", "BBB", "CCC", "DDD")}
    b = {c: np.concatenate([v[:300], v[300:] * rng.uniform(.3, 3)]) for c, v in a.items()}
    pa, pb = market(a), market(b)
    for s, extra in (("momentum", {}), ("high", {}), ("risers", {"look": "month"}), ("fallers", {"look": "week"}),
                     ("dip", {"dip_pct": 5}), ("volume", {"volx": 1}), ("random", {})):
        r = rule(signal=s, **extra); m = bt.base_mask(pa, r)
        assert bt.ranked(pa, 299, r, m).tolist() == bt.ranked(pb, 299, r, m).tolist(), s


def test_dip_sells_after_the_old_high_comes_back():
    px = [10.0] * 60 + [8.5] * 5 + [9.0] * 20 + [10.5] * 20
    r = bt.backtest(market({"AAA": px}), rule(signal="dip", dip_pct=10, recover_on=True, freq="week", hold_n=12, hold_unit="months"), 59, len(px) - 1)
    assert r["exits"]["recovered"] == 1 and r["trade_list"][0]["pct"] > 15


def test_a_small_fall_is_not_a_dip():
    r = bt.backtest(market({"AAA": [10.0] * 60 + [9.2] * 40}), rule(signal="dip", dip_pct=10, freq="week"), 59, 99)
    assert r["buys"] == 0


def test_stop_loss_sells_the_day_after():
    r = bt.backtest(market({"AAA": [10, 10, 10, 8, 7, 7, 7, 7]}), rule(hold_n=100, stop_on=True, stop_pct=15), 0, 7)
    assert r["exits"]["stop"] == 1 and r["trade_list"][0]["pct"] < -29


def test_a_share_that_disappears_is_sold_at_its_last_price():
    n = np.nan
    r = bt.backtest(market({"AAA": [10, 10, 10, 5] + [n] * 20, "BBB": [n] * 24}), rule(hold_n=100), 0, 23)
    assert r["exits"]["stopped_trading"] == 1 and r["final"] == pytest.approx((10000 - 19.95) / 2 - 19.95, abs=.02)


def test_shares_to_look_at():
    p = market({"BIG": [10.0] * 100, "TNY": [0.01] * 100})
    assert [p.codes[i] for i in bt.ranked(p, 99, rule(universe="liquid"), bt.base_mask(p, rule()))] == ["BIG"]
    r = rule(universe="codes", codes="tny, xyz")
    assert [p.codes[i] for i in bt.ranked(p, 99, r, bt.base_mask(p, r))] == ["TNY"]


@pytest.mark.parametrize("bad", [{"top_n": 0}, {"top_n": "x"}, {"signal": "magic"}, {"cash": 5}, {"universe": "codes", "codes": ""},
                                 {"signal": "dip"}, {"stop_on": True}, {"freq": None}])
def test_bad_rules_are_refused(bad):
    with pytest.raises(bt.RuleError):
        rule(**bad)


def test_brokerage_steps():
    assert [bt.fee(v) for v in (0, 1000, 1001, 10000, 25000, 100000)] == [0, 5, 10, 19.95, 29.95, 120]


def test_suggested_tests_are_valid_and_contain_no_results():
    for s in json.loads(Path(bt.__file__).with_name("suggested_tests.json").read_text(encoding="utf-8")):
        bt.normalise(s["rule"])
        assert set(s) == {"key", "title", "question", "look", "fool", "rule"}
