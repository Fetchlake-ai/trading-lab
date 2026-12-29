# Fetchlake Trading Lab

**Test your share-trading idea before you risk money on it.** The Lab runs a simple rule over past ASX prices and compares it with just holding an index fund. It runs on your own computer and never places real orders.

> **This is a research tool, not financial advice.** Everything is simulated. Nothing in the Lab is a recommendation to buy or sell any share, strategy or financial product. Past performance is not a reliable indicator of future performance.

> **This is a beta.** It's free, and we're looking for people to try it and help build it. See [Help us test](#help-us-test) and [how to contribute](CONTRIBUTING.md).

## Install

| Your computer | Download |
|---|---|
| Windows 10 or 11 | [Fetchlake-Trading-Lab-Setup.exe](https://github.com/Fetchlake-ai/trading-lab/releases/latest/download/Fetchlake-Trading-Lab-Setup.exe) |
| Mac with an Apple chip (M1 or later) | [Fetchlake-Trading-Lab.dmg](https://github.com/Fetchlake-ai/trading-lab/releases/latest/download/Fetchlake-Trading-Lab.dmg) |

**You'll see a security warning.** The beta isn't signed yet, which means Windows and Mac can't confirm who made it. Only continue if you downloaded it from this page. If you'd rather not, you can read the code and [run it yourself](#for-developers).

- **Windows:** open the file. If you see "Windows protected your PC", choose **More info**, then **Run anyway**.
- **Mac:** open the file and drag the Trading Lab into **Applications**. Try to open it, and close the warning. Then go to **System Settings > Privacy & Security**, scroll down and choose **Open Anyway**.

The Lab opens in your web browser. You can look around with made-up prices before connecting anything.

## What you need

- Your own EODHD APIs account, which is where the prices come from. Testing ideas needs their **EOD Historical Data: All World** plan. Ad · Affiliate link: Fetchlake may earn a commission if you buy a subscription through this link. You sign up and pay EODHD APIs directly. [Sign up with EODHD APIs](https://eodhd.com?via=fetchlake)
- About 5 GB of free disk space.

The Lab walks you through the rest: connecting your account, downloading the price history (once, usually 30 to 60 minutes) and running your first test.

## What works today

**Works** means we've used it the way you would. **Needs testers** means it passes our automatic tests, but hasn't been proven yet with real accounts and prices.

| Feature | Status |
|---|---|
| Looking around with made-up prices, and 4 example experiments | Works |
| Updating from inside the Lab on Windows | Works |
| Updating from inside the Lab on a Mac | Needs testers. It passes our build test, but hasn't been tried from the public download page |
| Connecting EODHD APIs and downloading the price history | Needs testers |
| Optional tidying of price mistakes, with notes on every rule | Needs testers |
| Creating experiments: your question, hypothesis, rule and benchmark, with a history of every version | Needs testers |
| Quick tests of your own rule, or one of 6 suggested tests | Needs testers |
| Describing a rule in your own words, and an AI report on each result (needs your own OpenAI or Claude API key) | Needs testers |
| Practice account: buy and sell with pretend money at real prices | Needs testers |
| Following a tested idea on new prices | Needs testers |
| Using Claude Desktop, Codex or ChatGPT desktop with the Lab | Needs testers |
| Watchlists, trade history | Not built yet |

## Help us test

Try to install the Lab, connect your data, run a suggested test and place a practice order. Then [tell us what happened](https://github.com/Fetchlake-ai/trading-lab/issues/new/choose). The most useful things to hear are where you got stuck, what confused you, and any result that looks wrong.

**Everything you post there is public.** Don't include your EODHD APIs key, or any prices, charts, results or screenshots that show EODHD APIs' data.

## How a test works

- The Lab decides using prices up to a day's close, then trades at the **next day's opening price**.
- Brokerage is included: $5 up to $1,000, $10 up to $3,000, $19.95 up to $10,000, $29.95 up to $25,000, then 0.12%. Tax isn't.
- Dividends are included, for your test and for the index fund.
- You build your idea on 2005 to 2022, and keep 2023 onwards for one final check.
- Each result lists reasons to be careful with it, such as too few trades.

## Tidying the prices

Price data always has some mistakes. The Lab can leave out prices that are almost certainly wrong and correct missed share splits. You choose whether to use this, and can switch at any time, because the original prices are always kept. The **How tidying works** page explains each rule and shows how many prices it affected.

## The practice account

- An order fills at the **opening price on the next trading day** after you place it, once you've downloaded that day's prices.
- Brokerage, splits and Australian-dollar dividends are included. Tax isn't.
- **Follow an idea** runs a rule you've tested on new prices only, from the day you follow it.

## AI rules and reports

On the **AI setup** page you can add your own OpenAI or Claude API key. Then the Lab can:

- **Turn your words into a test.** The AI fills in the questions. You check them before anything runs, and it tells you if the Lab can't test part of your idea.
- **Write a report on a result.** It covers how the test compares with the index fund, what drove it, and what could be misleading. The Lab, not the AI, runs the test, and it points out any number in the report that it can't find in your results.

You pay OpenAI or Anthropic for each use. They receive the ideas you type, and the rule and results of tests you ask for a report on, including some trades. AI can be wrong, and a report isn't financial advice.

## Claude and Codex

The **AI setup** page also adds the Lab to the settings of Claude Desktop, or of Codex and the ChatGPT desktop app. The AI can read your experiments, results and practice account, create an experiment, and run tests on 2005 to 2022. It can't see your EODHD APIs key, place practice orders or run the final check. What it reads goes to Anthropic or OpenAI through your own account.

## Your data

- Your EODHD APIs key, AI key and notes on the examples are saved in your browser. The price history, your experiments and test results are in a database file on your computer. Fetchlake can't see any of it.
- EODHD APIs' personal plans are for your own use, so never share your key. To share prices, charts or results, you need a commercial licence from EODHD APIs.
- The Lab contacts EODHD APIs, Google Fonts, jsDelivr (for the Dexie library), GitHub (to check for updates) and, if you add an AI key, OpenAI or Anthropic.
- There is no login, so the Lab only answers to your own computer. Don't put it on the internet.

## Terms

The Lab is free and comes with no share price data. You connect your own account with a data provider, and follow their terms. Read the full [terms of use](trading_lab/static/terms.txt).

## For developers

You need Python 3.12 or newer.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m trading_lab          # opens http://localhost:7200
.venv/bin/python -m pytest
node --test "tests/js/*.test.js"
```

On Windows, use `py -m venv .venv` and `.venv\Scripts\` instead of `.venv/bin/`.

- `trading_lab/setup_job.py`: download and updates · `clean.py`: tidying · `database.py`: the DuckDB file
- `trading_lab/backtest.py`: the test engine · `suggested_tests.json`: the suggested tests
- `trading_lab/static/`: the pages, in plain JavaScript with no build step
- `trading_lab/experiments.py`: experiments and their versions
- `trading_lab/ai_report.py`: rules from your own words, and reports
- `trading_lab/practice.py`: the practice account · `ai_link.py` and `ai_setup.py`: Claude and Codex · `updates.py`: the update button
- `packaging/` and `.github/workflows/installers.yml`: the Windows and Mac installers

**To release a new version:** change the number in `trading_lab/__init__.py`, write what's new in `packaging/notes.md`, push, then run **Installers** from the Actions tab with **publish** ticked. Then run **Update check**, which updates a real 0.2.0 with its own update button and checks its data is kept.

## Licence

[MIT](LICENSE): you may use, change and share the code.
