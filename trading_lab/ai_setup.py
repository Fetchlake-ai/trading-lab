"""Adds the Lab to the settings of Claude Desktop, or of Codex and the ChatGPT desktop app, and removes it again.

Only our own entry is ever added, changed or removed. A copy of the file is kept beside it first,
and a file we can't read is left alone.
"""
import json
import os
import shutil
import sys
import tomllib
from pathlib import Path

NAME = "fetchlake-trading-lab"
START, END = "# >>> Fetchlake Trading Lab >>>", "# <<< Fetchlake Trading Lab <<<"
APPS = {"claude": "Claude Desktop", "codex": "Codex and ChatGPT desktop"}


class SetupError(Exception):
    pass


def command() -> dict:
    """How Claude or Codex should start the link (ai_link.py)."""
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable)
        if sys.platform == "darwin" and (str(exe).startswith("/Volumes/") or "/AppTranslocation/" in str(exe)):
            raise SetupError("First drag the Trading Lab into your Applications folder and open it from there.")
        return {"command": str(exe.with_name("lab-ai-link" + exe.suffix)), "args": []}
    return {"command": sys.executable, "args": ["-m", "trading_lab.ai_link"], "env": {"PYTHONPATH": str(Path(__file__).parents[1])}}


def claude_folders() -> list[Path]:
    home = Path.home()
    if sys.platform == "win32":
        out = [Path(os.environ.get("APPDATA", home / "AppData/Roaming")) / "Claude"]
        # The Microsoft Store kind of install keeps its settings in a different place.
        packages = Path(os.environ.get("LOCALAPPDATA", home / "AppData/Local")) / "Packages"
        out += [p / "LocalCache/Roaming/Claude" for p in packages.glob("Claude_*")]
    elif sys.platform == "darwin":
        out = [home / "Library/Application Support/Claude"]
    else:
        out = [home / ".config/Claude"]
    return [p for p in out if p.is_dir()]


def files(app: str) -> list[Path]:
    if app == "claude":
        return [d / "claude_desktop_config.json" for d in claude_folders()]
    folder = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    return [folder / "config.toml"] if folder.is_dir() else []


def read(path: Path) -> tuple[str, dict]:
    try:
        text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
        data = (json.loads(text) if path.suffix == ".json" else tomllib.loads(text)) if text.strip() else {}
        servers = data.get("mcpServers" if path.suffix == ".json" else "mcp_servers", {})
        if not isinstance(data, dict) or not isinstance(servers, dict):
            raise ValueError
    except (ValueError, OSError, AttributeError):
        raise SetupError(f"The Lab couldn’t read this settings file, so it left it alone: {path}") from None
    return text, data


def write(path: Path, text: str):
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + ".before-trading-lab"))
    part = path.with_name(path.name + ".trading-lab-part")
    part.write_text(text, encoding="utf-8")
    if path.exists():
        shutil.copymode(path, part)
    part.replace(path)


def without_block(text: str) -> str:
    if START not in text or END not in text:
        return text
    before, rest = text.split(START, 1)
    return before.rstrip("\n") + "\n" * bool(before.strip()) + rest.split(END, 1)[1].lstrip("\n")


def toml_block(entry: dict) -> str:
    q = json.dumps   # a JSON string is also a valid TOML string
    lines = [START, f"[mcp_servers.{NAME}]", f"command = {q(entry['command'])}", f"args = {q(entry['args'])}", "tool_timeout_sec = 180"]
    if entry.get("env"):
        lines += [f"[mcp_servers.{NAME}.env]"] + [f"{k} = {q(v)}" for k, v in entry["env"].items()]
    return "\n".join(lines + [END]) + "\n"


def change(app: str, entry: dict | None):
    """entry: add ours. None: remove ours."""
    found = files(app)
    if entry and not found:
        raise SetupError(f"The Lab couldn’t find {APPS[app]} on this computer. Install it, open it once, then try again.")
    plans = []
    for path in found:   # work every file out first, so a bad one stops us before anything changes
        text, data = read(path)
        if app == "claude":
            servers = data.get("mcpServers", {})
            if entry:
                data["mcpServers"] = {**servers, NAME: entry}
            elif NAME in servers:
                del servers[NAME]
            else:
                continue
            new = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        else:
            base = without_block(text)
            others = tomllib.loads(base)
            if NAME in others.get("mcp_servers", {}):
                raise SetupError(f"{path} already has its own “{NAME}” entry. Remove that first.")
            new = (base.rstrip("\n") + "\n\n" if base.strip() else "") + toml_block(entry) if entry else base
            after = tomllib.loads(new)
            after.get("mcp_servers", {}).pop(NAME, None)
            if not after.get("mcp_servers"):
                after.pop("mcp_servers", None)
            if not others.get("mcp_servers"):
                others.pop("mcp_servers", None)
            if after != others:
                raise SetupError(f"The Lab couldn’t safely change {path}, so it left it alone.")
            if new == text:
                continue
        plans.append((path, new))
    for path, new in plans:
        write(path, new)


def status() -> list[dict]:
    out = []
    for app, name in APPS.items():
        row = {"key": app, "name": name, "found": bool(files(app)), "connected": False, "problem": None}
        try:
            row["connected"] = any(NAME in read(p)[1].get("mcpServers" if app == "claude" else "mcp_servers", {}) for p in files(app))
        except SetupError as e:
            row["problem"] = str(e)
        out.append(row)
    return out
