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

from . import __version__, ai_report, ai_setup, backtest, clean, database, experiments, panel, practice, prices, setup_job, updates

HERE = Path(__file__).parent
SUGGESTED = json.loads((HERE / "suggested_tests.json").read_text(encoding="utf-8"))
_testing = threading.Lock()   # one test at a time: each uses a lot of memory
_ordering = threading.Lock()   # so two quick clicks can't spend the same money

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
    return {"ok": True, "app": "fetchlake-trading-lab", "version": __version__}


@app.post("/api/quit")
def quit_lab():
    close_soon()
    return {"ok": True}


def close_soon():
    setup_job.stop()
    threading.Timer(0.5, lambda: (setup_job.wait(20), database.close(), os._exit(0))).start()


# ---------- updates ----------

@app.get("/api/update")
def update_check(force: bool = False):
    return updates.check(force)


@app.post("/api/update/install")
def update_install():
    if setup_job.busy():
        raise HTTPException(409, "Your price history is still downloading. Update when it’s finished, or stop it first.")
    found = updates.check()
    if not found["can_install"]:
        raise HTTPException(400, "There’s no update to install.")
    try:
        result = updates.install(updates.fetch(found["latest"]))
    except (updates.UpdateError, OSError) as e:
        raise HTTPException(502, str(e) if isinstance(e, updates.UpdateError) else "The update couldn’t be saved on this computer.")
    if result == "restarting":
        close_soon()
    return {"result": result}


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
    rows = con.execute("""SELECT t.id, t.created, t.name, t.rule, t.period, t.result, r.experiment_id FROM tests t
                          LEFT JOIN experiment_runs r ON r.test_id = t.id ORDER BY t.id DESC""").fetchall()
    out = []
    for i, created, name, rule, period, result, experiment_id in rows:
        r = json.loads(result)
        out.append({"id": i, "created": created.isoformat(), "name": name, "rule": json.loads(rule), "period": period, "experiment_id": experiment_id,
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
    report = con.execute("SELECT report, created FROM test_reports WHERE test_id = ?", [test_id]).fetchone()
    return {"id": test_id, "name": row[0], "rule": json.loads(row[1]), "period": row[3], "result": json.loads(row[4]), "check_id": checked,
            "experiment": experiments.of_test(con, test_id),
            "report": {**json.loads(report[0]), "written": report[1].date().isoformat()} if report else None}


@app.post("/api/tests/run")
def test_run(rule: dict = Body(), name: str = Body(""), period: str = Body("practice")):
    return {"id": _run_test(rule, name, period)}


def _run_test(rule: dict, name: str, period: str, benchmark: dict | None = None) -> int:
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
            result["versus"] = backtest.compare(p, r, start, end, benchmark, result["curve"]["dates"]) if benchmark else None
            result["few_failures_before"] = backtest.few_failures_before(p) if period == "practice" else None
    except backtest.RuleError as e:
        raise HTTPException(400, str(e))
    except LookupError as e:
        raise HTTPException(409, str(e))
    result["mode"] = database.get_setting(con, "mode", "clean")
    name = (name or "").strip()[:80] or "My test"
    return con.execute("INSERT INTO tests (id, name, rule, rule_key, period, result) VALUES (nextval('test_ids'), ?, ?, ?, ?, ?) RETURNING id",
                      [name, json.dumps(r), key, period, json.dumps(result)]).fetchone()[0]


@app.post("/api/tests/{test_id}/delete")
def test_delete(test_id: int):
    con = database.connect()
    con.execute("DELETE FROM test_reports WHERE test_id = ?", [test_id])
    con.execute("DELETE FROM experiment_runs WHERE test_id = ?", [test_id])
    con.execute("DELETE FROM tests WHERE id = ?", [test_id])
    return {"ok": True}


# ---------- experiments ----------

def _save_experiment(settings: dict, experiment_id: int | None = None) -> dict:
    try:
        return experiments.save(database.connect(), settings, experiment_id)
    except backtest.RuleError as e:
        raise HTTPException(400, str(e))
    except LookupError as e:
        raise HTTPException(404, str(e))


@app.get("/api/experiments")
def experiments_list():
    return experiments.every(database.connect())


@app.post("/api/experiments")
def experiment_new(settings: dict = Body()):
    return _save_experiment(settings)


@app.get("/api/experiments/{experiment_id}")
def experiment_one(experiment_id: int):
    found = experiments.one(database.connect(), experiment_id)
    if not found:
        raise HTTPException(404, "That experiment doesn’t exist.")
    return found


@app.post("/api/experiments/{experiment_id}")
def experiment_change(experiment_id: int, settings: dict = Body()):
    return _save_experiment(settings, experiment_id)


@app.post("/api/experiments/{experiment_id}/run")
def experiment_run(experiment_id: int, period: str = Body("practice"), version_no: int | None = Body(None)):
    con = database.connect()
    found = experiments.latest(con, experiment_id, version_no)
    if not found:
        raise HTTPException(404, "That experiment doesn’t exist.")
    version_no, s = found
    rule = {**s["rule"], "codes": ",".join(s["rule"].get("codes", []))}
    test_id = _run_test(rule, s["title"], period, s["benchmark"])
    con.execute("INSERT INTO experiment_runs VALUES (?, ?, ?)", [test_id, experiment_id, version_no])
    return {"id": test_id}


@app.post("/api/experiments/{experiment_id}/delete")
def experiment_delete(experiment_id: int):
    experiments.delete(database.connect(), experiment_id)
    return {"ok": True}


# ---------- rules and reports written with the person's own AI key ----------

def _ai_key(provider: str | None, key: str | None) -> tuple[str, str]:
    k = (key or "").strip()
    if provider not in ai_report.MODELS:
        raise HTTPException(400, "Add your AI key on the AI setup page first.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,300}", k):
        raise HTTPException(400, f"That doesn’t look like an API key from {ai_report.COMPANY[provider]}. Copy it again from their website.")
    return provider, k


@app.post("/api/ai-key/check")
def ai_key_check(x_ai_provider: str | None = Header(None), x_ai_key: str | None = Header(None)):
    who = _ai_key(x_ai_provider, x_ai_key)
    try:
        ai_report.check_key(*who)
    except ai_report.AiError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@app.post("/api/ai-rule")
def ai_rule(idea: str = Body(embed=True), x_ai_provider: str | None = Header(None), x_ai_key: str | None = Header(None)):
    who, idea = _ai_key(x_ai_provider, x_ai_key), idea.strip()
    if not 10 <= len(idea) <= 2000:
        raise HTTPException(400, "Describe your idea in a sentence or two.")
    try:
        return ai_report.draft_rule(*who, idea)
    except ai_report.AiError as e:
        raise HTTPException(502, str(e))


@app.post("/api/tests/{test_id}/report")
def test_report(test_id: int, x_ai_provider: str | None = Header(None), x_ai_key: str | None = Header(None)):
    who = _ai_key(x_ai_provider, x_ai_key)
    t, con = test_one(test_id), database.connect()
    earlier = con.execute("""SELECT result FROM tests WHERE period = 'practice' AND rule_key = (SELECT rule_key FROM tests WHERE id = ?)
                             ORDER BY id DESC LIMIT 1""", [test_id]).fetchone() if t["period"] == "check" else None
    tried = con.execute("SELECT count(DISTINCT rule_key) FROM tests").fetchone()[0]
    facts = ai_report.build_facts(t["name"], t["period"], t["rule"], t["result"], _cautions(t["result"]), tried, json.loads(earlier[0]) if earlier else None, t["experiment"])
    try:
        report = ai_report.write_report(*who, facts)
    except ai_report.AiError as e:
        raise HTTPException(502, str(e))
    if con.execute("SELECT 1 FROM tests WHERE id = ?", [test_id]).fetchone():   # it may have been deleted while the AI was writing
        con.execute("INSERT OR REPLACE INTO test_reports (test_id, created, report) VALUES (?, now(), ?)", [test_id, json.dumps(report)])
    return {"ok": True}


# ---------- practice account ----------

def _ready():
    con = database.connect()
    if setup_job.busy() or database.get_setting(con, "ready") != "yes":
        raise HTTPException(409, "Your price history isn’t ready yet. See Price history.")
    return con


def _practice(action):
    con = _ready()
    try:
        with _ordering:
            action(con)
    except practice.OrderError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@app.get("/api/practice")
def practice_view():
    con = database.connect()
    ready = database.get_setting(con, "ready") == "yes" and not setup_job.busy()
    return {"ready": ready, "busy": setup_job.busy(), "as_of": database.get_setting(con, "as_of"),
            "account": practice.view(con) if ready else None,
            "follows": con.execute("SELECT count(*) FROM follows").fetchone()[0]}


@app.post("/api/practice/open")
def practice_open(cash: float = Body(embed=True)):
    return _practice(lambda con: practice.open_account(con, round(cash, 2)))


@app.post("/api/practice/close")
def practice_close():
    return _practice(practice.close_account)


@app.get("/api/practice/quote")
def practice_quote(code: str):
    con = _ready()
    row = con.execute("SELECT ticker, code, name FROM companies WHERE code = ? AND downloaded", [code.strip().upper()]).fetchone()
    price = practice.last_price(con, row[0]) if row else None
    if not price:
        raise HTTPException(404, "That code isn’t in your price history.")
    return {"code": row[1], "name": row[2], "day": price[0], "price": price[1]}


@app.post("/api/practice/order")
def practice_order(side: str = Body(), code: str = Body(), qty: int = Body(), note: str = Body("")):
    return _practice(lambda con: practice.place(con, side, code, qty, note))


@app.post("/api/practice/orders/{order_id}/cancel")
def practice_cancel(order_id: int):
    return _practice(lambda con: practice.cancel(con, order_id))


@app.get("/api/follows")
def follows_list():
    con = _ready()
    with _testing:
        return practice.follows(con, panel.get(con), backtest)


@app.post("/api/follows")
def follow_add(test_id: int = Body(embed=True)):
    return _practice(lambda con: practice.follow(con, test_id))


@app.post("/api/follows/{follow_id}/delete")
def follow_delete(follow_id: int):
    database.connect().execute("DELETE FROM follows WHERE id = ?", [follow_id])
    return {"ok": True}


# ---------- Claude and Codex ----------

@app.get("/api/ai-setup")
def ai_status():
    return ai_setup.status()


@app.post("/api/ai-setup")
def ai_change(app_name: str = Body(alias="app"), on: bool = Body()):
    if app_name not in ai_setup.APPS:
        raise HTTPException(400, "Unknown choice.")
    try:
        ai_setup.change(app_name, ai_setup.command() if on else None)
    except (ai_setup.SetupError, OSError) as e:
        raise HTTPException(400, str(e) if isinstance(e, ai_setup.SetupError) else "The Lab wasn’t allowed to change that settings file.")
    return {"ok": True}


def _ai_allowed():
    """The link only works while at least one AI app is connected in the Lab."""
    if not any(a["connected"] for a in ai_setup.status()):
        raise HTTPException(403, "The user hasn't connected an AI app in the Lab. They can do that on the AI setup page.")


def _cautions(r: dict) -> list[str]:
    """What the AI must mention about a result."""
    care = ["Tax is not counted, and real trades may fill at worse prices."]
    if r["sells"] < 30:
        care.append(f"Only {r['sells']} finished trades: too few to tell skill from luck.")
    if r.get("few_failures_before"):
        care.append(f"Few companies that left the ASX before {r['few_failures_before']} are in the data, so earlier years look better than they were.")
    if r["exits"].get("stopped_trading"):
        care.append(f"{r['exits']['stopped_trading']} shares stopped trading and were sold at their last price. In real life the money back may have been less, or nothing.")
    if (r.get("versus") or {}).get("kind") == "random":
        care.append("The random benchmark is one random run, which can be lucky or unlucky.")
    if r.get("mode") == "raw":
        care.append("Prices were not tidied, so data mistakes may have affected this.")
    return care


def _ai_result(test_id: int) -> dict:
    t = test_one(test_id)
    r = {k: v for k, v in t["result"].items() if k not in ("curve", "trade_list", "holding", "versus")}
    if t["result"].get("versus"):
        r["chosen_benchmark"] = {k: v for k, v in t["result"]["versus"].items() if k != "curve"}
    return {"id": test_id, "name": t["name"], "period": t["period"], "rule": t["rule"], "experiment": t["experiment"], "result": r, "warnings": _cautions(t["result"]),
            "see_it_in_the_lab": f"#test-{test_id}"}


@app.get("/api/ai/overview")
def ai_overview():
    _ai_allowed()
    d, t = data_status(), tests_list()
    return {"price_history_ready": d["ready"] and not d["busy"], "prices_up_to": d["as_of"], "ideas_tried": t["tried"],
            "experiments": experiments_list()[:50],
            "saved_tests": t["saved"][:50], "suggested_tests": t["suggested"]}


@app.get("/api/ai/tests/{test_id}")
def ai_test(test_id: int):
    _ai_allowed()
    return _ai_result(test_id)


@app.post("/api/ai/run")
def ai_run(rule: dict = Body(), name: str = Body("")):
    _ai_allowed()
    return _ai_result(test_run(rule, name, "practice")["id"])


@app.get("/api/ai/experiments/{experiment_id}")
def ai_experiment(experiment_id: int):
    _ai_allowed()
    return experiment_one(experiment_id)


@app.post("/api/ai/experiments")
def ai_experiment_new(settings: dict = Body()):
    """Saved first, so nothing the person agreed to is lost if the run can't start."""
    _ai_allowed()
    saved = _save_experiment(settings)
    out = {"experiment_id": saved["id"], "see_it_in_the_lab": f"#my-{saved['id']}"}
    try:
        return {**out, "test": _ai_result(experiment_run(saved["id"], "practice", 1)["id"])}
    except HTTPException as e:
        return {**out, "not_run": e.detail}


@app.get("/api/ai/practice")
def ai_practice():
    _ai_allowed()
    a = practice_view()["account"]
    if not a:
        return {"account": None}
    return {"account": {**{k: a[k] for k in ("start_cash", "cash", "value", "pct", "bench_pct", "opened", "settled_to")},
                        "holdings": [{k: h[k] for k in ("code", "name", "qty", "cost", "value")} for h in a["holdings"]], "orders": a["orders"][:50]}}


app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="static")
