"""Talks to EODHD APIs with the person's own key. The key travels in the web address, so addresses are
never logged or put in error messages."""
import logging
import threading
import time
from datetime import date

import httpx

# httpx logs every request address at INFO, and those carry the key.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

BASE = "https://eodhd.com/api"
PER_SECOND = 10          # EODHD allows 1,000 a minute; this stays well under
RETRY_WAITS = (1, 3, 8)  # seconds


class EodhdError(Exception):
    """One request failed. Safe to show: never contains the key."""


class KeyRefused(EodhdError):
    pass


class DailyLimit(EodhdError):
    pass


class Client:
    def __init__(self, key: str, per_second: float = PER_SECOND):
        self._key = key
        self._gap = 1.0 / per_second
        self._lock = threading.Lock()
        self._next = 0.0
        self._http = httpx.Client(timeout=60)

    def close(self):
        self._http.close()

    def _wait_turn(self):
        with self._lock:
            now = time.monotonic()
            wait = self._next - now
            self._next = max(now, self._next) + self._gap
        if wait > 0:
            time.sleep(wait)

    def get(self, path: str, **params):
        """The reply as Python data, or None if EODHD has nothing under that name."""
        problem = ""
        for pause in (*RETRY_WAITS, None):
            self._wait_turn()
            try:
                r = self._http.get(f"{BASE}/{path}", params={"api_token": self._key, "fmt": "json", **params})
            except httpx.HTTPError:
                problem = "couldn’t reach EODHD APIs"
            else:
                if r.status_code == 200:
                    try:
                        return r.json()
                    except ValueError:
                        problem = "EODHD APIs sent something unreadable"
                elif r.status_code == 404:
                    return None
                elif r.status_code == 402:
                    raise DailyLimit("You’ve used today’s EODHD APIs requests. Carry on tomorrow: your progress is saved.")
                elif r.status_code in (401, 403):
                    raise KeyRefused("EODHD APIs refused this request. Check your key, and that your plan is EOD Historical Data: All World.")
                else:
                    problem = f"EODHD APIs replied with error {r.status_code}"
            if pause is not None:
                time.sleep(pause)
        raise EodhdError(problem)

    def symbols(self, delisted: bool) -> list[dict]:
        return self.get("exchange-symbol-list/AU", **({"delisted": 1} if delisted else {})) or []

    def history(self, ticker: str) -> dict:
        return {"eod": self.get(f"eod/{ticker}") or [], "div": self.get(f"div/{ticker}") or [],
                "splits": self.get(f"splits/{ticker}") or []}

    def whole_market(self, day: date, kind: str | None = None) -> list[dict]:
        """Every ASX share for one day (kind: None = prices, 'splits', 'dividends'). Counts as 100 requests."""
        return self.get("eod-bulk-last-day/AU", date=day.isoformat(), **({"type": kind} if kind else {})) or []
