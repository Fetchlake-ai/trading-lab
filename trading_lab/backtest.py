"""Runs a trading rule over past prices.

How a test trades:
- Decisions use prices up to a day's CLOSE. Orders fill at the next trading day's OPEN.
- Buy checks happen on the last trading day of each week, month or quarter. Empty places (up to
  "hold up to N shares") are filled with the best-ranked shares not already held, each given an
  equal part of the account's value (less if cash is short).
- A buy that can't fill because the share doesn't trade is tried for 5 days, then dropped.
- A holding is sold at the next open once its time is up, or after a close that hits the stop-loss,
  or (for the dip rule, if chosen) after a close back at the old high.
- A share that never trades again is sold at its last close. That can flatter results when a company
  failed, so the count is reported.
- Positions are in dollars, not whole shares: adjusted prices make whole-share counts meaningless.
"""
import hashlib
import json
import warnings
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from .panel import Panel

LIQUID_MIN = 1_000_000          # dollars traded a day, on average over 60 days
LOOKBACK = {"week": 5, "month": 21, "3 months": 63, "6 months": 126}
SIGNALS = ("risers", "fallers", "high", "volume", "momentum", "dip", "random")
UNIVERSES = ("liquid", "top200", "all", "codes")
FREQS = ("week", "month", "quarter")
DIP_DAYS = 60
BUY_RETRY_DAYS = 5
GONE_AFTER_DAYS = 10
MIN_FILL_SHARE = 0.25           # skip a buy when cash covers under a quarter of its planned amount

PERIODS = {"practice": (date(2005, 1, 1), date(2022, 12, 31)), "check": (date(2023, 1, 1), None)}
# (trade value up to, flat fee, or share of the trade)
FEES = [(1_000, 5.00, None), (3_000, 10.00, None), (10_000, 19.95, None), (25_000, 29.95, None), (float("inf"), None, 0.0012)]


class RuleError(ValueError):
    pass


def fee(value: float) -> float:
    if value <= 0:
        return 0.0
    for top, flat, pct in FEES:
        if value <= top:
            return flat if flat is not None else round(value * pct + 1e-9, 2)


def normalise(raw: dict) -> dict:
    """Check a rule from the page and return its standard form (settings that don't apply are dropped)."""
    def num(key, label, lo, hi, cast=float):
        try:
            v = cast(raw.get(key))
        except (TypeError, ValueError):
            raise RuleError(f"{label} must be a number.")
        if not lo <= v <= hi:
            raise RuleError(f"{label} must be between {lo:,} and {hi:,}.")
        return v

    def pick(key, label, options):
        if raw.get(key) not in options:
            raise RuleError(f"Choose {label}.")
        return raw[key]

    unit = pick("hold_unit", "days or months for how long to hold", ("days", "months"))
    rule = {
        "universe": pick("universe", "which shares to look at", UNIVERSES),
        "signal": pick("signal", "what to buy", SIGNALS),
        "freq": pick("freq", "how often to check", FREQS),
        "top_n": num("top_n", "The number of shares to hold", 1, 50, int),
        "hold_n": num("hold_n", "How long to hold", 1, 1000 if unit == "days" else 60, int), "hold_unit": unit,
        "cash": round(num("cash", "Starting money", 1000, 10_000_000), 2),
        "stop_on": bool(raw.get("stop_on")),
    }
    if rule["universe"] == "codes":
        codes = sorted({c for c in str(raw.get("codes", "")).upper().replace(",", " ").split()})
        if not codes or len(codes) > 200 or not all(c.isalnum() and len(c) <= 6 for c in codes):
            raise RuleError("Type 1 to 200 ASX codes, like BHP, CBA.")
        rule["codes"] = codes
    if rule["signal"] in ("risers", "fallers"):
        rule["look"] = pick("look", "a period to measure over", LOOKBACK)
    if rule["signal"] == "volume":
        rule["volx"] = round(num("volx", "Times normal volume", 1, 50), 2)
    if rule["signal"] == "dip":
        rule["dip_pct"] = round(num("dip_pct", "The size of the fall", 1, 90), 2)
        rule["recover_on"] = bool(raw.get("recover_on"))
    if rule["stop_on"]:
        rule["stop_pct"] = round(num("stop_pct", "The stop-loss", 1, 90), 2)
    return rule


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    last = (date(y + (m == 11), (m + 1) % 12 + 1, 1) - timedelta(days=1)).day
    return date(y, m + 1, min(d.day, last))


def rule_hash(rule: dict) -> str:
    return hashlib.sha256(json.dumps(rule, sort_keys=True).encode()).hexdigest()[:16]


# ---------- which shares, and which ones to buy ----------

def base_mask(p: Panel, rule: dict) -> np.ndarray:
    if rule["universe"] == "codes":
        return np.isin(np.array(p.codes), rule["codes"])
    return np.ones(len(p.codes), dtype=bool)


def adv60(p: Panel, t: int) -> np.ndarray:
    """60-day average dollars traded, in day t's dollars (days with no trading count as $0)."""
    if t < 59:
        return np.zeros(len(p.codes))
    v = np.nansum(p.vadj[t - 59:t + 1], axis=0, dtype=np.float64) / 60
    return v * np.nan_to_num(p.ratio[t], nan=0.0)


def recent_high(p: Panel, t: int) -> np.ndarray:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmax(p.aclose[t - DIP_DAYS + 1:t + 1], axis=0)


def ranked(p: Panel, t: int, rule: dict, mask: np.ndarray) -> np.ndarray:
    """Share indexes that pass the rule at day t's close, best first."""
    ac = p.aclose
    ok = mask & (np.nan_to_num(p.vadj[t]) > 0)          # traded that day
    if rule["universe"] == "liquid":
        ok &= adv60(p, t) >= LIQUID_MIN
    elif rule["universe"] == "top200":
        adv = adv60(p, t)
        ok &= (adv > 0) & (adv >= np.sort(adv)[-min(200, len(adv))])
    with np.errstate(divide="ignore", invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)   # all-NaN columns (shares not yet listed)
        s = rule["signal"]
        if s in ("risers", "fallers"):
            n = LOOKBACK[rule["look"]]
            if t < n:
                return np.array([], dtype=int)
            ok &= p.first_idx <= t - n
            score = ac[t].astype(np.float64) / ac[t - n] - 1
            if s == "fallers":
                score = -score
        elif s == "high":
            if t < 251:
                return np.array([], dtype=int)
            ok &= p.first_idx <= t - 251
            ok &= ac[t] >= np.nanmax(ac[t - 251:t + 1], axis=0) * (1 - 1e-6)
            score = ac[t].astype(np.float64) / ac[t - 251] - 1   # among new highs, the biggest 1-year rise first
        elif s == "volume":
            if t < 20:
                return np.array([], dtype=int)
            vol = p.vadj[t - 20:t + 1].astype(np.float64) / ac[t - 20:t + 1]
            avg = np.nansum(vol[:-1], axis=0) / 20
            score = vol[-1] / avg
            ok &= (avg > 0) & (score >= rule["volx"])
        elif s == "dip":
            if t < DIP_DAYS - 1:
                return np.array([], dtype=int)
            ok &= p.first_idx <= t - DIP_DAYS + 1
            score = 1 - ac[t].astype(np.float64) / recent_high(p, t)
            ok &= score >= rule["dip_pct"] / 100 - 1e-6
        elif s == "random":
            score = np.random.default_rng(t).random(len(p.codes))   # the same "random" choice every time you run it
        else:  # momentum: the 6 months up to one month ago (the usual research measure)
            if t < 126:
                return np.array([], dtype=int)
            ok &= p.first_idx <= t - 126
            score = ac[t - 21].astype(np.float64) / ac[t - 126] - 1
    ok &= np.isfinite(score)
    idx = np.flatnonzero(ok)
    return idx[np.lexsort((idx, -score[idx]))]


# ---------- calendar ----------

def period_key(d, freq: str):
    if freq == "week":
        return d.isocalendar()[:2]
    if freq == "month":
        return (d.year, d.month)
    return (d.year, (d.month - 1) // 3)


def check_days(p: Panel, start: int, end: int, freq: str) -> set[int]:
    """The window's first day, plus the last trading day of each period (not the window's last day)."""
    out = {start}
    for i in range(start, end):
        if period_key(p.day(i), freq) != period_key(p.day(i + 1), freq):
            out.add(i)
    return out


def exit_index(p: Panel, rule: dict, entry: int) -> int:
    if rule["hold_unit"] == "days":
        return entry + rule["hold_n"]
    return p.idx_on_or_after(add_months(p.day(entry), rule["hold_n"]))


# ---------- the backtest ----------

@dataclass
class Position:
    units: float
    price: float
    entry: int
    exit_at: int
    cost: float
    goal: float | None = None   # sell after a close at or above this


def max_drawdown(values: np.ndarray) -> float:
    peak = np.maximum.accumulate(values)
    return float(np.min(values / peak - 1)) if len(values) else 0.0


def backtest(p: Panel, rule: dict, start: int, end: int) -> dict:
    """Simulate the rule on trading days start..end (indexes into the panel)."""
    mask = base_mask(p, rule)
    checks = check_days(p, start, end, rule["freq"])
    stop = rule["stop_pct"] / 100 if rule["stop_on"] else None
    n_slots = rule["top_n"]
    ao, ac, va = p.aopen, p.aclose, p.vadj
    # A share counts as gone for good if it had no price row in the panel's last 10 trading days.
    gone = p.last_idx < len(p.dates) - 1 - GONE_AFTER_DAYS

    cash = float(rule["cash"])
    pos: dict[int, Position] = {}
    to_buy: dict[int, list] = {}      # share -> [amount, days left, goal]
    to_sell: dict[int, str] = {}      # share -> reason
    equity = np.empty(end - start + 1)
    n_buys = n_sells = 0
    brokerage = 0.0
    exits = {"hold": 0, "stop": 0, "recovered": 0, "stopped_trading": 0}
    trades = []
    wins = closed = 0
    short_checks = 0
    held_days = 0

    def tradable(d, i):
        return va[d, i] > 0 and ao[d, i] > 0

    def close_position(d, i, price, reason):
        nonlocal cash, n_sells, brokerage, wins, closed
        ps = pos.pop(i)
        value = ps.units * price
        f = fee(value)
        cash += value - f
        brokerage += f
        n_sells += 1
        exits[reason] += 1
        closed += 1
        wins += (value - f) > ps.cost
        trades.append({"code": p.codes[i], "bought": p.day(ps.entry).isoformat(), "sold": p.day(d).isoformat(), "why": reason,
                       "spent": round(ps.cost, 2), "got": round(value - f, 2), "pct": round(((value - f) / ps.cost - 1) * 100, 1)})

    for d in range(start, end + 1):
        # 1. orders fill at today's open: sells first, so their cash can pay for buys
        for i in list(to_sell):
            if i in pos and tradable(d, i):
                close_position(d, i, float(ao[d, i]), to_sell.pop(i))
        for i in list(to_buy):
            amount, left, goal = to_buy[i]
            if tradable(d, i):
                del to_buy[i]
                spend = min(amount, cash - fee(min(amount, cash)))
                if spend < amount * MIN_FILL_SHARE:   # not worth a trade: leave the slot for the next check
                    continue
                f = fee(spend)
                price = float(ao[d, i])
                cash -= spend + f
                brokerage += f
                n_buys += 1
                pos[i] = Position(spend / price, price, d, exit_index(p, rule, d), spend + f, goal)
            elif left <= 1:
                del to_buy[i]
            else:
                to_buy[i][1] = left - 1

        # 2. shares that never trade again leave at their last close
        for i in [i for i in pos if gone[i] and p.last_idx[i] == d]:
            to_sell.pop(i, None)
            close_position(d, i, float(ac[d, i]), "stopped_trading")
        for i in [i for i in to_buy if gone[i] and p.last_idx[i] <= d]:
            del to_buy[i]

        equity[d - start] = cash + sum(ps.units * float(ac[d, i]) for i, ps in pos.items())
        held_days += len(pos)
        if d == end:
            break

        # 3. sells for tomorrow's open: hold period over, or stop-loss hit at today's close
        for i, ps in pos.items():
            if i in to_sell:
                continue
            if d + 1 >= ps.exit_at:
                to_sell[i] = "hold"
            elif stop is not None and va[d, i] > 0 and ac[d, i] <= ps.price * (1 - stop):
                to_sell[i] = "stop"
            elif ps.goal is not None and va[d, i] > 0 and ac[d, i] >= ps.goal * (1 - 1e-6):
                to_sell[i] = "recovered"

        # 4. buy check: fill empty slots with the best-ranked shares not already held or ordered
        if d in checks:
            staying = sum(1 for i in pos if i not in to_sell)
            slots = n_slots - staying - len(to_buy)
            if slots > 0:
                picks = [i for i in ranked(p, d, rule, mask) if i not in pos and i not in to_buy][:slots]
                if len(picks) < slots:
                    short_checks += 1
                amount = equity[d - start] / n_slots
                goals = recent_high(p, d) if rule.get("recover_on") else None
                for i in picks:
                    to_buy[i] = [amount, BUY_RETRY_DAYS, None if goals is None else float(goals[i])]

    return summarise(p, rule, start, end, equity, cash, n_buys, n_sells, brokerage, exits, wins, closed,
                     short_checks, len(checks), held_days, trades,
                     [{"code": p.codes[i], "bought": p.day(x.entry).isoformat(), "spent": round(x.cost, 2), "value": round(x.units * float(ac[end, i]), 2)}
                      for i, x in pos.items()])


def summarise(p, rule, start, end, equity, cash, n_buys, n_sells, brokerage, exits, wins, closed,
              short_checks, n_checks, held_days, trades, holding) -> dict:
    cash0 = float(rule["cash"])
    d0, d1 = p.day(start), p.day(end)
    years = max((d1 - d0).days / 365.25, 1 / 365.25)
    bench = p.bench[start:end + 1]
    b_ok = np.isfinite(bench[0]) and np.isfinite(bench[-1])
    bench_v = cash0 * bench / bench[0] if b_ok else None
    final = float(equity[-1])

    # chart: one point per month end (plus the first and last day)
    pts = [0]
    for k in range(1, end - start + 1):
        a, b = p.day(start + k - 1), p.day(start + k)
        if (a.year, a.month) != (b.year, b.month):
            pts.append(k - 1)
    if pts[-1] != end - start:
        pts.append(end - start)

    def cagr(v):
        return (v / cash0) ** (1 / years) - 1 if v > 0 else -1.0

    return {
        "start": d0.isoformat(), "end": d1.isoformat(), "years": round(years, 2),
        "cash": cash0, "final": round(final, 2),
        "total_pct": round((final / cash0 - 1) * 100, 2),
        "cagr_pct": round(cagr(final) * 100, 2),
        "worst_fall_pct": round(max_drawdown(equity) * 100, 2),
        "bench_final": round(float(bench_v[-1]), 2) if b_ok else None,
        "bench_total_pct": round((float(bench_v[-1]) / cash0 - 1) * 100, 2) if b_ok else None,
        "bench_cagr_pct": round(cagr(float(bench_v[-1])) * 100, 2) if b_ok else None,
        "bench_worst_fall_pct": round(max_drawdown(bench_v) * 100, 2) if b_ok else None,
        "buys": n_buys, "sells": n_sells, "trades": n_buys + n_sells,
        "brokerage": round(brokerage, 2),
        "exits": exits,
        "win_rate_pct": round(wins / closed * 100, 1) if closed else None,
        "avg_held": round(held_days / (end - start + 1), 1),
        "checks": n_checks, "short_checks": short_checks,
        "still_held_value": round(final - cash, 2),
        "holding": holding,
        "trade_list": trades[-300:][::-1],
        "curve": {
            "dates": [p.day(start + k).isoformat() for k in pts],
            "strategy": [round(float(equity[k]), 2) for k in pts],
            "bench": [round(float(bench_v[k]), 2) for k in pts] if b_ok else None,
        },
    }


def normalise_benchmark(raw: dict, rule: dict) -> dict:
    kind = raw.get("kind") or "index"
    if kind not in ("index", "share", "random"):
        raise RuleError("Choose what to compare it with.")
    if kind == "random" and rule["signal"] == "random":
        raise RuleError("Your rule already picks at random, so compare it with something else.")
    if kind != "share":
        return {"kind": kind}
    code = str(raw.get("code") or "").strip().upper()
    if not code.isalnum() or len(code) > 6:
        raise RuleError("Type one ASX code to compare with, like BHP.")
    return {"kind": kind, "code": code}


def compare(p: Panel, rule: dict, start: int, end: int, benchmark: dict, dates: list[str]) -> dict | None:
    """The chosen benchmark over the same days, or None for the index fund, which every result already has."""
    if benchmark["kind"] == "index":
        return None
    if benchmark["kind"] == "random":
        same = {k: v for k, v in rule.items() if k not in ("look", "volx", "dip_pct", "recover_on")}
        r = backtest(p, {**same, "signal": "random"}, start, end)
        return {**benchmark, "label": "Same rule, random shares", **{k: r[k] for k in ("final", "total_pct", "cagr_pct", "worst_fall_pct")}, "curve": r["curve"]["strategy"]}
    code = benchmark["code"]
    if code not in p.codes:
        raise RuleError(f"{code} isn’t in your price history, so it can’t be the benchmark. The Lab has shares, but not other index funds.")
    i = p.codes.index(code)
    v = p.aclose[start:end + 1, i].astype(np.float64)
    if p.first_idx[i] > start or not np.isfinite(v[0]):
        raise RuleError(f"{code} has no prices at the start of this period, so it can’t be the benchmark.")
    v = rule["cash"] * v / v[0]
    years = max((p.day(end) - p.day(start)).days / 365.25, 1 / 365.25)
    at = [p.idx_on_or_after(date.fromisoformat(d)) - start for d in dates]
    return {**benchmark, "label": f"Holding {code}", "final": round(float(v[-1]), 2), "total_pct": round((float(v[-1]) / rule["cash"] - 1) * 100, 2),
            "cagr_pct": round(((float(v[-1]) / rule["cash"]) ** (1 / years) - 1) * 100, 2), "worst_fall_pct": round(max_drawdown(v) * 100, 2),
            "curve": [round(float(v[k]), 2) for k in at]}


def window(p: Panel, period: str) -> tuple[int, int]:
    """First and last day (as positions in the arrays) of the practice or the final-check period."""
    a, b = PERIODS[period]
    start, end = p.idx_on_or_after(a), p.idx_on_or_before(b) if b else len(p.dates) - 1
    if end - start < 60:
        raise RuleError("Your price data doesn’t cover enough of that period.")
    return start, end


def few_failures_before(p: Panel) -> int | None:
    """The first year with a normal number of companies leaving the ASX in this data. Before it, most
    failed companies are missing, which makes tests look better than real life. None if there's no such gap."""
    years = np.array([int(str(d)[:4]) for d in p.dates])
    gone = p.last_idx[(p.last_idx >= 0) & (p.last_idx < len(p.dates) - 1 - GONE_AFTER_DAYS)]
    counts = {y: int((years[gone] == y).sum()) for y in range(years[0], years[-1])}
    if not counts or max(counts.values()) < 20:
        return None
    first = next(y for y in counts if counts[y] >= max(counts.values()) / 4)
    return first if first > PERIODS["practice"][0].year else None
