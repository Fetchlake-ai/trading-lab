"""Used by the Update check workflow: updates a real 0.2.0, with data in it, to the published version. Nothing is a stand-in.

python packaging/release_check.py OLD_APP
"""
import os
import subprocess
import sys
import time

import duckdb
import httpx
from update_test import call, wait_for

from trading_lab import __version__, database

ROWS = 100_000
RESULT = '{"total_pct": 1, "bench_total_pct": 2, "worst_fall_pct": -3, "mode": "clean"}'   # what the list of tests shows


def close():
    call("/api/quit", "POST")
    time.sleep(6)


def open_old(app):
    subprocess.Popen([app])
    wait_for(os.environ["OLD_VERSION"], 90)
    call("/api/data", timeout=60)   # the Lab makes its database when a page first needs it


app = sys.argv[1]
open_old(app)
close()
with duckdb.connect(str(database.file())) as con:
    con.execute(f"INSERT INTO prices_raw SELECT 'TST.AU', DATE '2005-01-01' + CAST(i % 7000 AS INTEGER), 1, 1, 1, 1, 1, i FROM range({ROWS}) t(i)")
    con.execute("INSERT INTO tests (id, name, rule, rule_key, period, result) VALUES (nextval('test_ids'), 'Kept?', '{}', 'x', 'practice', ?)", [RESULT])
    con.execute("INSERT OR REPLACE INTO settings VALUES ('update_check', 'yes')")

open_old(app)
# GitHub limits how often one address can ask, and test machines share addresses. The limit clears within an hour.
stop = time.time() + 65 * 60
while True:
    try:
        left = httpx.get("https://api.github.com/rate_limit", timeout=10).json()["resources"]["core"]   # asking this is free
        print(f"GitHub allows this address {left['remaining']} more of {left['limit']} requests, until {time.ctime(left['reset'])}", flush=True)
    except (httpx.HTTPError, ValueError, KeyError) as e:
        left = {"remaining": 0}
        print("GitHub's limit couldn't be read:", repr(e), flush=True)
    if left["remaining"]:
        found = call("/api/update?force=true", timeout=30)
        if found["latest"]:
            break
        print("Asked, but no update was found:", found, flush=True)
    assert time.time() < stop, "The Lab couldn't look up the latest version."
    time.sleep(20)
assert found["can_install"] and found["latest"]["version"] == __version__, found
print(call("/api/update/install", "POST", 300), flush=True)
wait_for(__version__, 200)
call("/api/data", timeout=60)
assert "Kept?" in str(call("/api/tests", timeout=60)), "The new version doesn't list the old test."
close()

with duckdb.connect(str(database.file()), read_only=True) as con:
    rows, total = con.execute("SELECT count(*), sum(volume) FROM prices_raw").fetchone()
    assert (rows, total) == (ROWS, ROWS * (ROWS - 1) / 2), (rows, total)
    assert database.get_setting(con, "update_check") == "yes"
print(f"The update button went from {os.environ['OLD_VERSION']} to {__version__}. All {rows:,} prices, the test and the settings are still there.")
