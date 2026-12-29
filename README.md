# Fetchlake Trading Lab

**Test your share-trading idea before you risk money on it.** The Lab runs a simple rule over past ASX prices and compares it with just holding an index fund. It runs on your own computer and never places real orders.

> **This is a research tool, not financial advice.** Everything is simulated. Nothing in the Lab is a recommendation to buy or sell any share, strategy or financial product. Past performance is not a reliable indicator of future performance.

## What you need

- Your own EODHD APIs account, which is where the prices come from. Testing ideas needs their **EOD Historical Data: All World** plan. [Sign up at EODHD APIs](https://eodhd.com?via=fetchlake) (affiliate link: Fetchlake may earn a commission).
- About 5 GB of free disk space.

The Lab walks you through the rest: connecting your account, downloading the price history (once, usually 30 to 60 minutes) and running your first test.

## What works today

| Feature | Status |
|---|---|
| Step-by-step EODHD APIs setup | Works |
| Price history for the whole ASX, in a built-in database | Works |
| Optional tidying of price mistakes, with notes on every rule | Works |
| Testing your own rule, or one of 6 suggested tests | Works |
| 4 example experiments | Works |
| Creating experiments, practice account, watchlists, trade history | Not built yet |

## How a test works

- The Lab decides using prices up to a day's close, then trades at the **next day's opening price**.
- Brokerage is included: $5 up to $1,000, $10 up to $3,000, $19.95 up to $10,000, $29.95 up to $25,000, then 0.12%. Tax isn't.
- Dividends are included, for your test and for the index fund.
- You build your idea on 2005 to 2022, and keep 2023 onwards for one final check.
- Each result lists reasons to be careful with it, such as too few trades.

## Tidying the prices

Price data always has some mistakes. The Lab can leave out prices that are almost certainly wrong and correct missed share splits. You choose whether to use this, and can switch at any time, because the original prices are always kept. The **How tidying works** page explains each rule and shows how many prices it affected.

## Your data

- Your EODHD APIs key, experiments and notes are saved in your browser. The price history and test results are in a database file on your computer. Fetchlake can't see any of it.
- EODHD APIs' personal plans are for your own use, so don't share your key, or post prices, charts or results, without asking EODHD APIs first.
- The Lab contacts EODHD APIs, Google Fonts and jsDelivr (for the Dexie library).
- There is no login, so the Lab only answers to your own computer. Don't put it on the internet.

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
- `packaging/` and `.github/workflows/installers.yml`: the Windows and Mac installers (start them from the Actions tab)

## Licence

[MIT](LICENSE): you may use, change and share the code.
