"""The practice account on made-up prices, with sums that can be checked by hand."""
import json
from datetime import date

import pytest

from tests.test_setup import con, row, weekdays  # noqa: F401  (con is a fixture)
from trading_lab import backtest, clean, database, panel, practice, setup_job

D = weekdays(date(2026, 3, 2), 30)
NOW = 9   # the account opens on D[9]


def load(con, upto, prices=None, splits=(), divs=(), skip=()):
    """Prices for D[0]..D[upto]: open = 10 + day number, unless given."""
    con.execute("DELETE FROM companies")
    hist = []
    for code in ("AAA", "STW"):
        con.execute("INSERT INTO companies VALUES (?, ?, ?, 'share', true, false)", [code + ".AU", code, code])
        eod = [row(D[i], (prices or (lambda i: 10.0 + i))(i)) for i in range(upto + 1) if not (code == "AAA" and i in skip)]
        hist.append((code + ".AU", {"eod": eod, "div": list(divs) if code == "AAA" else [], "splits": list(splits) if code == "AAA" else []}))
    setup_job.save_batch(con, hist)
    database.set_setting(con, "report", json.dumps(clean.run(con)))
    database.set_setting(con, "as_of", D[upto].isoformat())
    database.set_setting(con, "ready", "yes")
    practice.settle(con)


@pytest.fixture
def acc(con, monkeypatch):  # noqa: F811
    monkeypatch.setattr(practice, "today", lambda: D[NOW])
    load(con, NOW)
    practice.open_account(con, 10_000)
    return con


def test_an_order_waits_then_fills_at_the_next_open(acc):
    practice.place(acc, "buy", "aaa", 100)
    practice.settle(acc)
    assert practice.view(acc)["orders"][0]["status"] == "waiting"      # no hindsight: nothing fills today
    load(acc, 11)
    v = practice.view(acc)
    o = v["orders"][0]
    assert (o["status"], o["filled"], o["price"], o["fee"]) == ("filled", D[10], 20.0, 10.0)
    assert v["cash"] == 10_000 - 2_000 - 10 and v["value"] == v["cash"] + 100 * 21
    assert v["bench_pct"] == pytest.approx((21 / 19 - 1) * 100, abs=.01)


def test_settling_twice_changes_nothing(acc):
    practice.place(acc, "buy", "AAA", 100)
    load(acc, 12)
    a = practice.view(acc)
    practice.settle(acc); load(acc, 12)
    assert practice.view(acc) == a


def test_a_day_without_trading_is_skipped(acc):
    practice.place(acc, "buy", "AAA", 10)
    load(acc, 13, skip=(10, 11))
    assert practice.view(acc)["orders"][0]["filled"] == D[12]


def test_selling_some_uses_average_cost(acc, monkeypatch):
    practice.place(acc, "buy", "AAA", 100)
    load(acc, 10)
    monkeypatch.setattr(practice, "today", lambda: D[10])
    practice.place(acc, "sell", "AAA", 40)
    with pytest.raises(practice.OrderError, match="60"):
        practice.place(acc, "sell", "AAA", 61)
    load(acc, 11)
    v = practice.view(acc)
    # bought 100 for 2,010; sold 40 at 21 less $5
    assert v["orders"][0]["profit"] == pytest.approx(40 * 21 - 5 - 2010 * .4)
    assert v["holdings"][0]["qty"] == 60 and v["holdings"][0]["cost"] == pytest.approx(2010 * .6)


def test_you_cannot_spend_more_than_you_have(acc):
    practice.place(acc, "buy", "AAA", 400)          # about $7,600
    with pytest.raises(practice.OrderError, match="free"):
        practice.place(acc, "buy", "AAA", 200)


def test_a_buy_that_opens_too_dear_is_cancelled(acc):
    practice.place(acc, "buy", "AAA", 520)          # $9,880 at the last price, $10,400 at the open
    load(acc, 10)
    v = practice.view(acc)
    assert v["orders"][0]["status"] == "cancelled" and v["cash"] == 10_000 and not v["holdings"]


def test_a_split_and_dividends(acc):
    practice.place(acc, "buy", "AAA", 101)
    half = lambda i: 20.0 if i < 12 else 10.0
    divs = [{"date": D[10].isoformat(), "value": 9, "currency": "AUD"},     # bought that day: not entitled
            {"date": D[14].isoformat(), "value": .5, "currency": "AUD"},
            {"date": D[15].isoformat(), "value": .5, "currency": "USD"}]
    load(acc, 16, prices=half, splits=[{"date": D[12].isoformat(), "split": "2/1"}], divs=divs)
    v = practice.view(acc)
    assert v["holdings"][0]["qty"] == 202
    assert v["cash"] == pytest.approx(10_000 - 2020 - 10 + 101)
    assert len(v["events"]) == 3 and any("USD" in e["text"] for e in v["events"])


@pytest.mark.parametrize("a", [("buy", "NOPE", 1), ("buy", "AAA", 0), ("hold", "AAA", 1), ("sell", "AAA", 1)])
def test_bad_orders_are_refused(acc, a):
    with pytest.raises(practice.OrderError):
        practice.place(acc, *a)


def test_starting_again_clears_everything(acc):
    practice.place(acc, "buy", "AAA", 1)
    practice.close_account(acc)
    assert practice.view(acc) is None
    practice.open_account(acc, 5_000)
    assert practice.view(acc)["orders"] == []


def test_following_an_idea_only_counts_new_days(acc):
    rule = backtest.normalise({"universe": "codes", "codes": "AAA", "signal": "random", "freq": "week", "top_n": 1, "hold_n": 12, "hold_unit": "months", "cash": 10_000})
    acc.execute("INSERT INTO tests (id, name, rule, rule_key, period, result) VALUES (1, 'Idea', ?, 'k', 'practice', '{}')", [json.dumps(rule)])
    practice.follow(acc, 1)
    with pytest.raises(practice.OrderError):
        practice.follow(acc, 1)
    f = practice.follows(acc, panel.build(acc), backtest)[0]
    assert f["days"] == 0 and f["value"] == 10_000 and f["holding"] == []
    load(acc, 12)
    f = practice.follows(acc, panel.build(acc), backtest)[0]
    assert f["days"] == 3 and f["holding"][0]["bought"] == D[10].isoformat() and f["pct"] > 0
