"""The Lab's small local server: it serves the pages and passes price requests to EODHD APIs."""
import re
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import prices

app = FastAPI(title="Fetchlake Trading Lab", docs_url=None, redoc_url=None, openapi_url=None)
# Only answer to this computer's own address, so other websites can't trick a browser into using the Lab.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


def _key(raw: str | None) -> str:
    k = (raw or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{8,100}", k):
        raise HTTPException(400, "That doesn’t look like an EODHD APIs key. Copy it again from your EODHD APIs dashboard.")
    return k


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/prices/eodhd")
def prices_eodhd(codes: str, since: str | None = Query(None, alias="from"), x_eodhd_key: str | None = Header(None)):
    key = _key(x_eodhd_key)
    try:
        cs, d = prices.clean_codes(codes), prices.since_param(since)
    except ValueError as e:
        raise HTTPException(400, str(e))
    try:
        out, missing = prices.from_eodhd(key, cs, d)
    except prices.BadKey:
        raise HTTPException(400, "EODHD APIs didn’t accept your key. Check it in Connect your data.")
    return {"prices": out, "missing": missing, "message": None}


@app.post("/api/eodhd/check")
def eodhd_check(x_eodhd_key: str | None = Header(None)):
    result = prices.check_key(_key(x_eodhd_key))
    if result is None:
        raise HTTPException(502, "Couldn’t reach EODHD APIs just now. Try again in a minute.")
    return result


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
