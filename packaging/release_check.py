"""Used by the Update check workflow, on a published version. Nothing here is a stand-in for GitHub.

python packaging/release_check.py add OLD_APP    -> opens an old version, closes it, and puts made-up prices and a test in its database
python packaging/release_check.py kept APP       -> opens the version installed over it, and checks they're all still there
python packaging/release_check.py button OLD_APP -> updates a pretend 0.0.1 with the real update button (key in UPDATE_KEY)
"""
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

import duckdb
from update_test import call, wait_for

from trading_lab import __version__, database

ROWS = 100_000
RESULT = '{"total_pct": 1, "bench_total_pct": 2, "worst_fall_pct": -3, "mode": "clean"}'   # what the list of tests shows


def close():
    call("/api/quit", "POST")
    time.sleep(6)


def add(app):
    subprocess.Popen([app])
    wait_for(os.environ["OLD_VERSION"], 90)
    call("/api/data", timeout=60)   # the Lab makes its database when a page first needs it
    close()
    with duckdb.connect(str(database.file())) as con:
        con.execute(f"INSERT INTO prices_raw SELECT 'TST.AU', DATE '2005-01-01' + CAST(i % 7000 AS INTEGER), 1, 1, 1, 1, 1, i FROM range({ROWS}) t(i)")
        con.execute("INSERT INTO tests (id, name, rule, rule_key, period, result) VALUES (nextval('test_ids'), 'Kept?', '{}', 'x', 'practice', ?)", [RESULT])
        con.execute("INSERT OR REPLACE INTO settings VALUES ('patch_check', 'yes')")


def check_kept():
    with duckdb.connect(str(database.file()), read_only=True) as con:
        rows, total = con.execute("SELECT count(*), sum(volume) FROM prices_raw").fetchone()
        assert (rows, total) == (ROWS, ROWS * (ROWS - 1) / 2), (rows, total)
        assert con.execute("SELECT name FROM tests").fetchall() == [("Kept?",)]
        assert database.get_setting(con, "patch_check") == "yes"
        con.execute("SELECT * FROM test_reports")
    print(f"All {rows:,} prices, the test and the settings are still there.", flush=True)


def kept(app):
    subprocess.Popen([app])
    wait_for(__version__, 90)
    call("/api/data", timeout=60)
    assert "Kept?" in str(call("/api/tests", timeout=60)), "The new version doesn't list the old test."
    close()
    check_kept()


def button(app):
    subprocess.Popen([app])
    wait_for("0.0.1", 90)
    key = os.environ["UPDATE_KEY"]
    assert call("/api/update?force=true")["needs_key"], "Expected updates to be private."
    r = urllib.request.Request("http://localhost:7200/api/update/key", method="POST", headers={"X-Lab": "1", "X-Update-Key": key})
    try:
        urllib.request.urlopen(r, timeout=30).read()
    except urllib.error.HTTPError as e:
        sys.exit(f"The key was refused: {e.read().decode()}")
    found = call("/api/update", timeout=30)
    assert found["can_install"] and found["latest"]["version"] == __version__, found
    print(call("/api/update/install", "POST", 300), flush=True)
    wait_for(__version__, 200)
    close()
    print(f"The real update button went from 0.0.1 to {__version__}.", flush=True)
    if sys.platform == "win32":
        check_kept()


{"add": add, "kept": kept, "button": button}[sys.argv[1]](sys.argv[2])
