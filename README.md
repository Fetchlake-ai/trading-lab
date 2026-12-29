# Fetchlake Trading Lab

Try out share-trading ideas on the ASX with virtual money. The Lab runs on your own computer and opens in your browser. It never places real orders.

> **Research only, not financial advice.** All trading is simulated. Fetchlake doesn't recommend any shares, strategies or financial products. Past performance is not a reliable indicator of future performance.

## What works today

This is an early version.

| Feature | Status |
|---|---|
| 4 example experiments, with charts, positions, trade logs and notes | Works |
| Made-up demo prices, so you can look around without an account | Works |
| Real ASX prices from your own EODHD key | Works |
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

## Use real prices

The Lab comes with no real prices. To use them:

1. Sign up at [EODHD](https://eodhd.com) and check that your plan covers the ASX.
2. Copy your API key from your EODHD dashboard.
3. In the Lab, open **Connect your data**, paste the key and press **Test and connect**.

The Lab makes one EODHD request per share, at most once a day. Your use of the prices is covered by your own agreement with EODHD.

## Your data

- Experiments, notes, prices and your EODHD key are saved only in your browser. Fetchlake can't see them.
- Clearing your browser's site data deletes them. There is no backup yet.
- The Lab contacts EODHD (only if you connect a key), Google Fonts and jsDelivr (for the Dexie library).
- There is no login, so the Lab only answers to your own computer. Don't put it on the internet.

## How trades are worked out

- An order fills at the **next trading day's opening price**, using unadjusted prices.
- Brokerage is included. Money is kept in whole cents.
- A buy the cash can't cover is cancelled.
- Dividends and share splits aren't counted yet.

## For developers

- `trading_lab/server.py`: serves the pages and passes price requests on
- `trading_lab/prices.py`: EODHD
- `trading_lab/static/`: the pages, in plain JavaScript with no build step

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
node --test "tests/js/*.test.js"
```

## Licence

[MIT](LICENSE): you may use, change and share the code.
