"""Start the Lab on this computer and open it in the browser: python -m trading_lab"""
import os
import socket
import subprocess
import sys
import threading
import webbrowser

import httpx
import uvicorn

from trading_lab import updates
from trading_lab.server import app


def complain(text: str):
    """Show a problem even when the Lab was opened from an icon, with no terminal to print in."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, "Fetchlake Trading Lab", 0x30)
    elif sys.platform == "darwin" and getattr(sys, "frozen", False):
        subprocess.run(["osascript", "-e", f'display alert "Fetchlake Trading Lab" message "{text}"'], check=False)
    raise SystemExit(text)


def main():
    if sys.stdout is None:   # opened from an icon on Windows: there's nowhere to print
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")
    port = int(os.environ.get("PORT", "7200"))
    address = f"http://localhost:{port}"
    show = (lambda: None) if os.environ.get("LAB_NO_BROWSER") else (lambda: webbrowser.open(address))
    try:
        running = httpx.get(f"{address}/api/health", timeout=2).json().get("app") == "fetchlake-trading-lab"
    except (httpx.HTTPError, ValueError, AttributeError):
        running = False
    if running:   # opened twice: just show the one that's already going
        show()
        return
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) == 0:
            complain(f"Another program is using port {port}. Close it, or set PORT to another number.")
    updates.tidy_up()
    with socket.socket() as s:   # Windows sometimes reserves ports for itself, or security software blocks them
        if sys.platform != "win32":   # elsewhere, a port that was in use a moment ago is fine
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
        except OSError as e:
            complain(f"Windows or your security software won't let the Lab use port {port} on this computer ({e.strerror}).")
    print(f"Fetchlake Trading Lab is running at {address}\nTo stop it, choose Close the Lab on the Your data page.", flush=True)
    threading.Timer(1.5, show).start()
    # 127.0.0.1 = only this computer can reach it. There is no login, so don't put it on the internet.
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
