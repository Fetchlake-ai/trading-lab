"""Used by the Installers workflow. Installs a pretend OLD version, updates it from inside the app, and checks the new one opens.

python packaging/update_test.py make   -> ../old: a copy of the code that thinks it's 0.0.1 and looks for updates on this computer
python packaging/update_test.py run OLD_APP NEW_INSTALLER
"""
import hashlib
import http.server
import json
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT, OLD = Path(__file__).parents[1], Path(__file__).parents[2] / "old"
sys.path.insert(0, str(ROOT))


def make(real=False):
    shutil.copytree(ROOT, OLD, ignore=shutil.ignore_patterns(".git", "build", "dist", "image", ".venv"))
    (OLD / "trading_lab/__init__.py").write_text('__version__ = "0.0.1"\n')
    if real:   # looks for updates on the real GitHub (release_check.py)
        return
    f = OLD / "trading_lab/updates.py"
    f.write_text(f.read_text(encoding="utf-8").replace("https://api.github.com/", "http://localhost:8123/").replace("https://github.com/", "http://localhost:8123/"), encoding="utf-8")


def call(path, method="GET", timeout=5):
    r = urllib.request.Request("http://localhost:7200" + path, method=method, headers={"X-Lab": "1"})
    return json.loads(urllib.request.urlopen(r, timeout=timeout).read())


def wait_for(version, seconds):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if call("/api/health")["version"] == version:
                return
        except OSError:
            pass
        time.sleep(1)
    sys.exit(f"Version {version} didn't open.")


def run(app: Path, new: Path):
    from trading_lab import __version__
    from trading_lab.updates import REPO
    tag, body = f"v{__version__}", new.read_bytes()
    url = f"http://localhost:8123/{REPO}/releases/download/{tag}/{new.name}"
    reply = json.dumps({"tag_name": tag, "body": "Test", "assets": [{"name": new.name, "browser_download_url": url,
                        "digest": "sha256:" + hashlib.sha256(body).hexdigest()}]}).encode()

    class Web(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            out = reply if self.path.endswith("/latest") else body
            self.send_response(200); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)

    threading.Thread(target=http.server.HTTPServer(("127.0.0.1", 8123), Web).serve_forever, daemon=True).start()
    subprocess.Popen([str(app)])
    wait_for("0.0.1", 60)
    # Claude keeps this program running, so the update has to cope with it being open.
    link = subprocess.Popen([str(app.with_name("lab-ai-link" + app.suffix))], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
    time.sleep(5)
    assert link.poll() is None, "The AI link stopped by itself."
    found = call("/api/update")
    assert found["can_install"], found
    print(call("/api/update/install", "POST", 120), flush=True)
    wait_for(__version__, 150)
    link.kill()
    call("/api/quit", "POST")
    time.sleep(5)
    print(f"Updated from 0.0.1 to {__version__}, and it opened again.")


if __name__ == "__main__":
    make("real" in sys.argv) if sys.argv[1] == "make" else run(Path(sys.argv[2]), Path(sys.argv[3]))
