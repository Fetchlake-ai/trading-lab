"""Both programs in the pack start here: the Lab itself, and lab-ai-link, which Claude or Codex starts."""
import os
import sys
import time
import traceback
from pathlib import Path


def lab():
    # Opened from an icon there's no window to print in, so keep a log and show a message if it fails.
    log = None
    try:
        from trading_lab import __version__, database
        database.folder().mkdir(parents=True, exist_ok=True)
        log = database.folder() / "lab-log.txt"
        out = open(log, "w", encoding="utf-8", buffering=1)   # a new log each time it's opened
        if sys.stdout is None or sys.stderr is None:
            sys.stdout = sys.stderr = out
        print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} Trading Lab {__version__} starting on {sys.platform}", file=out)
        from trading_lab.__main__ import main
        main()
        print("Closed normally.", file=out)
    except BaseException as e:  # noqa: BLE001  including SystemExit, which is how the web server reports a failure
        if isinstance(e, SystemExit) and not e.code:
            return
        details = traceback.format_exc()
        if log:
            with open(log, "a", encoding="utf-8") as f:
                f.write(details)
        if not isinstance(e, SystemExit) or isinstance(e.code, int):   # a text code has already been shown
            show(f"The Trading Lab couldn't start.\n\n{details.strip().splitlines()[-1][:300]}\n\nDetails are in:\n{log}")
        raise SystemExit(1)


def show(text: str):
    if os.environ.get("LAB_NO_BROWSER"):   # automatic checks: nobody is there to close a message
        return
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, "Fetchlake Trading Lab", 0x10)
    elif sys.platform == "darwin":
        import subprocess
        subprocess.run(["osascript", "-e", "on run a", "-e", 'display alert "Fetchlake Trading Lab" message (item 1 of a)', "-e", "end run", text], check=False)


if Path(sys.executable).stem == "lab-ai-link":
    from trading_lab.ai_link import main as link
    link()
else:
    lab()
