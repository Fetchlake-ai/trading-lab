"""Finds new versions on GitHub and installs them when the person asks.

Nothing is installed without a click. The download must match the checksum GitHub publishes for it.
"""
import hashlib
import os
import plistlib
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

from . import __version__, database

REPO = "Fetchlake-ai/trading-lab"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSETS = f"https://api.github.com/repos/{REPO}/releases/assets/"
KEY = "update_key"   # setting: a read-only GitHub key, needed only while the repository is private
FILES = {"win32": "Fetchlake-Trading-Lab-Setup.exe", "darwin": "Fetchlake-Trading-Lab.dmg"}
CHECK_EVERY = 6 * 3600
MAX_BYTES = 500_000_000

_cache = {"at": 0.0, "value": None}
_lock = threading.Lock()


class UpdateError(Exception):
    pass


def version(text: str) -> tuple[int, ...] | None:
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(x) for x in m.groups()) if m else None


def packed() -> bool:
    return bool(getattr(sys, "frozen", False)) and sys.platform in FILES


def saved_key() -> str | None:
    return database.get_setting(database.connect(), KEY)


def _headers(key: str | None, accept: str) -> dict:
    return {"User-Agent": "trading-lab", "Accept": accept, **({"Authorization": f"Bearer {key}"} if key else {})}


def _ask(key: str | None) -> httpx.Response:
    return httpx.get(LATEST, timeout=8, headers=_headers(key, "application/vnd.github+json"))


def save_key(key: str):
    """Keep the key only if GitHub shows us the releases with it. An empty key removes the saved one."""
    con = database.connect()
    if key:
        if not re.fullmatch(r"[A-Za-z0-9_.\-]{20,2000}", key):   # GitHub's formats change, so this only catches a wrong paste
            raise UpdateError("That doesn’t look like a GitHub key. Copy it again from GitHub.")
        try:
            status = _ask(key).status_code
        except httpx.HTTPError:
            raise UpdateError("The Lab couldn’t reach GitHub. Check your internet connection and try again.") from None
        if status == 401:
            raise UpdateError("GitHub didn’t accept that key. Copy it again, or make a new one.")
        if status != 200:
            raise UpdateError("GitHub accepted that key, but it can’t see the Lab’s updates. Check it has read-only Contents access to trading-lab.")
        database.set_setting(con, KEY, key)
    else:
        con.execute("DELETE FROM settings WHERE key = ?", [KEY])
    with _lock:
        _cache["value"] = None


def read_release(d: dict) -> dict | None:
    """The parts of GitHub's reply we use, or None if it isn't newer or isn't complete."""
    new = version(d.get("tag_name", ""))
    if not new or new <= version(__version__) or d.get("draft") or d.get("prerelease"):
        return None
    out = {"version": ".".join(map(str, new)), "notes": (d.get("body") or "")[:3000], "url": None, "api_url": None, "sha256": None}
    for a in d.get("assets", []):
        digest = a.get("digest") or ""
        url = a.get("browser_download_url") or ""
        if a.get("name") == FILES.get(sys.platform) and digest.startswith("sha256:") and url.startswith(f"https://github.com/{REPO}/releases/download/"):
            api = a.get("url") or ""
            out.update(url=url, api_url=api if api.startswith(ASSETS) else None, sha256=digest[7:].lower())
    return out


def check(force: bool = False) -> dict:
    """{'current', 'latest' or None, 'checked': could GitHub be reached, 'needs_key': are updates private, 'can_install'}"""
    with _lock:
        if force or _cache["value"] is None or time.time() - _cache["at"] > CHECK_EVERY:
            latest, ok, private = None, False, False
            try:
                key = saved_key()
                r = _ask(key)
                if key and r.status_code in (401, 404):   # the key has expired; the repository may be public by now
                    r = _ask(None)
                private = r.status_code == 404
                if r.status_code == 200:
                    latest, ok = read_release(r.json()), True
            except (httpx.HTTPError, ValueError):
                pass
            _cache.update(at=time.time(), value={"latest": latest, "checked": ok, "needs_key": private})
        v = _cache["value"]
    return {"current": __version__, **v, "can_install": bool(packed() and v["latest"] and v["latest"]["url"])}


def fetch(release: dict) -> Path:
    to = database.folder() / "updates"
    to.mkdir(parents=True, exist_ok=True)
    path, part = to / FILES[sys.platform], to / "download.part"
    sha, size = hashlib.sha256(), 0
    try:
        key = saved_key() if release.get("api_url") else None
        # With a key, GitHub only sends the file from its API address. httpx drops the key when GitHub redirects to its file store.
        with httpx.stream("GET", release["api_url"] if key else release["url"], timeout=60, follow_redirects=True, headers=_headers(key, "application/octet-stream")) as r:
            r.raise_for_status()
            with part.open("wb") as f:
                for block in r.iter_bytes(1 << 20):
                    size += len(block)
                    if size > MAX_BYTES:
                        raise UpdateError("The update is much bigger than expected, so it wasn’t installed.")
                    sha.update(block)
                    f.write(block)
    except httpx.HTTPError:
        raise UpdateError("The download didn’t finish. Check your internet connection and try again.") from None
    if sha.hexdigest() != release["sha256"]:
        part.unlink(missing_ok=True)
        raise UpdateError("The download didn’t match the published version, so it wasn’t installed.")
    part.replace(path)
    return path


def install(path: Path) -> str:
    """Start the update. Returns 'restarting' (the caller must now close the Lab) or 'opened'."""
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        subprocess.Popen([str(path), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/UPDATE=yes"], creationflags=flags, close_fds=True)
        return "restarting"
    app = mac_app()
    if not app or not os.access(app.parent, os.W_OK):
        subprocess.Popen(["open", str(path)])
        return "opened"
    new = unpack_mac(path, app)
    # Waits for this copy to close, swaps the two apps, and puts the old one back if the swap fails.
    script = ('for i in $(seq 1 120); do kill -0 "$1" 2>/dev/null || break; sleep 0.5; done\n'
              'mv "$2" "$4" || exit 1\n'
              'mv "$3" "$2" || mv "$4" "$2"\n'
              'open "$2"\n')
    old = database.folder() / "updates" / f"old-{int(time.time())}.app"
    subprocess.Popen(["/bin/sh", "-c", script, "sh", str(os.getpid()), str(app), str(new), str(old)], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return "restarting"


def mac_app() -> Path | None:
    """The .app this is running from, unless it's still in the disk image or macOS has moved it somewhere temporary."""
    app = Path(sys.executable).parents[2]
    if app.suffix != ".app" or str(app).startswith("/Volumes/") or "/AppTranslocation/" in str(app):
        return None
    return app


def unpack_mac(image: Path, app: Path) -> Path:
    try:
        out = subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-plist", str(image)], check=True, capture_output=True).stdout
        mount = next(e["mount-point"] for e in plistlib.loads(out)["system-entities"] if e.get("mount-point"))
        try:
            source = next(Path(mount).glob("*.app"))
            new = app.parent / f".{app.stem}-new-{int(time.time())}.app"
            subprocess.run(["ditto", str(source), str(new)], check=True)
        finally:
            subprocess.run(["hdiutil", "detach", mount, "-force"], check=False, capture_output=True)
    except (subprocess.CalledProcessError, StopIteration, OSError):
        raise UpdateError("The update couldn’t be unpacked. Your current version hasn’t changed.") from None
    return new


def tidy_up():
    """Remove what an earlier update left in the Lab's own updates folder."""
    shutil.rmtree(database.folder() / "updates", ignore_errors=True)
