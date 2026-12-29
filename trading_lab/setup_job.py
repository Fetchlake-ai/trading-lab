"""Downloads the ASX price history into the built-in database, then tidies it.

Runs in the background, one job at a time. It saves as it goes, so it can be stopped and carried on.
The key is kept in memory for the job only and is never saved here.
"""
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np

from . import clean, database, practice
from .eodhd import Client, DailyLimit, EodhdError, KeyRefused

log = logging.getLogger(__name__)
SYD = ZoneInfo("Australia/Sydney")
BATCH = 24
EXTRAS = [("STW.AU", "STW", "SPDR S&P/ASX 200 ETF", "ETF")]   # the index fund tests are compared with
MAX_CATCH_UP_DAYS = 45    # further behind than this, a fresh download is simpler
FAILED_SHARE_LIMIT = 0.5  # stop when half of a batch fails: the connection is probably down

_state = {"stage": None, "done": 0, "total": 0, "message": None, "error": None}
_stop = threading.Event()
_lock = threading.Lock()
_thread: threading.Thread | None = None


def busy() -> bool:
    return _thread is not None and _thread.is_alive()


def status() -> dict:
    con = database.connect()
    total, done = con.execute("SELECT count(*), count(*) FILTER (WHERE downloaded) FROM companies").fetchone()
    ready = database.get_setting(con, "ready") == "yes"
    out = {"busy": busy(), **_state, "ready": ready, "mode": database.get_setting(con, "mode", "clean"),
           "saved": done, "companies": total, "as_of": None, "report": None, "size_mb": 0}
    if ready:
        out["as_of"] = database.get_setting(con, "as_of")
        out["report"] = json.loads(database.get_setting(con, "report", "null"))
    if database.file().exists():
        out["size_mb"] = round(database.file().stat().st_size / 1e6)
    return out


def start(kind: str, key: str | None = None, mode: str | None = None) -> bool:
    """kind: 'download', 'update' or 'tidy'. False if something is already running."""
    global _thread
    with _lock:
        if busy():
            return False
        _stop.clear()
        _state.update(stage="starting", done=0, total=0, message=None, error=None)
        _thread = threading.Thread(target=_run, args=(kind, key, mode), daemon=True)
        _thread.start()
        return True


def stop():
    _stop.set()


def wait(timeout=None):
    if _thread:
        _thread.join(timeout)


def _run(kind, key, mode):
    con = database.connect()
    client = None
    try:
        if mode:
            database.set_setting(con, "mode", mode)
        if kind != "tidy":
            client = Client(key)
            finished = download(con, client) if kind == "download" else update(con, client)
            if not finished:
                _state.update(stage=None, message="Stopped. Your progress is saved.")
                return
        _state.update(stage="tidying", message=None)
        report = clean.run(con)
        database.set_setting(con, "report", json.dumps(report))
        as_of = con.execute("SELECT max(day) FROM prices_raw").fetchone()[0]
        database.set_setting(con, "as_of", as_of.isoformat() if as_of else "")
        database.set_setting(con, "ready", "yes")
        practice.settle(con)
        con.execute("CHECKPOINT")
        _state.update(stage=None, message="Finished.")
    except EodhdError as e:
        _state.update(stage=None, error=str(e))
    except Exception as e:  # noqa: BLE001  shown to the person; the type only, as details could hold an address
        log.exception("setup failed") if kind == "tidy" else log.error("setup failed: %s", type(e).__name__)
        _state.update(stage=None, error=f"Something went wrong ({type(e).__name__}). Your progress is saved, so try again.")
    finally:
        if client:
            client.close()


# ---------- first download ----------

def save_companies(con, client):
    rows = {}
    for listed in (False, True):   # listed last, so it wins if a code is in both lists
        for s in client.symbols(delisted=not listed):
            if s.get("Type") == "Common Stock" and s.get("Code"):
                rows[f"{s['Code']}.AU"] = (s["Code"], s.get("Name") or s["Code"], "share", listed)
    if not rows:
        raise EodhdError("EODHD APIs sent an empty list of companies. Try again later.")
    for t, code, name, kind in EXTRAS:
        rows[t] = (code, name, kind, True)
    con.executemany("""INSERT INTO companies (ticker, code, name, kind, listed) VALUES (?, ?, ?, ?, ?)
                       ON CONFLICT (ticker) DO UPDATE SET name = excluded.name, listed = excluded.listed""",
                    [(t, *v) for t, v in rows.items()])


def download(con, client) -> bool:
    _state.update(stage="downloading")
    save_companies(con, client)
    # The comparison fund first, then shares.
    todo = [r[0] for r in con.execute("SELECT ticker FROM companies WHERE NOT downloaded ORDER BY kind, ticker").fetchall()]
    total = con.execute("SELECT count(*) FROM companies").fetchone()[0]
    return fetch_all(con, client, todo, total - len(todo), total)


def fetch_all(con, client, todo, done, total) -> bool:
    """Whole histories for these tickers. False if stopped part-way."""
    _state.update(done=done, total=total)
    failed = []

    def one(t):
        try:
            return t, client.history(t)
        except (DailyLimit, KeyRefused):
            raise
        except EodhdError:
            return t, None

    with ThreadPoolExecutor(max_workers=8) as pool:
        for k in range(0, len(todo), BATCH):
            if _stop.is_set():
                return False
            got = list(pool.map(one, todo[k:k + BATCH]))
            good = [(t, h) for t, h in got if h is not None]
            failed += [t for t, h in got if h is None]
            if good:
                save_batch(con, good)
            _state["done"] += len(good)
            if len(got) - len(good) > max(2, len(got) * FAILED_SHARE_LIMIT):
                raise EodhdError("The connection to EODHD APIs keeps failing. Your progress is saved: carry on when it’s back.")
    if failed:
        raise EodhdError(f"{len(failed)} {'company' if len(failed) == 1 else 'companies'} didn’t download. Press Carry on to try again.")
    return True


def number(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def split_ratio(raw) -> tuple[float, float] | None:
    try:
        new, old = (float(x) for x in str(raw).split("/"))
    except ValueError:
        return None
    return (new, old) if new > 0 and old > 0 else None


def insert_prices(con, tickers: list[str], rows: list[dict]):
    if not rows:
        return
    cols = {k: np.array([number(r.get(src)) for r in rows]) for k, src in
            (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close"), ("a", "adjusted_close"), ("v", "volume"))}
    batch = {"t": np.array(tickers, dtype=object), "d": np.array([r["date"] for r in rows], dtype=object), **cols}
    con.register("batch", batch)
    n = "nullif({0}, 'nan'::DOUBLE)"
    con.execute(f"""INSERT INTO prices_raw SELECT t, d::DATE, {', '.join(n.format(k) for k in 'ohlcav')} FROM batch""")
    con.unregister("batch")


def save_batch(con, histories):
    """All of these companies are saved together or not at all, so a crash can't leave half a history."""
    con.execute("BEGIN")
    try:
        names = [t for t, _ in histories]
        for table in ("prices_raw", "dividends", "splits"):
            con.execute(f"DELETE FROM {table} WHERE ticker IN (SELECT unnest(?::TEXT[]))", [names])
        tickers, rows, divs, splits = [], [], [], []
        for t, h in histories:
            seen = {r["date"]: r for r in h["eod"] if r.get("date")}   # one row per day
            rows += seen.values()
            tickers += [t] * len(seen)
            divs += [(t, d["date"], number(d.get("value")), d.get("currency")) for d in h["div"] if d.get("date")]
            splits += [(t, s["date"], *r) for s in h["splits"] if s.get("date") and (r := split_ratio(s.get("split")))]
        insert_prices(con, tickers, rows)
        if divs:
            con.executemany("INSERT INTO dividends VALUES (?, ?, ?, ?)", divs)
        if splits:
            con.executemany("INSERT INTO splits VALUES (?, ?, ?, ?)", splits)
        con.execute("UPDATE companies SET downloaded = true WHERE ticker IN (SELECT unnest(?::TEXT[]))", [names])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise


# ---------- adding the latest days ----------

def last_finished_day() -> date:
    """The latest trading day whose prices should be out (after 7pm in Sydney)."""
    now = datetime.now(SYD)
    d = now.date() if now.hour >= 19 else now.date() - timedelta(days=1)
    closed = set(clean.holidays())
    while d.weekday() > 4 or d.isoformat() in closed:
        d -= timedelta(days=1)
    return d


def missing_days(newest: date, last: date) -> list[date]:
    closed = set(clean.holidays())
    days = [newest + timedelta(days=i) for i in range(1, (last - newest).days + 1)]
    return [d for d in days if d.weekday() < 5 and d.isoformat() not in closed]


def update(con, client) -> bool:
    newest = con.execute("SELECT max(day) FROM prices_raw").fetchone()[0]
    if newest is None:
        return download(con, client)
    days = missing_days(newest, last_finished_day())
    if len(days) > MAX_CATCH_UP_DAYS:
        con.execute("UPDATE companies SET downloaded = false")
        return download(con, client)
    _state.update(stage="updating", done=0, total=len(days))
    save_companies(con, client)
    known = {r[0] for r in con.execute("SELECT ticker FROM companies WHERE downloaded").fetchall()}
    for d in days:
        if _stop.is_set():
            return False
        prices = [r for r in client.whole_market(d) if f"{r.get('code')}.AU" in known and r.get("date") == d.isoformat()]
        # A dividend or split changes a share's whole adjusted history, so those are downloaded again.
        changed = {f"{r.get('code')}.AU" for kind in ("splits", "dividends") for r in client.whole_market(d, kind)} & known
        con.execute("BEGIN")
        try:
            insert_prices(con, [f"{r['code']}.AU" for r in prices], prices)
            if changed:
                con.execute("UPDATE companies SET downloaded = false WHERE ticker IN (SELECT unnest(?::TEXT[]))", [sorted(changed)])
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        _state["done"] += 1
    todo = [r[0] for r in con.execute("SELECT ticker FROM companies WHERE NOT downloaded ORDER BY ticker").fetchall()]
    return fetch_all(con, client, todo, 0, len(todo))
