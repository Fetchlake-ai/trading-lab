# Fetchlake Trading Lab

Try out share-trading ideas on the ASX with virtual money. The Lab runs on your own computer and opens in your browser. It never places real orders.

> **Research only, not financial advice.** All trading is simulated. Fetchlake doesn't recommend any shares, strategies or financial products, and nothing in the Lab is a recommendation to buy or sell. Past performance is not a reliable indicator of future performance.

## What works today

This is an early version.

| Feature | Status |
|---|---|
| 4 example experiments, with charts, positions, trade logs and notes | Works |
| Preview with made-up prices | Works |
| Step-by-step EODHD APIs connection, then real ASX prices | Works |
| Creating your own experiments | Not built yet |
| Practice account (trading by hand with virtual money) | Not built yet |
| Watchlists and trade history | Not built yet |
| Backtesting your own rules | Not built yet |

## Start it

You need [Python](https://www.python.org/downloads/) 3.12 or newer and [Git](https://git-scm.com/downloads).

**Mac or Linux**

```bash
git clone https://github.com/Fetchlake-ai/trading-lab.git
cd trading-lab
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m trading_lab
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/Fetchlake-ai/trading-lab.git
cd trading-lab
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m trading_lab
```

Then open http://localhost:7200. Press Ctrl+C in the terminal to stop it. If port 7200 is taken, set the `PORT` environment variable to another number.

## Connect EODHD APIs

You need your own [EODHD APIs](https://eodhd.com/register) account to use the Lab. Without one, you only see a preview with made-up prices. Open **Connect your data** in the Lab and follow the 4 steps.

EODHD APIs' free plan has 1 year of prices, which is enough to try the Lab. Backtesting will need their All World plan.

The Lab makes one EODHD APIs request per share, at most once a day. EODHD APIs' personal plans are for your own use, so don't share your key, or post prices or charts, without asking EODHD APIs first.

## Your data

- Experiments, notes, prices and your EODHD APIs key are saved only in your browser. Fetchlake can't see them.
- Clearing your browser's site data deletes them. There is no backup yet.
- The Lab contacts EODHD APIs (only if you connect a key), Google Fonts and jsDelivr (for the Dexie library).
- There is no login, so the Lab only answers to your own computer. Don't put it on the internet.

## How trades are worked out

- An order fills at the **next trading day's opening price**, using unadjusted prices.
- Brokerage is included. Money is kept in whole cents.
- A buy the cash can't cover is cancelled.
- Dividends and share splits aren't counted yet.

## For developers

- `trading_lab/server.py`: serves the pages and passes price requests on
- `trading_lab/prices.py`: EODHD APIs
- `trading_lab/static/`: the pages, in plain JavaScript with no build step

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
node --test "tests/js/*.test.js"
```

## Licence

[MIT](LICENSE): you may use, change and share the code.
