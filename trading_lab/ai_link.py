"""The link between the Lab and Claude Desktop, Codex or ChatGPT desktop (an MCP server).

The AI app starts this program, which asks the Lab running on this computer. The AI can read results and
run tests on the practice years. It can't see the EODHD APIs key or daily prices, place practice orders,
or run the final check: those stay with the person.
"""
import os
from typing import Literal

import httpx
from mcp.server import MCPServer

from trading_lab import __version__

BASE = f"http://localhost:{os.environ.get('PORT', '7200')}/api/ai"
RULES = """This connects to the user's own Fetchlake Trading Lab, a research tool for testing share-trading ideas on past ASX prices with pretend money.

Follow these rules:
- Help the user turn their own idea into a clear test and understand the result. Never recommend buying, selling or holding any share, and never give personal financial advice. If asked, say this is a research tool and suggest a licensed adviser.
- Before running a test, say the rule back in plain words and check it is what the user means.
- Report numbers exactly as the Lab gives them. Never estimate or invent a result.
- Always compare with the index fund, and mention the warnings that come with a result.
- Trying many versions makes a lucky result more likely. Say so if the user keeps adjusting an idea.
- Past performance is not a reliable indicator of future performance.
- The final check on 2023 to now is run by the user in the Lab, once, when they have finished changing the idea.
- Results come from EODHD APIs data on a personal plan: they are for the user only, not for publishing."""

server = MCPServer(name="Fetchlake Trading Lab", instructions=RULES, version=__version__, log_level="ERROR")


def ask(method: str, path: str, body: dict | None = None) -> dict:
    try:
        r = httpx.request(method, BASE + path, json=body, headers={"X-Lab": "1"}, timeout=170)
        data = r.json()
    except (httpx.HTTPError, ValueError):
        return {"problem": "The Trading Lab isn't open. Ask the user to open it on this computer, then try again."}
    return data if r.is_success else {"problem": data.get("detail") if isinstance(data.get("detail"), str) else "The Lab couldn't use those settings."}


@server.tool()
def lab_overview() -> dict:
    """Start here. Whether the price history is ready, the user's saved tests, how many ideas they have tried, and the suggested tests."""
    return ask("GET", "/overview")


@server.tool()
def read_test(test_id: int) -> dict:
    """One saved test: its rule, result, index fund comparison, and warnings."""
    return ask("GET", f"/tests/{int(test_id)}")


@server.tool()
def run_test(
    name: str,
    signal: Literal["random", "dip", "momentum", "high", "risers", "fallers", "volume"],
    universe: Literal["liquid", "top200", "all", "codes"] = "top200",
    codes: str = "",
    check_for_buys_every: Literal["week", "month", "quarter"] = "month",
    sell_after: int = 3,
    sell_after_unit: Literal["days", "months"] = "months",
    hold_up_to: int = 10,
    starting_money: float = 10000,
    dip_percent: float = 10,
    sell_when_recovered: bool = False,
    measured_over: Literal["week", "month", "3 months", "6 months"] = "month",
    volume_times_normal: float = 3,
    stop_loss_percent: float | None = None,
) -> dict:
    """Run a rule on the practice years, 2005 to 2022, and save it in the Lab. Confirm the rule with the user first.

    signal: what to buy. random = any share; dip = fallen dip_percent from its 60-day high; momentum = biggest risers over
    6 months, skipping the latest month; high = at a one-year high; risers or fallers = biggest moves over measured_over;
    volume = trading volume_times_normal times its normal amount.
    universe: liquid = trades at least $1 million a day; top200 = 200 most-traded; codes = only the ASX codes listed in codes.
    sell_after_unit "days" means trading days. sell_when_recovered only applies to dip.
    """
    return ask("POST", "/run", {"name": name, "rule": {
        "signal": signal, "universe": universe, "codes": codes, "freq": check_for_buys_every, "hold_n": sell_after, "hold_unit": sell_after_unit,
        "top_n": hold_up_to, "cash": starting_money, "dip_pct": dip_percent, "recover_on": sell_when_recovered and signal == "dip", "look": measured_over,
        "volx": volume_times_normal, "stop_on": stop_loss_percent is not None, "stop_pct": stop_loss_percent if stop_loss_percent is not None else 15}})


@server.tool()
def practice_account() -> dict:
    """Read the user's pretend-money account: value, holdings, waiting orders and recent trades. You can't place orders."""
    return ask("GET", "/practice")


def main():
    server.run("stdio")


if __name__ == "__main__":
    main()
