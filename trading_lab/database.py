"""The built-in database: one DuckDB file on this computer. Nothing to install or look after."""
import os
import sys
import threading
from pathlib import Path

import duckdb

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (ticker TEXT PRIMARY KEY, code TEXT, name TEXT, kind TEXT, listed BOOLEAN,
                                      downloaded BOOLEAN DEFAULT false);
-- Exactly what EODHD APIs sent. Tidying never changes these three tables.
CREATE TABLE IF NOT EXISTS prices_raw (ticker TEXT, day DATE, open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE,
                                       adj_close DOUBLE, volume DOUBLE);
CREATE TABLE IF NOT EXISTS dividends (ticker TEXT, day DATE, amount DOUBLE);
ALTER TABLE dividends ADD COLUMN IF NOT EXISTS currency TEXT;
CREATE TABLE IF NOT EXISTS splits (ticker TEXT, day DATE, new_shares DOUBLE, old_shares DOUBLE);
-- Made by tidying (clean.py)
CREATE TABLE IF NOT EXISTS prices_clean (ticker TEXT, day DATE, open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE,
                                         adj_close DOUBLE, volume DOUBLE);
CREATE TABLE IF NOT EXISTS left_out (ticker TEXT, day DATE, rule TEXT);
CREATE TABLE IF NOT EXISTS split_fixes (ticker TEXT, split_day DATE, step_day DATE, log_ratio DOUBLE);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE SEQUENCE IF NOT EXISTS test_ids;
CREATE TABLE IF NOT EXISTS tests (id INTEGER PRIMARY KEY, created TIMESTAMP DEFAULT now(), name TEXT, rule TEXT,
                                  rule_key TEXT, period TEXT, result TEXT);
-- The AI's report on a test, one per test (ai_report.py)
CREATE TABLE IF NOT EXISTS test_reports (test_id INTEGER PRIMARY KEY, created TIMESTAMP DEFAULT now(), report TEXT);
-- Experiments (experiments.py). Every save is a new version; the newest one is the experiment.
CREATE SEQUENCE IF NOT EXISTS experiment_ids;
CREATE TABLE IF NOT EXISTS experiment_versions (experiment_id INTEGER, version_no INTEGER, created TIMESTAMP DEFAULT now(), settings TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS experiment_runs (test_id INTEGER, experiment_id INTEGER, version_no INTEGER);
-- The practice account (practice.py)
CREATE TABLE IF NOT EXISTS practice_account (start_cash DOUBLE, cash DOUBLE, opened DATE, settled_to DATE);
CREATE SEQUENCE IF NOT EXISTS order_ids;
CREATE TABLE IF NOT EXISTS practice_orders (id INTEGER, placed DATE, ticker TEXT, code TEXT, side TEXT, qty BIGINT, estimate DOUBLE,
                                            note TEXT, status TEXT, reason TEXT, filled DATE, price DOUBLE, fee DOUBLE, profit DOUBLE);
CREATE TABLE IF NOT EXISTS practice_holdings (ticker TEXT PRIMARY KEY, qty BIGINT, cost DOUBLE);
CREATE TABLE IF NOT EXISTS practice_events (day DATE, text TEXT, amount DOUBLE);
CREATE TABLE IF NOT EXISTS practice_days (day DATE PRIMARY KEY, value DOUBLE, bench DOUBLE);
CREATE SEQUENCE IF NOT EXISTS follow_ids;
CREATE TABLE IF NOT EXISTS follows (id INTEGER, name TEXT, rule TEXT, rule_key TEXT, since DATE);
"""
_lock = threading.Lock()
_db: duckdb.DuckDBPyConnection | None = None


def folder() -> Path:
    if os.environ.get("LAB_DATA_DIR"):
        return Path(os.environ["LAB_DATA_DIR"])
    name = "Fetchlake Trading Lab"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / name
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / name
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "fetchlake-trading-lab"


def file() -> Path:
    return folder() / "lab.duckdb"


def connect() -> duckdb.DuckDBPyConnection:
    """A cursor on the one shared connection (safe to use from any thread)."""
    global _db
    with _lock:
        if _db is None:
            folder().mkdir(parents=True, exist_ok=True)
            # Kept low so an 8 GB laptop copes; bigger jobs spill to a temporary folder beside the file.
            _db = duckdb.connect(str(file()), config={"memory_limit": "1500MB"})
            _db.execute(SCHEMA)
        return _db.cursor()


def close():
    global _db
    with _lock:
        if _db is not None:
            _db.close()
            _db = None


def get_setting(con, key: str, default: str | None = None) -> str | None:
    row = con.execute("SELECT value FROM settings WHERE key = ?", [key]).fetchone()
    return row[0] if row else default


def set_setting(con, key: str, value: str):
    con.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", [key, value])


def price_table(con) -> str:
    """Which prices tests use: tidied (the default) or exactly as sent."""
    return "prices_raw" if get_setting(con, "mode", "clean") == "raw" else "prices_clean"
