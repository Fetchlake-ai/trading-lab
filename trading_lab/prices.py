"""Real prices from EODHD, using the person's own key.

Browsers can't call EODHD directly, so this small local server passes the request on.
The key arrives in a header, is used for that request, and is never stored or logged here.
Prices are unadjusted opens and closes in whole cents. 'XJO' is the S&P/ASX 200 index.
"""
import logging
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

# httpx logs every request URL at INFO. EODHD URLs carry the key, so keep httpx quiet.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

SYD = ZoneInfo("Australia/Sydney")
CODE_RE = re.compile(r"^[A-Z0-9]{2,6}$")
INDICES = {"XJO": "AXJO.INDX"}
MAX_CODES = 60
FREE_DAILY_LIMIT = 20  # EODHD's free plan: 20 requests a day and 1 year of history


class BadKey(Exception):
    pass


def clean_codes(raw: str) -> list[str]:
    codes = [c.strip().upper() for c in raw.split(",") if c.strip()]
    if not codes or len(codes) > MAX_CODES or not all(CODE_RE.fullmatch(c) for c in codes):
        raise ValueError(f"Give 1 to {MAX_CODES} ASX codes, like BHP,CBA.")
    return list(dict.fromkeys(codes))


def since_param(raw: str | None) -> date:
    if not raw:
        return datetime.now(SYD).date() - timedelta(days=400)
    d = date.fromisoformat(raw)
    if d < date(2000, 1, 1):
        raise ValueError("Prices go back to 2000 at most.")
    return d


def ticker(code: str) -> str:
    return INDICES.get(code, f"{code}.AU")


def cents(x) -> int:
    return int(round(float(x) * 100))


def from_eodhd(key: str, codes: list[str], since: date) -> tuple[dict, list[str]]:
    """Returns (prices by code, codes with no prices). One EODHD request per code."""
    out, missing = {}, []
    with httpx.Client(timeout=20) as client:
        for c in codes:
            try:
                r = client.get(f"https://eodhd.com/api/eod/{ticker(c)}",
                               params={"api_token": key, "fmt": "json", "from": since.isoformat()})
            except httpx.HTTPError:
                missing.append(c)  # never pass the error on: its text includes the URL, and so the key
                continue
            if r.status_code in (401, 403) or r.text.strip().startswith("Unauthenticated"):
                raise BadKey()
            if r.status_code != 200:
                missing.append(c)
                continue
            rows = [[d["date"], cents(d["open"]), cents(d["close"])] for d in r.json()
                    if d.get("open") and d.get("close") and (d.get("volume") or c in INDICES)]
            if rows:
                out[c] = rows
            else:
                missing.append(c)
    return out, missing


def check_key(key: str) -> dict | None:
    """{"ok": is the key accepted, "plan": "free" or "paid"}. None = EODHD couldn't be reached.

    Only the plan is read from the reply: EODHD also sends the person's name and email, which we ignore.
    """
    try:
        r = httpx.get("https://eodhd.com/api/user", params={"api_token": key, "fmt": "json"}, timeout=15)
    except httpx.HTTPError:
        return None
    if r.status_code in (401, 403) or r.text.strip().startswith("Unauthenticated"):
        return {"ok": False, "plan": None}
    if r.status_code != 200:
        return None
    try:
        limit = int(r.json().get("dailyRateLimit") or 0)
    except (ValueError, TypeError, AttributeError):
        return None
    return {"ok": True, "plan": "free" if limit <= FREE_DAILY_LIMIT else "paid"}
