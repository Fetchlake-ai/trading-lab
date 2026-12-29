"""Download, tidy and update, using a pretend EODHD with made-up prices and deliberate mistakes."""
from datetime import date, timedelta

import pytest

from trading_lab import clean, database, eodhd, setup_job


def weekdays(start, n):
    closed, out, d = set(clean.holidays()), [], start
    while len(out) < n:
        if d.weekday() < 5 and d.isoformat() not in closed:
            out.append(d)
        d += timedelta(days=1)
    return out


DAYS = weekdays(date(2024, 1, 2), 80)


def row(d, p, adj=None, **kw):
    return {"date": d.isoformat(), "open": p, "high": p * 1.01, "low": p * .99, "close": p,
            "adjusted_close": p if adj is None else adj, "volume": 1000, **kw}


def flat(p=10.0):
    return [row(d, p) for d in DAYS]


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("LAB_DATA_DIR", str(tmp_path))
    database.close()
    yield database.connect()
    setup_job.stop(); setup_job.wait(10)
    database.close()


def save(con, eod, splits=(), ticker="TST.AU"):
    con.execute("INSERT INTO companies VALUES (?, ?, ?, 'share', true, false)", [ticker, ticker[:3], ticker])
    setup_job.save_batch(con, [(ticker, {"eod": eod, "div": [], "splits": list(splits)})])


def left_out(con):
    return {(d.isoformat(), r) for d, r in con.execute("SELECT day, rule FROM left_out").fetchall()}


def test_good_prices_are_all_kept(con):
    save(con, flat())
    r = clean.run(con)
    assert r["left_out"] == 0 and r["total"] == 80 and r["missed_split"] == 0


def test_each_kind_of_mistake_is_left_out(con):
    e = flat()
    e.append(row(date(2024, 1, 6), 10.0))                      # a Saturday
    e.append(row(date(2024, 1, 26), 10.0))                     # Australia Day
    e[5] = row(DAYS[5], 0)                                     # zero
    e[8] = row(DAYS[8], 999999.9999)                           # filler number
    e[11] = row(DAYS[11], 10.0, high=9.0, low=9.5)             # high below low
    e[14] = row(DAYS[14], 10.0, close=12.0)                    # close above the day's high
    e[17] = row(DAYS[17], 10.0, open=8.0)                      # open below the day's low
    e[20] = row(DAYS[20], 45.0)                                # one-day error
    e[30] = row(DAYS[30], 15.0)                                # +50%, gone the next day
    save(con, e)
    r = clean.run(con)
    got = left_out(con)
    assert {("2024-01-06", "closed_day"), ("2024-01-26", "closed_day"), (DAYS[5].isoformat(), "impossible"),
            (DAYS[8].isoformat(), "impossible"), (DAYS[11].isoformat(), "impossible"),
            (DAYS[14].isoformat(), "outside_range"), (DAYS[17].isoformat(), "outside_range"),
            (DAYS[20].isoformat(), "bad_tick"), (DAYS[30].isoformat(), "spike")} <= got
    assert {d for d, _ in got} == {"2024-01-06", "2024-01-26"} | {DAYS[i].isoformat() for i in (5, 8, 11, 14, 17, 20, 30)}
    assert con.execute("SELECT count(*) FROM prices_clean").fetchone()[0] == r["total"] - r["left_out"] == 82 - 9
    assert con.execute("SELECT count(*) FROM prices_raw").fetchone()[0] == 82   # the originals are untouched


def test_a_large_move_that_lasts_is_kept(con):
    save(con, [row(d, 10.0 if i < 40 else 16.0) for i, d in enumerate(DAYS)])
    r = clean.run(con)
    assert r["left_out"] == 0 and r["big_move"] == 1


def test_a_missed_consolidation_is_corrected(con):
    """200 old shares become 1: the price goes from 0.01 to 2.00 a few days before the listed date."""
    save(con, [row(d, 0.01 if i < 40 else 2.0) for i, d in enumerate(DAYS)],
         [{"date": DAYS[45].isoformat(), "split": "1.000000/200.000000"}])
    assert clean.run(con)["missed_split"] == 1
    adj = [a for a, in con.execute("SELECT adj_close FROM prices_clean ORDER BY day").fetchall()]
    assert adj == pytest.approx([2.0] * 80)


def test_two_missed_splits_both_apply_to_the_oldest_prices(con):
    price = lambda i: 0.01 if i < 10 else 0.10 if i < 72 else 2.0
    long_days = weekdays(date(2023, 1, 3), 300)
    save(con, [row(d, 0.01 if i < 60 else 0.10 if i < 220 else 2.0) for i, d in enumerate(long_days)],
         [{"date": long_days[60].isoformat(), "split": "1/10"}, {"date": long_days[220].isoformat(), "split": "1/20"}])
    assert clean.run(con)["missed_split"] == 2
    lo, hi = con.execute("SELECT min(adj_close), max(adj_close) FROM prices_clean").fetchone()
    assert (lo, hi) == pytest.approx((2.0, 2.0))


def test_a_split_already_adjusted_is_left_alone(con):
    save(con, [row(d, 20.0 if i < 40 else 10.0, adj=10.0) for i, d in enumerate(DAYS)],
         [{"date": DAYS[40].isoformat(), "split": "2/1"}, {"date": DAYS[50].isoformat(), "split": "0.000000/1.000000"}])
    assert clean.run(con)["missed_split"] == 0


# ---------- the whole job against a pretend EODHD ----------

class Pretend:
    """Answers like EODHD. Change `fail` to make requests go wrong."""
    def __init__(self):
        self.fail, self.calls, self.days = {}, [], DAYS[:60]
        self.dividend_on = {}

    def get(self, path, **params):
        self.calls.append(path)
        if path in self.fail:
            raise self.fail[path]
        if path.startswith("exchange-symbol-list"):
            return ([{"Code": "OLD", "Name": "Old Co", "Type": "Common Stock"}] if params.get("delisted") else
                    [{"Code": c, "Name": c, "Type": "Common Stock"} for c in ("AAA", "BBB")] + [{"Code": "FND", "Type": "FUND"}])
        if path.startswith("eod-bulk"):
            if params.get("type"):
                return self.dividend_on.get(params["date"], []) if params["type"] == "dividends" else []
            return [{"code": c, **row(date.fromisoformat(params["date"]), 11.0)} for c in ("AAA", "BBB", "STW", "ZZZ")]
        return [row(d, 10.0) for d in self.days] if path.startswith("eod/") else []


@pytest.fixture
def pretend(monkeypatch):
    p = Pretend()
    monkeypatch.setattr(eodhd.Client, "get", lambda self, path, **kw: p.get(path, **kw))
    return p


def run(kind):
    assert setup_job.start(kind, "KEY-not-saved")
    setup_job.wait(30)
    return setup_job.status()


def test_download_then_ready(con, pretend):
    s = run("download")
    assert s["ready"] and not s["error"] and s["companies"] == s["saved"] == 4 and s["as_of"] == DAYS[59].isoformat()
    database.close()   # Windows won't read a file that's open
    assert b"KEY-not-saved" not in database.file().read_bytes()


def test_a_failed_company_can_be_carried_on(con, pretend):
    pretend.fail["eod/BBB.AU"] = eodhd.EodhdError("x")
    s = run("download")
    assert not s["ready"] and "1 company" in s["error"] and s["saved"] == 3
    pretend.fail.clear(); pretend.calls.clear()
    assert run("download")["ready"]
    assert [c for c in pretend.calls if c.startswith("eod/")] == ["eod/BBB.AU"]   # only the missing one


def test_running_out_of_requests_is_explained(con, pretend):
    pretend.fail["exchange-symbol-list/AU"] = eodhd.DailyLimit("Carry on tomorrow")
    s = run("download")
    assert s["error"] == "Carry on tomorrow" and not s["ready"]


def test_update_adds_days_and_redownloads_dividend_payers(con, pretend, monkeypatch):
    run("download")
    pretend.calls.clear()
    pretend.days = DAYS[:62]
    pretend.dividend_on = {DAYS[60].isoformat(): [{"code": "AAA"}]}
    monkeypatch.setattr(setup_job, "last_finished_day", lambda: DAYS[61])
    s = run("update")
    assert s["ready"] and s["as_of"] == DAYS[61].isoformat()
    assert [c for c in pretend.calls if c.startswith("eod/")] == ["eod/AAA.AU"]
    n = dict(con.execute("SELECT ticker, count(*) FROM prices_raw GROUP BY 1").fetchall())
    assert n == {"AAA.AU": 62, "BBB.AU": 62, "STW.AU": 62, "OLD.AU": 60}


def test_switching_tidying_off_uses_the_originals(con):
    assert database.price_table(con) == "prices_clean"
    database.set_setting(con, "mode", "raw")
    assert database.price_table(con) == "prices_raw"
