"""The practice account: pretend money, real prices.

- An order placed today fills at the OPENING price of the next day the share trades, with brokerage.
- Nothing fills until that day's prices have been downloaded, so nobody can trade on hindsight.
- settle() works through each new day once: share splits, dividends, then orders. What it has done is
  never recalculated, even if EODHD APIs later changes an old price.
- Whole shares only. Dividends are paid in cash on the ex-dividend date; tax and franking aren't counted.
"""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import database
from .backtest import fee

SYD = ZoneInfo("Australia/Sydney")
BENCH = "STW.AU"


class OrderError(ValueError):
    pass


def today() -> date:
    return datetime.now(SYD).date()


def account(con) -> dict | None:
    row = con.execute("SELECT start_cash, cash, opened, settled_to FROM practice_account").fetchone()
    return dict(zip(("start_cash", "cash", "opened", "settled_to"), row)) if row else None


def open_account(con, start_cash: float):
    if account(con):
        raise OrderError("You already have a practice account.")
    if not 1_000 <= start_cash <= 10_000_000:
        raise OrderError("Start with between $1,000 and $10,000,000.")
    as_of = date.fromisoformat(database.get_setting(con, "as_of"))
    con.execute("INSERT INTO practice_account VALUES (?, ?, ?, ?)", [start_cash, start_cash, today(), as_of])
    snapshot(con, as_of)


def close_account(con):
    con.execute("BEGIN")
    for t in ("practice_account", "practice_orders", "practice_holdings", "practice_events", "practice_days"):
        con.execute(f"DELETE FROM {t}")
    con.execute("COMMIT")


def last_price(con, ticker: str) -> tuple[date, float] | None:
    return con.execute(f"SELECT day, close FROM {database.price_table(con)} WHERE ticker = ? AND close > 0 ORDER BY day DESC LIMIT 1", [ticker]).fetchone()


def place(con, side: str, code: str, qty: int, note: str = "") -> int:
    acc = account(con)
    if not acc:
        raise OrderError("Open a practice account first.")
    code = code.strip().upper()
    found = con.execute("SELECT ticker, listed FROM companies WHERE code = ? AND downloaded", [code]).fetchone()
    price = last_price(con, found[0]) if found else None
    if not price:
        raise OrderError(f"“{code[:10]}” isn’t in your price history. Check the ASX code.")
    if side not in ("buy", "sell") or not 1 <= qty <= 100_000_000:
        raise OrderError("Choose buy or sell, and a whole number of shares.")
    ticker = found[0]
    if side == "buy":
        if not found[1]:
            raise OrderError(f"{code} is no longer on the ASX.")
        waiting = con.execute("SELECT coalesce(sum(estimate), 0) FROM practice_orders WHERE status = 'waiting' AND side = 'buy'").fetchone()[0]
        cost = qty * price[1] + fee(qty * price[1])
        if cost > acc["cash"] - waiting + 1e-6:
            raise OrderError(f"That would cost about ${cost:,.2f}. You have ${max(acc['cash'] - waiting, 0):,.2f} free.")
    else:
        cost = 0
        held = con.execute("SELECT coalesce(sum(qty), 0) FROM practice_holdings WHERE ticker = ?", [ticker]).fetchone()[0]
        selling = con.execute("SELECT coalesce(sum(qty), 0) FROM practice_orders WHERE status = 'waiting' AND side = 'sell' AND ticker = ?", [ticker]).fetchone()[0]
        if qty > held - selling:
            raise OrderError(f"You have {held - selling:,} {code} to sell.")
    return con.execute("""INSERT INTO practice_orders (id, placed, ticker, code, side, qty, estimate, note, status)
                          VALUES (nextval('order_ids'), ?, ?, ?, ?, ?, ?, ?, 'waiting') RETURNING id""",
                       [today(), ticker, code, side, qty, cost, note.strip()[:300]]).fetchone()[0]


def cancel(con, order_id: int):
    con.execute("UPDATE practice_orders SET status = 'cancelled', reason = 'You cancelled it' WHERE id = ? AND status = 'waiting'", [order_id])


def settle(con):
    """Bring the account up to the latest downloaded day. All or nothing, and safe to call at any time."""
    acc = account(con)
    as_of = database.get_setting(con, "as_of")
    if not acc or not as_of:
        return
    last, d = date.fromisoformat(as_of), acc["settled_to"]
    if d >= last:
        return
    con.execute("BEGIN")
    try:
        while d < last:
            d += timedelta(days=1)
            one_day(con, d)
        con.execute("UPDATE practice_account SET settled_to = ?", [last])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise


def event(con, d, text, amount=None):
    con.execute("INSERT INTO practice_events VALUES (?, ?, ?)", [d, text, amount])


def one_day(con, d: date):
    table = database.price_table(con)
    # Splits first: that day's prices are already for the new number of shares.
    for ticker, new, old in con.execute("""SELECT s.ticker, s.new_shares, s.old_shares FROM splits s WHERE s.day = ? AND s.ticker IN
            (SELECT ticker FROM practice_holdings UNION SELECT ticker FROM practice_orders WHERE status = 'waiting')""", [d]).fetchall():
        for t in ("practice_holdings", "practice_orders"):
            con.execute(f"UPDATE {t} SET qty = floor(qty * ? / ? + 1e-9) WHERE ticker = ?" + (" AND status = 'waiting'" if t.endswith("orders") else ""), [new, old, ticker])
        event(con, d, f"{ticker[:-3]} share split: every {old:g} became {new:g}")
    con.execute("DELETE FROM practice_holdings WHERE qty < 1")
    con.execute("UPDATE practice_orders SET status = 'cancelled', reason = 'Too few shares left after a split' WHERE status = 'waiting' AND qty < 1")
    # Dividends go to whoever held the share before this day.
    for ticker, qty, amount, currency in con.execute("""SELECT h.ticker, h.qty, v.amount, v.currency FROM practice_holdings h
            JOIN dividends v ON v.ticker = h.ticker WHERE v.day = ? AND v.amount > 0""", [d]).fetchall():
        if currency and currency != "AUD":
            event(con, d, f"{ticker[:-3]} dividend not added, because it’s paid in {currency}")
            continue
        cash = round(qty * amount, 2)
        con.execute("UPDATE practice_account SET cash = cash + ?", [cash])
        event(con, d, f"{ticker[:-3]} dividend on {qty:,} shares", cash)
    # Orders placed before today, sells first so their cash can pay for buys.
    for oid, ticker, side, qty, price in con.execute(f"""SELECT o.id, o.ticker, o.side, o.qty, p.open FROM practice_orders o
            JOIN {table} p ON p.ticker = o.ticker AND p.day = ? WHERE o.status = 'waiting' AND o.placed < ? AND p.open > 0 AND p.volume > 0
            ORDER BY o.side DESC, o.id""", [d, d]).fetchall():
        fill(con, d, oid, ticker, side, qty, price)
    if con.execute(f"SELECT 1 FROM {table} WHERE day = ? LIMIT 1", [d]).fetchone():
        snapshot(con, d)


def fill(con, d, oid, ticker, side, qty, price):
    value = round(qty * price, 2)
    f = fee(value)
    cash = con.execute("SELECT cash FROM practice_account").fetchone()[0]
    held = con.execute("SELECT qty, cost FROM practice_holdings WHERE ticker = ?", [ticker]).fetchone()
    if side == "buy":
        if value + f > cash + 1e-6:
            con.execute("UPDATE practice_orders SET status = 'cancelled', reason = ? WHERE id = ?",
                        [f"It opened at ${price:,.3f}, so it cost more than your cash", oid])
            return
        con.execute("UPDATE practice_account SET cash = cash - ?", [value + f])
        con.execute("INSERT OR REPLACE INTO practice_holdings VALUES (?, ?, ?)",
                    [ticker, qty + (held[0] if held else 0), value + f + (held[1] if held else 0)])
        profit = None
    else:
        qty = min(qty, held[0] if held else 0)
        if qty < 1:
            con.execute("UPDATE practice_orders SET status = 'cancelled', reason = 'You no longer hold this share' WHERE id = ?", [oid])
            return
        value = round(qty * price, 2)
        f = fee(value)
        cost = held[1] * qty / held[0]   # average cost
        profit = round(value - f - cost, 2)
        con.execute("UPDATE practice_account SET cash = cash + ?", [value - f])
        if qty == held[0]:
            con.execute("DELETE FROM practice_holdings WHERE ticker = ?", [ticker])
        else:
            con.execute("INSERT OR REPLACE INTO practice_holdings VALUES (?, ?, ?)", [ticker, held[0] - qty, held[1] - cost])
    con.execute("UPDATE practice_orders SET status = 'filled', qty = ?, filled = ?, price = ?, fee = ?, profit = ? WHERE id = ?",
                [qty, d, price, f, profit, oid])


def holdings(con, on: date | None = None) -> list[dict]:
    table = database.price_table(con)
    rows = con.execute(f"""
        SELECT h.ticker, c.code, c.name, c.listed, h.qty, h.cost,
               (SELECT arg_max(p.close, p.day) FROM {table} p WHERE p.ticker = h.ticker AND p.close > 0 AND p.day <= ?) AS price
        FROM practice_holdings h JOIN companies c USING (ticker) ORDER BY c.code""", [on or date.max]).fetchall()
    out = [dict(zip(("ticker", "code", "name", "listed", "qty", "cost", "price"), r)) for r in rows]
    for h in out:
        h["value"] = round(h["qty"] * (h["price"] or 0), 2)
    return out


def snapshot(con, d: date):
    cash = con.execute("SELECT cash FROM practice_account").fetchone()[0]
    bench = con.execute(f"SELECT adj_close FROM {database.price_table(con)} WHERE ticker = ? AND day <= ? AND adj_close > 0 ORDER BY day DESC LIMIT 1", [BENCH, d]).fetchone()
    # The index fund is stored as a daily change, because dividends rewrite its older adjusted prices.
    before = con.execute(f"SELECT adj_close FROM {database.price_table(con)} WHERE ticker = ? AND day <= (SELECT max(day) FROM practice_days) AND adj_close > 0 ORDER BY day DESC LIMIT 1", [BENCH]).fetchone()
    level = con.execute("SELECT bench FROM practice_days ORDER BY day DESC LIMIT 1").fetchone()
    new_level = (level[0] if level else 1.0) * (bench[0] / before[0] if level and bench and before else 1.0)
    con.execute("INSERT OR REPLACE INTO practice_days VALUES (?, ?, ?)", [d, cash + sum(h["value"] for h in holdings(con, d)), new_level])


def view(con) -> dict | None:
    """Everything the Practice account page shows."""
    acc = account(con)
    if not acc:
        return None
    hs = holdings(con)
    value = round(acc["cash"] + sum(h["value"] for h in hs), 2)
    orders = con.execute("""SELECT id, placed, code, side, qty, note, status, reason, filled, price, fee, profit FROM practice_orders ORDER BY id DESC LIMIT 300""").fetchall()
    names = ("id", "placed", "code", "side", "qty", "note", "status", "reason", "filled", "price", "fee", "profit")
    days = con.execute("SELECT day, value, bench FROM practice_days ORDER BY day").fetchall()
    return {**acc, "value": value, "pct": round((value / acc["start_cash"] - 1) * 100, 2),
            "bench_pct": round((days[-1][2] - 1) * 100, 2) if days else None, "holdings": hs,
            "orders": [dict(zip(names, o)) for o in orders],
            "events": [dict(zip(("day", "text", "amount"), e)) for e in con.execute("SELECT * FROM practice_events ORDER BY day DESC LIMIT 100").fetchall()],
            "days": [{"day": d, "value": v, "bench": b} for d, v, b in days]}


# ---------- following a tested idea ----------

def follow(con, test_id: int):
    """Freeze a tested rule and watch it from today with pretend money. It's worked out from new prices only."""
    row = con.execute("SELECT name, rule, rule_key FROM tests WHERE id = ?", [test_id]).fetchone()
    if not row:
        raise OrderError("That test doesn’t exist.")
    if con.execute("SELECT 1 FROM follows WHERE rule_key = ?", [row[2]]).fetchone():
        raise OrderError("You’re already following this idea.")
    con.execute("INSERT INTO follows VALUES (nextval('follow_ids'), ?, ?, ?, ?)",
                [row[0], row[1], row[2], date.fromisoformat(database.get_setting(con, "as_of"))])


def follows(con, panel, backtest) -> list[dict]:
    import json
    out = []
    for fid, name, rule, _, since in con.execute("SELECT * FROM follows ORDER BY id").fetchall():
        start = panel.idx_on_or_before(since)
        r = backtest.backtest(panel, json.loads(rule), max(start, 0), len(panel.dates) - 1)
        out.append({"id": fid, "name": name, "since": since, "days": len(panel.dates) - 1 - start, "value": r["final"], "pct": r["total_pct"],
                    "bench_pct": r["bench_total_pct"], "holding": r["holding"], "finished": r["sells"], "curve": r["curve"]})
    return out
