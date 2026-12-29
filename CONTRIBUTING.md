# Help build the Trading Lab

Thanks for your interest. You don't need to be a programmer: trying the Lab and telling us where you got stuck is just as useful as code.

## Report a problem or suggest something

[Open an issue](https://github.com/Fetchlake-ai/trading-lab/issues/new/choose). Issues are public, so **never include**:

- your EODHD APIs key
- prices, charts, results or screenshots that show EODHD APIs' data (sharing them needs a commercial licence from EODHD APIs)
- personal details, or anything about your real investments

Found a security problem? Don't open an issue. Use **Report a vulnerability** on the repository's Security tab, so it stays private until it's fixed.

## Change the code

1. For anything bigger than a small fix, open an issue first so we can agree on the approach.
2. Fork the repository and set it up using [For developers](README.md#for-developers).
3. Make your change, with a test if it affects a calculation.
4. Run `python -m pytest` and `node --test "tests/js/*.test.js"`.
5. Open a pull request that says what changed and how you checked it.

Use made-up prices in tests and examples. The tests in `tests/` show how.

## Good places to start

- Building watchlists, trade history or your own experiments (these pages say "Not built yet")
- Supporting another data source, such as prices from a spreadsheet file
- Trying the Lab with Claude Desktop, Codex or ChatGPT desktop
- Making the pages easier to use with a keyboard or screen reader

## What we won't add

- Placing real orders
- Share tips, or anything that recommends what to buy or sell
- Real market data stored in this repository
- Sending people's data or keys to Fetchlake

By contributing, you agree that your work is shared under the [MIT licence](LICENSE).
