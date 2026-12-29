"""The whole market's daily prices as arrays (days x shares), so a test takes seconds.

Every company, including those that have left the ASX, from 2004 (a year of warm-up before 2005).
- aopen:  adjusted open = open x adj_close / close (the price a next-day order fills at)
- aclose: adjusted close, carried forward over days with no trade (for valuing holdings)
- vadj:   adj_close x volume; times `ratio` this gives the dollars traded that day
- ratio:  close / adj_close, carried forward (turns adjusted dollars back into that day's dollars)
Adjusted prices include dividends, so results do too.
"""
import threading
from dataclasses import dataclass
from datetime import date

import numpy as np

from . import database

START = date(2004, 1, 1)
BENCH = "STW.AU"


@dataclass
class Panel:
    dates: np.ndarray        # datetime64[D], oldest first
    codes: list[str]
    names: list[str]
    aopen: np.ndarray
    aclose: np.ndarray
    vadj: np.ndarray
    ratio: np.ndarray
    bench: np.ndarray        # the index fund's adjusted close, carried forward

    def __post_init__(self):
        has = ~np.isnan(self.vadj)
        n_days = len(self.dates)
        any_row = has.any(axis=0)
        self.first_idx = np.where(any_row, has.argmax(axis=0), n_days)
        self.last_idx = np.where(any_row, n_days - 1 - has[::-1].argmax(axis=0), -1)

    def day(self, i: int) -> date:
        return self.dates[i].astype(object)

    def idx_on_or_after(self, d: date) -> int:
        return int(np.searchsorted(self.dates, np.datetime64(d, "D"), side="left"))

    def idx_on_or_before(self, d: date) -> int:
        return int(np.searchsorted(self.dates, np.datetime64(d, "D"), side="right")) - 1


def ffill(a: np.ndarray) -> np.ndarray:
    """Carry each column's last value forward (gaps at the start stay empty)."""
    idx = np.where(np.isnan(a), 0, np.arange(a.shape[0], dtype=np.int32)[:, None])
    np.maximum.accumulate(idx, axis=0, out=idx)
    return a[idx, np.arange(a.shape[1])]


def build(con) -> Panel:
    table = database.price_table(con)
    shares = con.execute(f"""SELECT ticker, code, name FROM companies c WHERE kind = 'share'
                             AND EXISTS (SELECT 1 FROM {table} p WHERE p.ticker = c.ticker AND p.day >= ?) ORDER BY ticker""", [START]).fetchall()
    days = con.execute(f"SELECT DISTINCT day FROM {table} WHERE day >= ? ORDER BY day", [START]).fetchnumpy()["day"].astype("datetime64[D]")
    if not shares or not len(days):
        raise LookupError("There are no prices yet.")
    shape = (len(days), len(shares))
    con.execute("CREATE OR REPLACE TEMP TABLE share_no AS SELECT ticker, row_number() OVER (ORDER BY ticker) - 1 AS i FROM (SELECT unnest(?::TEXT[]) AS ticker)", [[s[0] for s in shares]])
    aopen, aclose, vadj, ratio = (np.full(shape, np.nan, dtype=np.float32) for _ in range(4))
    for year in range(START.year, int(str(days[-1])[:4]) + 1):   # a year at a time keeps memory low
        r = con.execute(f"""
            SELECT k.i::INTEGER AS i, p.day, p.open, p.close, p.adj_close, p.volume FROM {table} p JOIN share_no k USING (ticker)
            WHERE p.day BETWEEN ? AND ?""", [date(year, 1, 1), date(year, 12, 31)]).fetchnumpy()
        op, cl, adj, vol = (np.ma.filled(r[c].astype(np.float64), np.nan) for c in ("open", "close", "adj_close", "volume"))
        at = (np.searchsorted(days, np.ma.getdata(r["day"]).astype("datetime64[D]")), np.ma.getdata(r["i"]))
        ok = (cl > 0) & (adj > 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            aopen[at] = np.where(ok & (op > 0), op * adj / cl, np.nan)
            ratio[at] = np.where(ok, cl / adj, np.nan)
            aclose[at] = np.where(ok, adj, np.nan)
            vadj[at] = np.where(ok, adj * np.nan_to_num(vol), 0.0)
    b = con.execute(f"SELECT day, adj_close FROM {table} WHERE ticker = ? AND day >= ? AND adj_close > 0 ORDER BY day", [BENCH, START]).fetchnumpy()
    bench = np.full((len(days), 1), np.nan)
    if len(b["day"]):
        bench[np.searchsorted(days, np.ma.getdata(b["day"]).astype("datetime64[D]")), 0] = np.ma.filled(b["adj_close"], np.nan)
    return Panel(days, [s[1] for s in shares], [s[2] for s in shares], aopen, ffill(aclose), vadj, ffill(ratio), ffill(bench)[:, 0])


_lock = threading.Lock()
_current: tuple[tuple, Panel] | None = None


def get(con) -> Panel:
    """The arrays for the current data, kept in memory until the data or the tidying choice changes."""
    global _current
    key = (str(database.file()), database.price_table(con), database.get_setting(con, "as_of"), database.get_setting(con, "report"))
    with _lock:
        if _current is None or _current[0] != key:
            _current = None   # free the old arrays first
            _current = (key, build(con))
        return _current[1]


def forget():
    global _current
    with _lock:
        _current = None
