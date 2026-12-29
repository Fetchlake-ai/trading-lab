"""Starts a packed copy of the Lab, checks its pages and database work, then closes it."""
import asyncio
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from mcp import ClientSession, StdioServerParameters, stdio_client

BASE = "http://localhost:7200"


def call(path, method="GET"):
    r = urllib.request.Request(BASE + path, method=method, headers={"X-Lab": "1"})
    return urllib.request.urlopen(r, timeout=5).read().decode()


async def ai_link(exe: Path):
    """Talk to the AI link the way Claude and Codex do."""
    async with stdio_client(StdioServerParameters(command=str(exe))) as (read, write):
        async with ClientSession(read, write) as s:
            await s.initialize()
            assert len((await s.list_tools()).tools) == 6
            return (await s.call_tool("lab_overview", {})).content[0].text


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
for who in ("claude", "openai"):   # a made-up key must be refused by the real company, which shows their library was packed properly
    r = urllib.request.Request(BASE + "/api/ai-key/check", method="POST", headers={"X-Lab": "1", "X-AI-Provider": who, "X-AI-Key": "sk-not-a-real-key-0000000000"})
    try:
        urllib.request.urlopen(r, timeout=60)
        sys.exit(f"{who} accepted a made-up key.")
    except urllib.error.HTTPError as e:
        assert "didn’t accept" in e.read().decode(), who
assert subprocess.run([sys.argv[1]], timeout=30).returncode == 0   # opening it twice is harmless
exe = Path(sys.argv[1])
assert "hasn't connected" in asyncio.run(asyncio.wait_for(ai_link(exe.with_name("lab-ai-link" + exe.suffix)), 60))
call("/api/quit", "POST")
assert app.wait(30) == 0
print("The packed app works.")
