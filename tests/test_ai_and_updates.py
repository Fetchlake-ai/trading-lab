"""Settings files of other apps must survive untouched; updates must be newer, ours and unaltered."""
import hashlib
import json
import sys
import tomllib

import httpx
import pytest

from tests.test_server import client
from trading_lab import ai_link, ai_setup, database, updates

ENTRY = {"command": r"C:\Users\A B\lab-ai-link.exe", "args": []}


@pytest.fixture
def home(tmp_path, monkeypatch):
    claude, codex = tmp_path / "Claude", tmp_path / "codex"
    claude.mkdir(), codex.mkdir()
    monkeypatch.setattr(ai_setup, "claude_folders", lambda: [claude])
    monkeypatch.setenv("CODEX_HOME", str(codex))
    return claude / "claude_desktop_config.json", codex / "config.toml"


def test_claude_keeps_everything_else(home):
    before = {"theme": "dark", "mcpServers": {"other": {"command": "x"}}}
    home[0].write_text(json.dumps(before), encoding="utf-8")
    ai_setup.change("claude", ENTRY)
    now = json.loads(home[0].read_text(encoding="utf-8"))
    assert now["mcpServers"].pop(ai_setup.NAME) == ENTRY and now == before
    assert json.loads(home[0].with_name(home[0].name + ".before-trading-lab").read_text()) == before
    ai_setup.change("claude", None)
    assert json.loads(home[0].read_text(encoding="utf-8")) == before


def test_codex_keeps_comments_and_other_servers(home):
    before = '# my notes\nmodel = "x"\n\n[mcp_servers.other]\ncommand = "y"\n'
    home[1].write_text(before, encoding="utf-8")
    ai_setup.change("codex", ENTRY)
    ai_setup.change("codex", ENTRY)     # connecting twice adds one entry
    text = home[1].read_text(encoding="utf-8")
    assert text.count(ai_setup.START) == 1 and text.startswith(before)
    assert tomllib.loads(text)["mcp_servers"][ai_setup.NAME]["command"] == ENTRY["command"]
    ai_setup.change("codex", None)
    assert home[1].read_text(encoding="utf-8") == before


def test_new_files_and_status(home):
    for app in ("claude", "codex"):
        ai_setup.change(app, ENTRY)
    assert all(a["connected"] for a in ai_setup.status())


@pytest.mark.parametrize("app,i,bad", [("claude", 0, "{oops"), ("claude", 0, "[]"), ("claude", 0, '{"mcpServers": []}'), ("codex", 1, "a = = 1")])
def test_a_broken_settings_file_is_left_alone(home, app, i, bad):
    home[i].write_text(bad, encoding="utf-8")
    with pytest.raises(ai_setup.SetupError):
        ai_setup.change(app, ENTRY)
    assert home[i].read_text(encoding="utf-8") == bad
    assert ai_setup.status()[i]["problem"]


def test_a_missing_app_says_so(monkeypatch, tmp_path):
    monkeypatch.setattr(ai_setup, "claude_folders", lambda: [])
    with pytest.raises(ai_setup.SetupError, match="couldn’t find"):
        ai_setup.change("claude", ENTRY)


def test_the_ai_is_refused_until_connected(home):
    assert client.get("/api/ai/overview").status_code == 403
    ai_setup.change("codex", ENTRY)
    assert client.get("/api/ai/overview").status_code == 200


def test_ai_rules_have_every_setting_the_engine_needs(monkeypatch):
    from trading_lab import backtest
    sent = []
    monkeypatch.setattr(ai_link, "ask", lambda m, p, body=None: sent.append(body) or {})
    for s in backtest.SIGNALS:
        ai_link.run_test("n", s, universe="codes", codes="BHP, CBA", stop_loss_percent=10)
        assert backtest.normalise(sent[-1]["rule"])["signal"] == s


# ---------- updates ----------

FILE = b"new version"


def release(tag="v99.0.0", digest=None, url=None, name="Lab.bin"):
    return {"tag_name": tag, "body": "Notes", "assets": [{"name": name, "digest": digest or "sha256:" + hashlib.sha256(FILE).hexdigest(),
            "browser_download_url": url or f"https://github.com/{updates.REPO}/releases/download/{tag}/Lab.bin"}]}


@pytest.fixture
def platform(monkeypatch):
    monkeypatch.setitem(updates.FILES, sys.platform, "Lab.bin")


def test_only_newer_complete_releases_count(platform):
    r = updates.read_release(release())
    assert r["version"] == "99.0.0" and r["url"]
    assert updates.read_release(release("v0.0.1")) is None
    assert updates.read_release(release("latest")) is None
    assert updates.read_release({**release(), "prerelease": True}) is None
    assert updates.read_release(release(url="https://evil.example/Lab.bin"))["url"] is None
    assert updates.read_release(release(digest="none"))["url"] is None


@pytest.mark.parametrize("sent,ok", [(FILE, True), (b"changed", False)])
def test_the_download_must_match(platform, monkeypatch, tmp_path, sent, ok):
    monkeypatch.setenv("LAB_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(httpx, "stream", lambda m, u, **k: httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=sent))).stream(m, u))
    got = updates.read_release(release())
    if ok:
        assert updates.fetch(got).read_bytes() == FILE
    else:
        with pytest.raises(updates.UpdateError, match="match"):
            updates.fetch(got)
        assert not list((tmp_path / "updates").iterdir())


def test_no_github_is_not_an_error(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda *a, **k: httpx.Response(404, json={}))
    r = client.get("/api/update?force=true").json()
    assert r["latest"] is None and r["checked"] is False and r["can_install"] is False
    assert client.post("/api/update/install").status_code == 400


# ---------- updates while the repository is private ----------

GOOD = "ghs_123_" + "a" * 400 + ".b-c.d_e"   # the longest kind GitHub makes, with dots and dashes


@pytest.fixture
def private(platform, monkeypatch, tmp_path):
    """GitHub as it answers for a private repository."""
    monkeypatch.setenv("LAB_DATA_DIR", str(tmp_path))
    database.close()
    monkeypatch.setitem(updates._cache, "value", None)
    d = release()
    d["assets"][0]["url"] = updates.ASSETS + "7"

    def get(url, headers=None, **k):
        sent = headers.get("Authorization")
        return httpx.Response(404 if not sent else 200 if sent == f"Bearer {GOOD}" else 401, json=d)
    monkeypatch.setattr(httpx, "get", get)
    yield d
    database.close()
    updates._cache["value"] = None


def test_a_key_shows_private_updates(private):
    r = client.get("/api/update?force=true").json()
    assert r["needs_key"] and r["latest"] is None
    assert client.post("/api/update/key", headers={"X-Update-Key": "github_pat_" + "b" * 40}).status_code == 400
    assert client.post("/api/update/key", headers={"X-Update-Key": "nonsense"}).status_code == 400
    assert updates.saved_key() is None
    assert client.post("/api/update/key", headers={"X-Update-Key": GOOD}).status_code == 200
    r = client.get("/api/update").json()
    assert r["latest"]["version"] == "99.0.0" and not r["needs_key"]
    assert GOOD not in str(r)


def test_the_key_goes_to_github_but_not_to_its_file_store(private, monkeypatch):
    updates.save_key(GOOD)
    seen = []

    def web(r):
        seen.append((r.url.host, r.headers.get("authorization")))
        return httpx.Response(302, headers={"Location": "https://files.example/x"}) if r.url.host == "api.github.com" else httpx.Response(200, content=FILE)
    monkeypatch.setattr(httpx, "stream", lambda m, u, follow_redirects, **k: httpx.Client(transport=httpx.MockTransport(web), follow_redirects=follow_redirects).stream(m, u, headers=k["headers"]))
    assert updates.fetch(updates.read_release(private)).read_bytes() == FILE
    assert seen == [("api.github.com", f"Bearer {GOOD}"), ("files.example", None)]
