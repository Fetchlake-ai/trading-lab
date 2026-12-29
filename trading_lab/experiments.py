"""Experiments: a question, a hypothesis and an approach, with the rule and benchmark that test them.

Every save that changes something is a new version, and each test remembers the version it ran, so
someone can see what they believed before and after each result.
"""
import json

from . import backtest
from .backtest import RuleError

TEXTS = {"title": ("a name", 80, True), "question": ("your question", 1000, True), "hypothesis": ("what you expect to happen", 1000, True),
         "approach": ("your approach", 2000, False)}
LABELS = {"title": "name", "question": "question", "hypothesis": "hypothesis", "approach": "approach", "benchmark": "benchmark",
          "universe": "shares to choose from", "codes": "list of shares", "signal": "what to buy", "look": "period measured", "volx": "trading amount",
          "dip_pct": "size of the fall", "recover_on": "selling at the old high", "freq": "how often it trades", "hold_n": "how long to hold",
          "hold_unit": "how long to hold", "stop_on": "stop-loss", "stop_pct": "stop-loss", "top_n": "number of shares held", "cash": "starting money"}


def normalise(raw: dict) -> dict:
    out = {}
    for key, (label, most, needed) in TEXTS.items():
        text = str(raw.get(key) or "").strip()
        if needed and not text:
            raise RuleError(f"Write {label}.")
        if len(text) > most:
            raise RuleError(f"Keep {label} under {most:,} characters.")
        out[key] = text
    out["rule"] = backtest.normalise(raw.get("rule") or {})
    out["benchmark"] = backtest.normalise_benchmark(raw.get("benchmark") or {}, out["rule"])
    return out


def what_changed(old: dict, new: dict) -> list[str]:
    a, b = ({**{k: v for k, v in s.items() if k != "rule"}, **s["rule"]} for s in (old, new))
    return list(dict.fromkeys(LABELS[k] for k in LABELS if a.get(k) != b.get(k)))


def latest(con, experiment_id: int, version_no: int | None = None) -> tuple[int, dict] | None:
    row = con.execute("""SELECT version_no, settings FROM experiment_versions WHERE experiment_id = ? AND (?::INTEGER IS NULL OR version_no = ?)
                         ORDER BY version_no DESC LIMIT 1""", [experiment_id, version_no, version_no]).fetchone()
    return (row[0], json.loads(row[1])) if row else None


def save(con, raw: dict, experiment_id: int | None = None) -> dict:
    new, note = normalise(raw), str(raw.get("note") or "").strip()[:300]
    if experiment_id is None:
        experiment_id = con.execute("SELECT nextval('experiment_ids')").fetchone()[0]
        version_no, note = 1, "Experiment created"
    else:
        before = latest(con, experiment_id)
        if not before:
            raise LookupError("That experiment doesn’t exist.")
        changed = what_changed(before[1], new)
        if not changed:
            return {"id": experiment_id, "version_no": before[0], "changed": False}
        version_no = before[0] + 1
        after_result = con.execute("SELECT 1 FROM experiment_runs WHERE experiment_id = ? LIMIT 1", [experiment_id]).fetchone()
        auto = "Changed: " + ", ".join(changed) + (" (after seeing a result)" if after_result else "")
        note = f"{note}. {auto}" if note and note[-1] not in ".!?" else f"{note} {auto}".strip()
    con.execute("INSERT INTO experiment_versions (experiment_id, version_no, settings, note) VALUES (?, ?, ?, ?)",
                [experiment_id, version_no, json.dumps(new), note])
    return {"id": experiment_id, "version_no": version_no, "changed": True}


def runs(con, experiment_id: int) -> list[dict]:
    rows = con.execute("""SELECT t.id, t.created, t.period, t.result, r.version_no FROM experiment_runs r JOIN tests t ON t.id = r.test_id
                          WHERE r.experiment_id = ? ORDER BY t.id DESC""", [experiment_id]).fetchall()
    out = []
    for i, created, period, result, version_no in rows:
        r = json.loads(result)
        against = r.get("versus") or {"label": "ASX 200 index fund", "total_pct": r["bench_total_pct"]}
        out.append({"id": i, "created": created.isoformat(), "period": period, "version_no": version_no, "total_pct": r["total_pct"],
                    "worst_fall_pct": r["worst_fall_pct"], "benchmark": against["label"], "benchmark_pct": against["total_pct"]})
    return out


def every(con) -> list[dict]:
    ids = [r[0] for r in con.execute("SELECT experiment_id FROM experiment_versions GROUP BY 1 ORDER BY max(created) DESC, 1 DESC").fetchall()]
    out = []
    for i in ids:
        version_no, s = latest(con, i)
        done = runs(con, i)
        out.append({"id": i, "version_no": version_no, "title": s["title"], "question": s["question"], "runs": len(done), "latest": done[0] if done else None})
    return out


def one(con, experiment_id: int) -> dict | None:
    rows = con.execute("SELECT version_no, created, settings, note FROM experiment_versions WHERE experiment_id = ? ORDER BY version_no DESC", [experiment_id]).fetchall()
    if not rows:
        return None
    versions = [{"version_no": v, "created": c.isoformat(), "settings": json.loads(s), "note": n} for v, c, s, n in rows]
    return {"id": experiment_id, "version_no": versions[0]["version_no"], **versions[0]["settings"], "versions": versions, "runs": runs(con, experiment_id)}


def of_test(con, test_id: int) -> dict | None:
    """The experiment a test belongs to, as it was written when the test ran."""
    row = con.execute("SELECT experiment_id, version_no FROM experiment_runs WHERE test_id = ?", [test_id]).fetchone()
    found = latest(con, *row) if row else None
    return {"id": row[0], "version_no": row[1], **{k: found[1][k] for k in TEXTS}} if found else None


def delete(con, experiment_id: int):
    """The experiment, its versions and its results."""
    mine = "(SELECT test_id FROM experiment_runs WHERE experiment_id = ?)"
    con.execute("BEGIN")
    try:
        con.execute(f"DELETE FROM test_reports WHERE test_id IN {mine}", [experiment_id])
        con.execute(f"DELETE FROM tests WHERE id IN {mine}", [experiment_id])
        con.execute("DELETE FROM experiment_runs WHERE experiment_id = ?", [experiment_id])
        con.execute("DELETE FROM experiment_versions WHERE experiment_id = ?", [experiment_id])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
