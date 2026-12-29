// The browser database (IndexedDB through Dexie). Everything stays here, on this device.
// Every row has an `owner`. This version has no accounts, so the owner is always 'local'.
(function (root) {
  'use strict';
  const db = new Dexie('fetchlake-trading-lab');
  db.version(1).stores({
    experiments: 'id, owner, [owner+demo_key], updated_at',
    experiment_versions: 'id, experiment_id',
    trades: 'id, experiment_id',
    prices: '[source+code+date], [source+code]',
    notes: 'id, experiment_id',
    assistant_chats: 'id, experiment_id',
    settings: '[owner+key]',
  });

  const uuid = () => crypto.randomUUID();
  const now = () => new Date().toISOString();

  async function getSetting(owner, key, fallback) {
    const row = await db.settings.get([owner, key]);
    return row ? row.value : fallback;
  }
  const setSetting = (owner, key, value) => db.settings.put({ owner, key, value });

  // Demo prices are regenerated up to today when they're missing or out of date. They're stored with
  // source 'demo' so they can never be mistaken for real prices.
  async function ensureDemoPrices(today) {
    const { Demo } = root.Lab;
    const want = today + ':v' + Demo.VERSION;
    const stamp = await getSetting('*', 'demo_prices_to', null);
    if (stamp === want) return;
    const rows = [];
    for (const code of Demo.codes()) for (const r of Demo.walk(code, today)) rows.push({ source: 'demo', code, date: r.date, open: r.open, close: r.close });
    await db.transaction('rw', db.prices, db.settings, async () => {
      await db.prices.where('[source+code]').between(['demo', Dexie.minKey], ['demo', Dexie.maxKey]).delete();
      await db.prices.bulkPut(rows);
      await setSetting('*', 'demo_prices_to', want);
    });
  }

  // Adds the 4 demo experiments, once. When the demos' plans change
  // (Demo.VERSION), their setup and trades are replaced; the person's notes on them are kept.
  async function ensureDemoExperiments(owner) {
    const { Demo } = root.Lab;
    const upgrade = (await getSetting(owner, 'demo_version', 1)) < Demo.VERSION;
    for (const d of Demo.EXPERIMENTS) {
      const have = await db.experiments.where('[owner+demo_key]').equals([owner, d.demo_key]).first();
      if (have && upgrade) {
        const { trades, ...setup } = d;
        await db.transaction('rw', db.experiments, db.trades, async () => {
          await db.experiments.update(have.id, Object.assign({}, setup, { updated_at: now() }));
          await db.trades.where('experiment_id').equals(have.id).delete();
          await db.trades.bulkAdd(trades.map((t) => Object.assign({ id: uuid(), experiment_id: have.id }, t)));
        });
      }
      if (have) continue;
      const id = uuid(), ts = now();
      const { trades, ...setup } = d;
      await db.transaction('rw', db.experiments, db.experiment_versions, db.trades, async () => {
        await db.experiments.add(Object.assign({ id, owner, is_demo: true, origin_id: null, created_at: ts, updated_at: ts }, setup));
        await db.experiment_versions.add({ id: uuid(), experiment_id: id, version_no: 1, settings: setup, change_note: 'Experiment created', created_at: ts });
        await db.trades.bulkAdd(trades.map((t) => Object.assign({ id: uuid(), experiment_id: id }, t)));
      });
    }
    await setSetting(owner, 'demo_version', Demo.VERSION);
  }

  async function listExperiments(owner) {
    const rows = await db.experiments.where('owner').equals(owner).toArray();
    return rows.sort((a, b) => (a.is_demo === b.is_demo ? (a.created_at < b.created_at ? -1 : 1) : a.is_demo ? 1 : -1));
  }
  async function getExperiment(owner, id) {
    const x = await db.experiments.get(id);
    return x && x.owner === owner ? x : null;
  }
  const tradesFor = (id) => db.trades.where('experiment_id').equals(id).toArray();
  const versionsFor = async (id) => (await db.experiment_versions.where('experiment_id').equals(id).toArray()).sort((a, b) => b.version_no - a.version_no);
  const notesFor = async (id) => (await db.notes.where('experiment_id').equals(id).toArray()).sort((a, b) => (a.created_at < b.created_at ? 1 : -1));
  const addNote = (experiment_id, body) => db.notes.add({ id: uuid(), experiment_id, body, created_at: now() });

  // { CODE: [{date, open, close}] } for the given codes, from one source.
  async function pricesFor(source, codes) {
    const out = {};
    for (const code of codes) {
      const rows = await db.prices.where('[source+code]').equals([source, code]).toArray();
      out[code] = rows.sort((a, b) => (a.date < b.date ? -1 : 1)).map((r) => ({ date: r.date, open: r.open, close: r.close }));
    }
    return out;
  }

  root.Lab = Object.assign(root.Lab || {}, {
    Store: { db, Dexie, getSetting, setSetting, ensureDemoPrices, ensureDemoExperiments, listExperiments, getExperiment, tradesFor, versionsFor, notesFor, addNote, pricesFor },
  });
})(this);
