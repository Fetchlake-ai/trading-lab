// Where prices come from, and loading them into the browser database.
//   demo   made-up prices (until you connect real ones)
//   eodhd  your own EODHD key, passed on by the Lab's server on this computer
// Real prices are fetched at most once a day per share, then read from this browser.
(function (root) {
  'use strict';
  const { Api, Store } = root.Lab;
  const SINCE = '2025-11-01'; // early enough for the demos; widened when people make their own experiments

  const LABEL = {
    demo: 'Demo data: made-up prices',
    eodhd: 'Real prices: EODHD, your key',
  };

  // The saved choice, or demo prices.
  async function sourceFor(owner) {
    const saved = await Store.getSetting(owner, 'provider', null);
    return saved === 'eodhd' && (await Store.getSetting(owner, 'eodhd_key', '')) ? 'eodhd' : 'demo';
  }

  async function fetchFrom(owner, codes) {
    const key = await Store.getSetting(owner, 'eodhd_key', '');
    return Api.call('GET', '/prices/eodhd?codes=' + encodeURIComponent(codes.join(',')) + '&from=' + SINCE, { 'X-EODHD-Key': key });
  }

  // Makes sure today's prices for these codes are in the browser. Returns { prices, missing, message }.
  async function load(ctx, codes) {
    const source = ctx.source;
    if (source === 'demo') return { prices: await Store.pricesFor('demo', codes), missing: [], message: null };
    const stale = [];
    for (const c of codes) if ((await Store.getSetting('*', 'px:' + source + ':' + c, null)) !== ctx.today) stale.push(c);
    let missing = [], message = null;
    if (stale.length) {
      try {
        const res = await fetchFrom(ctx.owner, stale);
        const rows = [];
        for (const [code, list] of Object.entries(res.prices)) for (const [date, open, close] of list) rows.push({ source, code, date, open, close });
        await Store.db.transaction('rw', Store.db.prices, Store.db.settings, async () => {
          for (const code of Object.keys(res.prices)) {
            await Store.db.prices.where('[source+code]').equals([source, code]).delete();
            await Store.setSetting('*', 'px:' + source + ':' + code, ctx.today);
          }
          await Store.db.prices.bulkPut(rows);
        });
        missing = res.missing || [];
        message = res.message;
      } catch (e) {
        message = e.message; // keep going with whatever this browser already has
      }
    }
    const prices = await Store.pricesFor(source, codes);
    for (const c of codes) if (!prices[c].length && !missing.includes(c)) missing.push(c);
    return { prices, missing, message };
  }

  // Forget fetched prices for a source (e.g. after changing the EODHD key).
  async function forget(source) {
    await Store.db.prices.where('[source+code]').between([source, Store.Dexie.minKey], [source, Store.Dexie.maxKey]).delete();
    const keys = await Store.db.settings.where('[owner+key]').between(['*', 'px:' + source + ':'], ['*', 'px:' + source + ':￿']).primaryKeys();
    await Store.db.settings.bulkDelete(keys);
  }

  root.Lab = Object.assign(root.Lab, { Prices: { LABEL, sourceFor, load, forget } });
})(this);
