// Start-up: set up this browser's data, then show the page for the address.
(function (root) {
  'use strict';
  const { Api, Store, Views, F, Prices, Demo, History, Tests, Practice, Help, Terms, Experiments } = root.Lab;
  const $ = (s) => document.querySelector(s);
  const ctx = { owner: 'local', today: F.sydneyToday(), source: 'demo', prices: {}, priceNote: null };

  function gate(title, body, buttons) {
    document.body.innerHTML = '<div class="gate"><section class="card gate-card">' +
      '<div class="brand"><span class="brand-mark" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 17l5-5 4 3 8-9"/><path d="M15 6h5v5"/></svg></span><span class="brand-text"><span class="brand-top">Fetchlake</span><span class="brand-name">Trading Lab</span></span></div>' +
      '<h1>' + title + '</h1>' + body + (buttons ? '<div class="row">' + buttons + '</div>' : '') +
      '<p class="nfa">Simulated research only. Not financial advice.</p></section></div>';
  }

  function renderChrome() {
    $('#data-badge').innerHTML = ctx.source === 'demo'
      ? '<a class="badge-demo" href="#connect">' + Prices.LABEL.demo + '</a>'
      : '<a class="badge-real" href="#connect"><span class="dot ok"></span>' + Prices.LABEL[ctx.source] + '</a>';
    $('#saved').innerHTML = '<span class="dot off"></span>Saved in this browser';
  }

  // Loads today's prices for everything the example experiments and the market strip need.
  async function refreshPrices() {
    ctx.source = await Prices.sourceFor(ctx.owner);
    ctx.priceNote = null;
    if (ctx.source === 'demo') { ctx.prices = {}; return; }
    $('#view').innerHTML = '<p class="loading">Loading real prices…</p>';
    const res = await Prices.load(ctx, Demo.neededCodes());
    ctx.prices = res.prices;
    const notes = [];
    if (res.missing.length) notes.push('Couldn’t get prices for ' + res.missing.join(', ') + ', so experiments using them show made-up prices for now.');
    if (res.message) notes.push(res.message);
    ctx.priceNote = notes.join(' ') || null;
  }

  async function connectionChanged() {
    await refreshPrices();
    renderChrome();
    $('#tape').innerHTML = await Views.tape(ctx);
    await route();
  }

  function setActive(key) {
    document.querySelectorAll('[data-nav]').forEach((a) => a.toggleAttribute('aria-current', a.dataset.nav === key));
  }

  let routing = 0;
  async function route() {
    const mine = ++routing;
    const h = (location.hash || '#experiments').slice(1);
    let key = h, html;
    try {
      if (h.startsWith('exp-')) { html = await Views.experiment(ctx, h.slice(4)); key = 'experiments'; }
      else if (h === 'data') html = Views.data();
      else if (h === 'prices') html = await History.page(ctx);
      else if (h === 'tidying') { html = await History.notes(); key = 'prices'; }
      else if (h === 'backtest') html = await Tests.page();
      else if (h === 'test-new') { html = await Tests.form(); key = 'backtest'; }
      else if (h.startsWith('test-')) { html = await Tests.result(h.slice(5)); key = 'backtest'; }
      else if (h === 'ai') html = await Help.ai();
      else if (h === 'help') html = await Help.help();
      else if (h === 'terms') { html = await Terms.page(); key = null; }
      else if (h === 'connect') html = await Views.connect(ctx);
      else if (Views.LOCKED.has(h) && ctx.source === 'demo') html = Views.locked();
      else if (h === 'practice') html = await Practice.page();
      else if (h === 'new') html = await Experiments.form();
      else if (/^my-\d+-edit$/.test(h)) { html = await Experiments.form(h.split('-')[1]); key = 'experiments'; }
      else if (/^my-\d+$/.test(h)) { html = await Experiments.page(h.slice(3)); key = 'experiments'; }
      else { html = await Views.experiments(ctx); key = 'experiments'; }
    } catch (e) {
      console.error(e);
      html = '<div class="alert">This page couldn’t load: ' + F.esc(e.message || e) + '. Reload to try again.</div>';
    }
    if (mine !== routing) return; // a newer click won
    $('#view').innerHTML = html;
    setActive(key);
    for (const f of document.querySelectorAll('#rule-form, #exp-form')) Tests.showParts(f);
    if (h === 'practice') Practice.after();
  }
  root.Lab.route = route; // so a page can redraw itself

  async function showNotice() {
    $('#n-terms').innerHTML = (await Terms.load()).html;
    const n = $('#notice'), ok = $('#n-ok'), go = $('#n-go');
    ok.checked = false; go.disabled = true; n.hidden = false; ok.focus();
  }

  function wire() {
    document.addEventListener('click', async (e) => {
      const t = e.target.closest('button, a');
      if (!t) return;
      if (t.dataset.range) { Views.setRange(t.dataset.range); route(); }
      if (t.id === 'quit') {
        t.disabled = true;
        await Api.call('POST', '/quit');
        return gate('The Lab is closed', '<p>You can close this tab. To use the Lab again, open it the same way as before.</p>');
      }
      if (t.id === 'eodhd-remove') {
        await Store.db.settings.bulkDelete([[ctx.owner, 'eodhd_key'], [ctx.owner, 'eodhd_plan']]);
        await Prices.forget('eodhd');
        await connectionChanged();
      }
    });
    document.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (e.target.id === 'eodhd-form') {
        const key = $('#eodhd-key').value.trim(), msg = $('#key-msg'), btn = e.target.querySelector('button');
        if (!key) return;
        btn.disabled = true; msg.innerHTML = '<p class="small muted">Checking with EODHD APIs…</p>';
        try {
          const r = await Api.call('POST', '/eodhd/check', { 'X-EODHD-Key': key });
          if (!r.ok) { msg.innerHTML = '<div class="alert">EODHD APIs didn’t accept that token. Check you copied all of it from your EODHD APIs dashboard.</div>'; btn.disabled = false; return; }
          await Store.setSetting(ctx.owner, 'eodhd_key', key);
          await Store.setSetting(ctx.owner, 'eodhd_plan', r.plan);
          await Prices.forget('eodhd');
          await connectionChanged();
          const f = $('#flash'); if (f) f.innerHTML = '<div class="flash">Connected ✓ EODHD APIs accepted your key.</div>';
        } catch (err) {
          msg.innerHTML = '<div class="alert">' + F.esc(err.message) + '</div>'; btn.disabled = false;
        }
        return;
      }
      if (e.target.id === 'note-form') {
        const v = $('#note-in').value.trim();
        if (!v) return;
        await Store.addNote(e.target.dataset.exp, v);
        route();
      }
    });
    $('#n-ok').addEventListener('change', (e) => { $('#n-go').disabled = !e.target.checked; });
    $('#n-go').addEventListener('click', async () => { $('#notice').hidden = true; await Store.setSetting(ctx.owner, 'terms_agreed', (await Terms.load()).version); });
    window.addEventListener('hashchange', () => { route(); window.scrollTo({ top: 0 }); });
  }

  async function start() {
    try {
      await Store.ensureDemoPrices(ctx.today);
      await Store.ensureDemoExperiments(ctx.owner);
    } catch (e) {
      console.error(e);
      return gate('This browser can’t save the Lab’s data', '<p>The Lab keeps your experiments in this browser’s storage, and the browser refused. Private or incognito windows often block it. Try a normal window.</p>', '<a class="btn" href="">Try again</a>');
    }
    $('#app').hidden = false;
    await refreshPrices();
    renderChrome();
    wire();
    $('#tape').innerHTML = await Views.tape(ctx);
    await route();
    if ((await Store.getSetting(ctx.owner, 'terms_agreed', null)) !== (await Terms.load()).version) await showNotice();
  }

  start().then(Help.notice);
})(this);
