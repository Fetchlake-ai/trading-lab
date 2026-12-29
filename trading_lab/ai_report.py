"""Uses the person's own OpenAI or Claude API key to turn an idea into a rule, and to write a report on a test.

- The key arrives with each request and is never saved or logged here.
- The AI only gets the text someone typed, or the figures build_facts() picks out. It never gets daily prices.
- Tests are always run by backtest.py. The AI doesn't calculate results, and strange_numbers() checks the ones it writes.
"""
import json
import re
from typing import Literal

import anthropic
import openai
from pydantic import BaseModel, ValidationError

from . import backtest

MODELS = {"claude": "claude-opus-5-6", "openai": "gpt-6.2-sol"}
COMPANY = {"claude": "Anthropic", "openai": "OpenAI"}
URLS = {"claude": "https://api.anthropic.com", "openai": "https://api.openai.com/v1"}   # fixed, so the key can't go anywhere else


class AiError(Exception):
    """A problem to show to the person, in plain words."""


# ---------- what the AI sends back ----------

class Rule(BaseModel):
    universe: Literal["liquid", "top200", "all", "codes"]
    codes: str
    signal: Literal["random", "dip", "momentum", "high", "risers", "fallers", "volume"]
    look: Literal["week", "month", "3 months", "6 months"]
    volx: float
    dip_pct: float
    recover_on: bool
    freq: Literal["week", "month", "quarter"]
    hold_n: int
    hold_unit: Literal["days", "months"]
    stop_on: bool
    stop_pct: float
    top_n: int
    cash: float


class Draft(BaseModel):
    can_test: bool
    reason: str
    name: str
    rule: Rule
    assumed: list[str]
    left_out: list[str]


class Report(BaseModel):
    summary: str
    hypothesis_check: str
    against_index_fund: str
    how_it_got_there: str
    could_be_luck: str
    be_careful: list[str]
    try_next: list[str]


SETTINGS = """The Lab can only test rules made from these settings:
- universe: which shares it can choose from. liquid = trade at least $1 million a day; top200 = the 200 most-traded; all = every ASX share; codes = only the ASX codes in `codes`, separated by commas.
- signal: what to buy. random = any share; dip = fallen at least dip_pct % below the highest close in 60 days; momentum = biggest risers over 6 months, skipping the latest month; high = at the highest price in a year; risers or fallers = biggest moves over `look`; volume = trading at least volx times the normal amount.
- freq: how often it looks for shares to buy.
- hold_n and hold_unit: sell after this long. days = trading days (1 to 1000); months (1 to 60).
- recover_on: for dip only, sell sooner once back at the old high.
- stop_on and stop_pct: sell after a fall of stop_pct % (1 to 90) below the price paid.
- top_n: the most shares held at once (1 to 50), each given an equal part of the money.
- cash: starting money ($1,000 to $10,000,000).
It buys and sells at the next day's opening price. It can't use company accounts, dividends, news, sectors, company size, short selling, borrowing, or any other indicator."""

DRAFT_SYSTEM = """You turn a person's share-trading idea into settings for a backtest in the Fetchlake Trading Lab. The person is a beginner. They will check the settings before anything runs.

""" + SETTINGS + """

Fill in every setting. For ones the person didn't mention, use: universe liquid, codes "", look month, volx 3, dip_pct 10, recover_on false, freq month, hold_n 3, hold_unit months, stop_on false, stop_pct 15, top_n 10, cash 10000.
- can_test: true only if the settings capture the main point of the idea. If what to buy can't be expressed, use false. Never swap in a different idea.
- reason: when can_test is false, say in one or two short sentences what the Lab can't do, and name the closest thing it can test. Otherwise "".
- name: a short name for the test, under 60 characters.
- assumed: each choice you made that affects the test and that the person didn't state, one short sentence each.
- left_out: each part of their idea the settings can't include, one short sentence each.
Write in plain Australian English, as "you", without setting names. Don't say whether the idea is good, predict a result or give financial advice. If the text isn't a trading idea, set can_test to false."""

REPORT_SYSTEM = """You write a short report on one backtest from the Fetchlake Trading Lab, for a beginner. You are given the rule and the figures as JSON.

""" + SETTINGS + """

Sections:
- summary: 2 or 3 sentences. What the rule did, what the money became, and whether it beat the index fund.
- hypothesis_check: if there is an `experiment`, answer its question as far as the figures allow, and say whether the result fits its hypothesis, doesn't, or can't tell. One test can't prove a hypothesis. If there is no `experiment`, use "".
- against_index_fund: compare return per year, worst fall, and how the years differed. If there are no index fund figures, say so. If there is a `chosen_benchmark`, compare with that as well.
- how_it_got_there: what drove the result, such as a few big trades, certain years, brokerage, or why shares were sold.
- could_be_luck: how much the number of finished trades, the number of ideas tried and the spread across years let anyone conclude.
- be_careful: 2 to 5 short points on what could make the result misleading. Cover every item in `warnings`.
- try_next: 2 or 3 fair ways to check the idea further using only the Lab's settings. Changing settings until the result improves is not a fair check, so don't suggest hunting for better numbers. If the period is practice and the person has finished changing the rule, the final check on 2023 to now is one option.

Rules:
- Use only numbers in the JSON, exactly as given or rounded. Don't work out new ones, such as differences, averages or ratios: `gap` already has the differences. Don't write numbers as words.
- Say only what the figures support. The figures don't explain why the market moved, so don't guess at causes or mention outside events.
- Be even-handed. A result that trails the index fund is a useful finding, so say it plainly. Don't praise the idea.
- Never recommend buying, selling or holding anything, predict future returns or give financial advice.
- Plain Australian English, short sentences, no jargon, no markdown."""


# ---------- talking to the AI ----------

def _friendly(e: Exception, provider: str) -> AiError:
    who, status = COMPANY[provider], getattr(e, "status_code", None)
    if isinstance(e, (anthropic.APITimeoutError, openai.APITimeoutError)):
        return AiError(f"{who} took too long to answer. Try again in a minute.")
    if isinstance(e, (anthropic.APIConnectionError, openai.APIConnectionError)):
        return AiError(f"Couldn’t reach {who}. Check your internet connection and try again.")
    if status == 401:
        return AiError(f"{who} didn’t accept your API key. Check it on the AI setup page.")
    if status == 402 or getattr(e, "code", None) == "insufficient_quota":
        return AiError(f"Your {who} API account has no credit left. Add some on their website, then try again.")
    if status in (403, 404):
        return AiError(f"Your {who} API account can’t use the AI model the Lab needs ({MODELS[provider]}). Check your account’s settings with them.")
    if status == 429:
        return AiError(f"{who} says you’ve reached a limit, or your API account is out of credit. Check your account with them, or try again in a minute.")
    if status == 400:
        return AiError(f"{who} refused the request. Your API account may be out of credit, or have a setting that blocks it. Check your account with them.")
    return AiError(f"{who} is having trouble just now. Try again in a few minutes.")


def _client(provider: str, key: str, timeout: float):
    make = anthropic.Anthropic if provider == "claude" else openai.OpenAI
    return make(api_key=key, base_url=URLS[provider], timeout=timeout, max_retries=1)


def check_key(provider: str, key: str):
    """Listing models is free. A key limited to certain uses may refuse it (403) and still be fine."""
    try:
        _client(provider, key, 20).models.list()
    except (anthropic.PermissionDeniedError, openai.PermissionDeniedError):
        return
    except (anthropic.APIError, openai.APIError) as e:
        raise _friendly(e, provider) from None


def ask(provider: str, key: str, system: str, text: str, shape: type[BaseModel]) -> tuple[BaseModel, str]:
    """One question, answered in the given shape. Also returns the model that answered."""
    client = _client(provider, key, 150)
    unusable = AiError("The AI didn’t give a usable answer. Try again.")
    try:
        if provider == "claude":
            # If a safety check wrongly declines, "default" lets Anthropic answer with another of its models.
            r = client.beta.messages.parse(model=MODELS[provider], max_tokens=16000, system=system, messages=[{"role": "user", "content": text}],
                                           output_config={"effort": "medium"}, output_format=shape,
                                           betas=["server-side-fallback-2026-07-01"], fallbacks="default")
            done, answer = r.stop_reason == "end_turn", r.parsed_output
        else:
            r = client.responses.parse(model=MODELS[provider], max_output_tokens=16000, instructions=system, input=text,
                                       reasoning={"effort": "medium"}, text_format=shape, store=False)
            done, answer = r.status == "completed", r.output_parsed
    except (anthropic.APIError, openai.APIError) as e:
        raise _friendly(e, provider) from None
    except (ValidationError, ValueError):   # the answer was cut off or in the wrong shape
        raise unusable from None
    if not done or answer is None:
        raise unusable
    return answer, r.model


# ---------- an idea in someone's own words ----------

def draft_rule(provider: str, key: str, idea: str) -> dict:
    d, _ = ask(provider, key, DRAFT_SYSTEM, idea, Draft)
    no = {"can_test": False, "reason": d.reason or "The Lab can’t test that idea. Try the questions below instead."}
    if not d.can_test:
        return no
    try:
        rule = backtest.normalise(d.rule.model_dump())   # the same check the form goes through
    except backtest.RuleError as e:
        return {**no, "reason": f"The AI’s version of your idea didn’t fit the Lab’s limits: {e} Try describing it another way."}
    return {"can_test": True, "name": d.name.strip()[:80], "rule": rule, "assumed": d.assumed[:8], "left_out": d.left_out[:8]}


# ---------- a report on a test ----------

def by_year(curve: dict) -> list[dict]:
    """Each calendar year's change, from the month-end points on the chart."""
    ends = {}
    for i, d in enumerate(curve["dates"]):
        ends[d[:4]] = i
    out, before = [], 0
    for year, i in ends.items():
        if i == before:
            continue
        row = {"year": int(year)}
        for name, key in (("test_pct", "strategy"), ("index_fund_pct", "bench")):
            v = curve[key]
            row[name] = round((v[i] / v[before] - 1) * 100, 1) if v and v[before] else None
        out.append(row)
        before = i
    return out


def build_facts(name: str, period: str, rule: dict, r: dict, warnings: list[str], ideas_tried: int, practice: dict | None, experiment: dict | None = None) -> dict:
    """Everything the report may use. `practice` is the same rule's 2005 to 2022 result, when this is the final check."""
    trades = sorted(r["trade_list"], key=lambda t: t["pct"])
    short = lambda ts: [{"code": t["code"], "bought": t["bought"], "sold": t["sold"], "pct": t["pct"]} for t in ts]
    keep = ("start", "end", "years", "cash", "final", "total_pct", "cagr_pct", "worst_fall_pct", "bench_final", "bench_total_pct", "bench_cagr_pct",
            "bench_worst_fall_pct", "buys", "sells", "brokerage", "exits", "win_rate_pct", "avg_held")
    facts = {
        "test_name": name, "period": "final check, 2023 to now" if period == "check" else "practice years, 2005 to 2022",
        "rule": rule, "result": {k: r[k] for k in keep}, "by_year": by_year(r["curve"]), "different_ideas_tried": ideas_tried, "warnings": warnings,
        "trades_shown": f"the latest {len(trades)} of {r['sells']} finished trades" if r["sells"] > len(trades) else "all finished trades",
        "best_trades_shown": short(trades[::-1][:3]), "worst_trades_shown": short(trades[:3]),
    }
    if r["bench_final"] is not None:
        facts["gap"] = {"dollars_ahead_of_index_fund": round(r["final"] - r["bench_final"], 2),
                        "points_a_year_ahead_of_index_fund": round(r["cagr_pct"] - r["bench_cagr_pct"], 2),
                        "years_ahead_of_index_fund": sum(y["test_pct"] > y["index_fund_pct"] for y in facts["by_year"]),
                        "years_compared": len(facts["by_year"])}
    if r.get("versus"):
        facts["chosen_benchmark"] = {k: r["versus"][k] for k in ("label", "final", "total_pct", "cagr_pct", "worst_fall_pct")}
        facts["gap_to_chosen_benchmark"] = {"dollars_ahead": round(r["final"] - r["versus"]["final"], 2), "points_a_year_ahead": round(r["cagr_pct"] - r["versus"]["cagr_pct"], 2)}
    if experiment:
        facts["experiment"] = {k: experiment[k] for k in ("question", "hypothesis", "approach")}
    if practice:
        facts["same_rule_on_practice_years"] = {k: practice[k] for k in ("cagr_pct", "worst_fall_pct", "bench_cagr_pct", "sells", "win_rate_pct")}
    return facts


NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def strange_numbers(report: dict, facts: dict) -> list[str]:
    """Numbers in the report that aren't in the figures, even after rounding. Whole numbers up to 10 are let through."""
    known = [float(n.replace(",", "")) for n in NUMBER.findall(json.dumps(facts) + SETTINGS)]
    text = " ".join(v if isinstance(v, str) else " ".join(v) for v in report.values())
    out = []
    for n in NUMBER.findall(text):
        plain = n.rstrip(",").replace(",", "")
        value, places = float(plain), len(plain.partition(".")[2])
        if places == 0 and value <= 10:
            continue
        if not any(abs(k - value) <= .5 * 10 ** -places + 1e-9 for k in known) and n.rstrip(",") not in out:
            out.append(n.rstrip(","))
    return out


def write_report(provider: str, key: str, facts: dict) -> dict:
    text = json.dumps(facts, ensure_ascii=False)
    report, model = ask(provider, key, REPORT_SYSTEM, text, Report)
    odd = strange_numbers(report.model_dump(), facts)
    if odd:   # one more go, then the page points out whatever is left
        again = text + "\n\nAn earlier draft used numbers that aren't in the JSON: " + ", ".join(odd) + ". Write the report again without them."
        second, model2 = ask(provider, key, REPORT_SYSTEM, again, Report)
        odd2 = strange_numbers(second.model_dump(), facts)
        if len(odd2) < len(odd):
            report, model, odd = second, model2, odd2
    return {**report.model_dump(), "model": model, "unmatched_numbers": odd}
