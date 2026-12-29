"""The Lab's small server on this computer: pages, price requests, the built-in database and tests."""
import json
import os
import re
import threading
from pathlib import Path

from fastapi import Body, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import backtest, clean, database, panel, prices, setup_job

HERE = Path(__file__).parent
SUGGESTED = json.loads((HERE / "suggested_tests.json").read_text(encoding="utf-8"))
_testing = threading.Lock()   # one test at a time: each uses a lot of memory

app = FastAPI(title="Fetchlake Trading Lab", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def only_our_pages(request: Request, call_next):
    """Changes need a header that other websites' pages can't send to this computer."""
    if request.method != "GET" and request.headers.get("x-lab") != "1":
        return JSONResponse({"detail": "Refused."}, 403)
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"   # so an update shows straight away
    return response


# Only answer to this computer's own address, so other websites can't trick a browser into using the Lab.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


def _key(raw: str | None) -> str:
    k = (raw or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{8,100}", k):
        raise HTTPException(400, "That doesn’t look like an EODHD APIs key. Copy it again from your EODHD APIs dashboard.")
    return k


@app.get("/api/health")
def health():
    return {"ok": True, "app": "fetchlake-trading-lab"}


@app.post("/api/quit")
def quit_lab():
    setup_job.stop()
    threading.Timer(0.5, lambda: (setup_job.wait(20), database.close(), os._exit(0))).start()
    return {"ok": True}


# ---------- EODHD APIs ----------

@app.get("/api/prices/eodhd")
def prices_eodhd(codes: str, since: str | None = Query(None, alias="from"), x_eodhd_key: str | None = Header(None)):
    key = _key(x_eodhd_key)
    try:
        cs, d = prices.clean_codes(codes), prices.since_param(since)
    except ValueError as e:
        raise HTTPException(400, str(e))
    try:
        out, missing = prices.from_eodhd(key, cs, d)
    except prices.BadKey:
        raise HTTPException(400, "EODHD APIs didn’t accept your key. Check it in Connect your data.")
    return {"prices": out, "missing": missing, "message": None}


def _check(key: str) -> dict:
    result = prices.check_key(key)
    if result is None:
        raise HTTPException(502, "Couldn’t reach EODHD APIs just now. Try again in a minute.")
    return result


@app.post("/api/eodhd/check")
def eodhd_check(x_eodhd_key: str | None = Header(None)):
    return _check(_key(x_eodhd_key))


# ---------- price history ----------

@app.get("/api/data")
def data_status():
    return setup_job.status()


@app.get("/api/data/notes")
def tidying_notes():
    return {"rules": clean.RULES, "fix": clean.FIX, "kept": clean.KEPT}


@app.post("/api/data/start")
def data_start(kind: str = Body(embed=True), mode: str | None = Body(None, embed=True), x_eodhd_key: str | None = Header(None)):
    if kind not in ("download", "update") or mode not in (None, "clean", "raw"):
        raise HTTPException(400, "Unknown choice.")
    key = _key(x_eodhd_key)
    plan = _check(key)
    if not plan["ok"]:
        raise HTTPException(400, "EODHD APIs didn’t accept your key. Check it in Connect your data.")
    if plan["plan"] == "free":
        raise HTTPException(400, "Your EODHD APIs plan is the free one, which has 1 year of prices and 20 requests a day. The full history needs EOD Historical Data: All World.")
    if not setup_job.start(kind, key, mode):
        raise HTTPException(409, "A download is already running.")
    return {"ok": True}


@app.post("/api/data/stop")
def data_stop():
    setup_job.stop()
    return {"ok": True}


@app.post("/api/data/mode")
def data_mode(mode: str = Body(embed=True)):
    if mode not in ("clean", "raw"):
        raise HTTPException(400, "Unknown choice.")
    database.set_setting(database.connect(), "mode", mode)
    return {"ok": True}


@app.post("/api/data/delete")
def data_delete():
    """Deletes the downloaded prices. Saved tests are kept."""
    if setup_job.busy():
        raise HTTPException(409, "Stop the download first.")
    con = database.connect()
    con.execute("BEGIN")
    for t in ("prices_raw", "prices_clean", "dividends", "splits", "left_out", "split_fixes", "companies"):
        con.execute(f"DELETE FROM {t}")
    con.execute("DELETE FROM settings WHERE key IN ('ready', 'as_of', 'report')")
    con.execute("COMMIT")
    con.execute("CHECKPOINT")
    panel.forget()
    return {"ok": True}


# ---------- tests ----------

def _saved(con) -> list[dict]:
    rows = con.execute("SELECT id, created, name, rule, period, result FROM tests ORDER BY id DESC").fetchall()
    out = []
    for i, created, name, rule, period, result in rows:
        r = json.loads(result)
        out.append({"id": i, "created": created.isoformat(), "name": name, "rule": json.loads(rule), "period": period,
                    **{k: r[k] for k in ("total_pct", "bench_total_pct", "worst_fall_pct", "mode")}})
    return out


@app.get("/api/tests")
def tests_list():
    con = database.connect()
    tried = con.execute("SELECT count(DISTINCT rule_key) FROM tests").fetchone()[0]
    return {"suggested": SUGGESTED, "saved": _saved(con), "tried": tried}


@app.get("/api/tests/{test_id}")
def test_one(test_id: int):
    con = database.connect()
    row = con.execute("SELECT name, rule, rule_key, period, result FROM tests WHERE id = ?", [test_id]).fetchone()
    if not row:
        raise HTTPException(404, "That test doesn’t exist.")
    checked = con.execute("SELECT max(id) FROM tests WHERE rule_key = ? AND period = 'check'", [row[2]]).fetchone()[0]
    return {"id": test_id, "name": row[0], "rule": json.loads(row[1]), "period": row[3], "result": json.loads(row[4]), "check_id": checked}


@app.post("/api/tests/run")
def test_run(rule: dict = Body(), name: str = Body(""), period: str = Body("practice")):
    if period not in backtest.PERIODS:
        raise HTTPException(400, "Unknown period.")
    con = database.connect()
    if setup_job.busy() or database.get_setting(con, "ready") != "yes":
        raise HTTPException(409, "Your price history isn’t ready yet. See Price history.")
    try:
        r = backtest.normalise(rule)
        key = backtest.rule_hash(r)
        if period == "check" and not con.execute("SELECT 1 FROM tests WHERE rule_key = ? AND period = 'practice' LIMIT 1", [key]).fetchone():
            raise backtest.RuleError("Run this idea on the practice years first.")
        with _testing:
            p = panel.get(con)
            start, end = backtest.window(p, period)
            result = backtest.backtest(p, r, start, end)
            result["few_failures_before"] = backtest.few_failures_before(p) if period == "practice" else None
    except backtest.RuleError as e:
        raise HTTPException(400, str(e))
    except LookupError as e:
        raise HTTPException(409, str(e))
    result["mode"] = database.get_setting(con, "mode", "clean")
    name = (name or "").strip()[:80] or "My test"
    new = con.execute("INSERT INTO tests (id, name, rule, rule_key, period, result) VALUES (nextval('test_ids'), ?, ?, ?, ?, ?) RETURNING id",
                      [name, json.dumps(r), key, period, json.dumps(result)]).fetchone()[0]
    return {"id": new}


@app.post("/api/tests/{test_id}/delete")
def test_delete(test_id: int):
    database.connect().execute("DELETE FROM tests WHERE id = ?", [test_id])
    return {"ok": True}


app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="static")
