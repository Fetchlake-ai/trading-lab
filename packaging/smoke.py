"""Starts a packed copy of the Lab, checks its pages and database work, then closes it."""
import json
import subprocess
import sys
import time
import urllib.request

BASE = "http://localhost:7200"


def call(path, method="GET"):
    r = urllib.request.Request(BASE + path, method=method, headers={"X-Lab": "1"})
    return urllib.request.urlopen(r, timeout=5).read().decode()


app = subprocess.Popen([sys.argv[1]])
for _ in range(60):
    try:
        call("/api/health")
        break
    except OSError:
        if app.poll() is not None:
            sys.exit("The app stopped as soon as it started.")
        time.sleep(1)
else:
    app.kill()
    sys.exit("The app didn't start.")
assert "Trading Lab" in call("/")
assert json.loads(call("/api/data"))["ready"] is False
assert len(json.loads(call("/api/data/notes"))["rules"]) == 5
assert json.loads(call("/api/tests"))["suggested"]
assert subprocess.run([sys.argv[1]], timeout=30).returncode == 0   # opening it twice is harmless
call("/api/quit", "POST")
assert app.wait(30) == 0
print("The packed app works.")
