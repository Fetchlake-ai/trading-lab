// The pages. Each returns HTML for the main area; ctx = { owner, today, source, prices }.
(function (root) {
  'use strict';
  const { F, UI, Store, Portfolio, Demo } = root.Lab;
  const { esc, money, money2, moneyDelta, pct, pct2, cls, arrow, fdate } = F;

  // Works out an experiment on real prices when this person has them for every share it needs,
  // otherwise on the made-up demo prices. r.priced says which.
  async function evaluate(ctx, x) {
    const trades = await Store.tradesFor(x.id);
    const codes = [...new Set(trades.map((t) => t.code).concat([x.benchmark]))];
    // Real prices must reach back to the experiment's start (a free EODHD APIs plan only has 1 year).
    const real = ctx.source !== 'demo' && codes.every((c) => ctx.prices[c] && ctx.prices[c].length && ctx.prices[c][0].date <= x.started);
    const prices = real ? ctx.prices : await Store.pricesFor('demo', codes);
    const r = Portfolio.build(x, trades, prices, real ? lastDate(prices[x.benchmark]) : ctx.today);
    r.priced = real ? 'real' : 'demo';
    return { trades, prices, r };
  }
  const lastDate = (rows) => rows[rows.length - 1].date;

  // ---- My experiments ----
  async function experiments(ctx) {
    const list = await Store.listExperiments(ctx.owner);
    const built = await Promise.all(list.map(async (x) => ({ x, r: (await evaluate(ctx, x)).r })));
    const mine = built.filter((b) => !b.x.is_demo), demo = built.filter((b) => b.x.is_demo);
    const run = built.filter((b) => b.x.status === 'running').length;
    const tot = built.reduce((s, b) => s + b.r.value, 0), st = built.reduce((s, b) => s + b.x.start_cents, 0), tr = st ? (tot - st) / st * 100 : 0;
    const best = built.slice().sort((a, b) => b.r.ret - a.r.ret)[0];
    let h = '<div class="page-head"><div><h1>My experiments</h1><p class="sub">Each experiment has its own virtual money, trades and notes. Everything is saved in this browser.</p></div>' +
      '<div class="row"><a class="btn" href="#new">New experiment</a></div></div>' +
      '<div class="kpis"><div class="kpi"><span class="eyebrow">Virtual money, all experiments</span><span class="kpi-val">' + money(tot) + '</span><span class="small mono ' + cls(tr) + '">' + arrow(tr) + ' ' + pct(tr) + ' overall</span></div>' +
      '<div class="kpi"><span class="eyebrow">Running</span><span class="kpi-val">' + run + '</span><span class="small muted">of ' + built.length + ' experiments</span></div>' +
      '<div class="kpi"><span class="eyebrow">Completed</span><span class="kpi-val">' + (built.length - run) + '</span><span class="small muted">results final</span></div>' +
      (best ? '<div class="kpi"><span class="eyebrow">Best so far</span><span class="kpi-val ' + cls(best.r.ret) + '">' + pct(best.r.ret) + '</span><span class="small muted">' + esc(best.x.title) + '</span></div>' : '') + '</div>';
    const anyDemo = built.some((b) => b.r.priced === 'demo');
    if (ctx.priceNote) h += '<div class="warnbox">' + esc(ctx.priceNote) + '</div>';
    if (!mine.length) h += '<div class="tip">' + (anyDemo
      ? (ctx.source === 'demo'
        ? '<b>This is a preview with made-up prices.</b> To use the Lab, <a href="#connect">connect your own EODHD APIs account</a>.'
        : 'Examples marked “Demo data” still use made-up prices, because your EODHD APIs plan doesn’t go back far enough. <a href="#connect">See your plan</a>.')
      : 'These ' + demo.length + ' example experiments run on real prices, from the dates shown on each. Creating your own isn’t built yet.') + '</div>';
    else h += '<div class="section-title"><h2>Your experiments</h2></div><div class="grid">' + mine.map((b) => UI.card(b.x, b.r)).join('') + '</div>';
    h += '<div class="section-title"><h2>Example experiments</h2><span class="small muted">' + (ctx.source === 'demo' ? 'Made-up prices. ' : anyDemo ? 'Real prices, except those marked Demo data. ' : 'Real prices. ') + '</span></div>';
    h += '<div class="grid">' + demo.map((b) => UI.card(b.x, b.r)).join('') + '</div>';
    return h;
  }

  // ---- One experiment ----
  let range = 'All';
  async function experiment(ctx, id) {
    const x = await Store.getExperiment(ctx.owner, id);
    if (!x) return '<div class="narrow"><h1>Experiment not found</h1><p class="muted">It may have been made in another browser.</p><p><a href="#experiments">Back to My experiments</a></p></div>';
    const { r } = await evaluate(ctx, x);
    const [versions, notes] = await Promise.all([Store.versionsFor(x.id), Store.notesFor(x.id)]);
    const gap = r.ret - r.benchRet;
    const keep = { '1M': 22, '3M': 64, All: Infinity }[range];
    const A = r.series.map((s) => ({ date: s.date, pct: (s.value / x.start_cents - 1) * 100 })).slice(-keep);
    const B = r.benchSeries.slice(-keep);
    const bench = Demo.BENCH_LABEL[x.benchmark] || x.benchmark;

    const pos = r.positions.length
      ? r.positions.map((p) => '<tr><td>' + UI.symbol(p.code) + '</td><td>' + fdate(p.first) + '</td><td class="num">' + p.qty.toLocaleString('en-AU') + '</td><td class="num">' + money2(p.avg) + '</td><td class="num">' + money2(p.last) + '</td><td class="num">' + money2(p.value) + '</td><td class="num ' + cls(p.pl) + '">' + moneyDelta(p.pl) + '</td><td class="num"><span class="delta ' + cls(p.chg) + '">' + pct(p.chg) + '</span></td><td class="num">' + p.days + '</td></tr>').join('')
      : '<tr><td colspan="9" class="muted">No shares held' + (x.status === 'completed' ? '. This experiment has finished.' : ' yet.') + '</td></tr>';
    const fills = r.fills.slice().reverse().map((f) => '<tr><td>' + fdate(f.decided) + '</td><td>' + fdate(f.fill_date) + ' open</td><td><span class="tag ' + f.side + '">' + (f.side === 'buy' ? 'Buy' : 'Sell') + '</span></td><td>' + UI.symbol(f.code) + '</td><td class="num">' + f.qty.toLocaleString('en-AU') + '</td><td class="num">' + money2(f.price) + '</td><td class="num">' + money2(f.fees_cents) + '</td><td class="small muted">' + esc(f.why || '') + '</td></tr>').join('');
    const waiting = r.pending.map((t) => '<tr><td>' + fdate(t.decided) + '</td><td>Next open</td><td><span class="tag ' + t.side + '">' + (t.side === 'buy' ? 'Buy' : 'Sell') + '</span></td><td>' + UI.symbol(t.code) + '</td><td class="num">' + t.qty + '</td><td class="num">–</td><td class="num">' + money2(t.fees_cents) + '</td><td class="small muted">' + esc(t.why || '') + '</td></tr>').join('');

    return '<a href="#experiments" class="small">← My experiments</a>' +
      '<div class="page-head"><div><div class="row"><h1>' + esc(x.title) + '</h1>' + UI.exampleTag(x, r) + UI.statusPill(x) + '</div>' +
      '<p class="sub">' + esc(x.model) + ' · ' + esc(x.market) + ' · ' + esc(x.freq) + '</p></div>' +
      '</div>' +
      '<div class="card quote"><div class="quote-main"><span class="eyebrow">Balance · after brokerage</span><span class="quote-val">' + money2(r.value) + '</span>' +
      '<div class="row"><span class="delta ' + cls(r.ret) + '">' + arrow(r.ret) + ' ' + moneyDelta(r.value - x.start_cents) + ' (' + pct(r.ret) + ')</span><span class="small muted">since ' + fdate(x.started) + '</span></div></div>' +
      '<div class="quote-side">' +
      '<div><span>Started with</span><span>' + money(x.start_cents) + '</span></div>' +
      '<div><span>Benchmark</span><span class="' + cls(r.benchRet) + '">' + pct(r.benchRet) + '</span></div>' +
      '<div><span>' + (gap >= 0 ? 'Ahead by' : 'Behind by') + '</span><span class="' + cls(gap) + '">' + Math.abs(gap).toFixed(1) + ' pts</span></div>' +
      '<div><span>Worst fall</span><span class="' + cls(r.drawdown) + '">' + pct(r.drawdown) + '</span></div>' +
      '<div><span>Cash</span><span>' + money2(r.cash) + '</span></div>' +
      '<div><span>' + (x.status === 'running' ? 'Running' : 'Ran for') + '</span><span>' + r.runningDays + 'd</span></div>' +
      '<div><span>Avg hold</span><span>' + r.avgHold + 'd</span></div></div></div>' +
      '<div class="workspace"><div class="stack">' +
      '<section class="card" aria-labelledby="perf-h"><div class="chart-head"><h2 id="perf-h">Return vs benchmark</h2>' +
      '<div class="ranges" role="group" aria-label="Time range">' + ['1M', '3M', 'All'].map((k) => '<button type="button" data-range="' + k + '" aria-pressed="' + (range === k) + '">' + k + '</button>').join('') + '</div></div>' +
      '<div class="legend" style="margin-bottom:6px"><span><i class="key-solid"></i>This experiment <b class="mono ' + cls(r.ret) + '">' + pct(r.ret) + '</b></span><span><i class="key-dash"></i>' + esc(bench) + ' <b class="mono">' + pct(r.benchRet) + '</b></span></div>' +
      '<div class="chart">' + UI.perfChart(A, B) + '</div></section>' +
      '<section class="card table-card" aria-labelledby="hold-h"><div class="section-title"><h2 id="hold-h">Positions</h2><span class="small muted mono">' + r.positions.length + ' open · cash ' + money2(r.cash) + '</span></div><div class="scroll-x"><table class="tbl-min"><thead><tr><th>Share</th><th>Bought</th><th class="num">Qty</th><th class="num">Avg price</th><th class="num">Last close</th><th class="num">Value</th><th class="num">P/L</th><th class="num">Change</th><th class="num">Days</th></tr></thead><tbody>' + pos + '</tbody></table></div></section>' +
      '<section class="card table-card" aria-labelledby="log-h"><div class="section-title"><h2 id="log-h">Trade log</h2><span class="small muted">' + r.fills.length + ' filled' + (r.pending.length ? ' · ' + r.pending.length + ' waiting' : '') + '</span></div><div class="scroll-x"><table class="tbl-min"><thead><tr><th>Decided</th><th>Filled</th><th>Side</th><th>Share</th><th class="num">Qty</th><th class="num">Price</th><th class="num">Brokerage</th><th>Why</th></tr></thead><tbody>' + waiting + (fills || '<tr><td colspan="8" class="muted">No trades yet.</td></tr>') + '</tbody></table></div></section>' +
      '<div class="two">' +
      '<section class="card" aria-labelledby="ref-h"><h2 id="ref-h" class="panel-title">Reflections</h2><div class="notes" id="notes">' +
      (notes.length ? notes.map((n) => '<div class="note"><span class="small muted mono">' + fdate(n.created_at.slice(0, 10)) + '</span><p>' + esc(n.body) + '</p></div>').join('') : '<p class="small muted">No notes yet. What did you notice? What would you change?</p>') + '</div>' +
      '<form id="note-form" class="field" style="margin-top:14px" data-exp="' + esc(x.id) + '"><label for="note-in">Add a note</label><textarea id="note-in" maxlength="4000" placeholder="What did you notice? What would you change?"></textarea><div class="row"><button class="btn-ghost" type="submit">Save note</button></div></form></section>' +
      '<section class="card" aria-labelledby="ver-h"><h2 id="ver-h" class="panel-title">Version history</h2><ol class="versions">' +
      versions.map((v) => '<li><span class="vno">v' + v.version_no + '</span><span><b>' + esc(v.change_note) + '</b><br><span class="muted small">' + fdate(v.created_at.slice(0, 10)) + '</span></span></li>').join('') + '</ol></section>' +
      '</div></div>' +
      '<div class="stack">' +
      '<section class="card" aria-labelledby="set-h"><h2 id="set-h" class="panel-title">The experiment</h2><div class="detail-grid">' +
      [['Research question', x.question], ['Hypothesis', x.hypothesis], ['Approach', x.approach], ['Data source', r.priced === 'demo' ? 'Demo data (made-up prices)' : root.Lab.Prices.LABEL[ctx.source].replace('Real prices: ', '') + ', last close ' + fdate(r.end)],
        ['Settings', x.market + ' · ' + money(x.start_cents) + ' start · ' + x.freq], ['Benchmark', bench], ['Trade price rule', 'Next trading day’s open, unadjusted'], ['Origin', x.origin_id ? 'Copied' : 'Started from scratch']]
        .map((d) => '<div class="dt"><span>' + esc(d[0]) + '</span><span>' + esc(d[1]) + '</span></div>').join('') + '</div></section>' +
      '<p class="nfa">Simulated research only. Not financial advice.</p>' +
      '</div></div>';
  }

  // ---- Pages that aren't built yet: each says what it will do ----
  const soon = (title, sub, what) => '<div class="page-head"><div><h1>' + title + '</h1><p class="sub">' + sub + '</p></div></div>' +
    '<section class="card soon"><span class="step">Not built yet</span><ul>' + what.map((w) => '<li>' + w + '</li>').join('') + '</ul></section>';
  // Everything except the examples needs the person's own EODHD APIs connection.
  const LOCKED = new Set(['new', 'practice', 'watchlists', 'history']);
  const locked = () => '<div class="page-head"><div><h1>Connect EODHD APIs to unlock this</h1><p class="sub">The Lab works on real share prices, which come from your own EODHD APIs account.</p></div></div>' +
    '<section class="card soon"><p class="small">It takes a few minutes, and the guide shows you each step.</p><div class="row"><a class="btn" href="#connect">Show me how</a><a class="btn-ghost" href="#experiments">Look at the examples</a></div></section>';
  const PAGES = {
    new: () => soon('New experiment', 'Set up your own experiment.', ['Write the question, hypothesis and approach, then pick the shares, money, how often it trades and a benchmark.', 'Every edit is kept in the version history.']),
    watchlists: () => soon('Watchlists', 'Shares you’re keeping an eye on.', ['Several lists, with notes on each share.', 'Last close, day and 1-month change, and a small trend chart.']),
    history: () => soon('Trade history', 'Every simulated trade, from the practice account and your experiments.', ['Filter by practice account or experiments.', 'Download as a CSV spreadsheet.']),
  };

  // ---- Connect your data: a step-by-step guide until a key is saved, then the connection's status ----
  async function connect(ctx) {
    const cfg = root.Lab.Api.cfg;
    const key = await Store.getSetting(ctx.owner, 'eodhd_key', '');
    const plan = await Store.getSetting(ctx.owner, 'eodhd_plan', null);
    const link = (url, label, cls) => '<a class="' + (cls || '') + '" href="' + esc(url) + '" rel="noopener' + (cfg.affiliate ? ' sponsored' : '') + '" target="_blank">' + label + '</a>';
    const step = (n, title, body) => '<li><span class="gnum" aria-hidden="true">' + n + '</span><div><h2>' + title + '</h2>' + body + '</div></li>';
    const plans = '<div class="scroll-x"><table class="plans"><thead><tr><th>EODHD APIs plan</th><th>What you can do in the Lab</th></tr></thead><tbody>' +
      '<tr><td><b>Free</b></td><td>Try it out. 1 year of prices and 20 requests a day.</td></tr>' +
      '<tr><td><b>EOD Historical Data: All World</b></td><td>Full price history, including companies that have left the ASX. You need this plan to test ideas.</td></tr></tbody></table></div>' +
      '<p class="small">' + '<a href="' + esc(cfg.eodhdPricingUrl) + '" rel="noopener" target="_blank">See current prices on EODHD APIs</a>' + '. It’s a monthly subscription paid to EODHD APIs, not to Fetchlake.</p>';
    const personal = '<p class="small muted">EODHD APIs’ personal plans are for your own use. Never share your key. To share prices, charts or results from the Lab, you need a commercial licence from EODHD APIs.</p>';
    if (key) {
      return '<div class="page-head"><div><h1>Your EODHD APIs connection</h1></div></div><div id="flash"></div>' +
        '<section class="card guide-card"><div class="row"><span class="badge-real"><span class="dot ok"></span>Connected</span><span class="small">Key <span class="mono">••••' + esc(key.slice(-4)) + '</span></span></div>' +
        (plan === 'free' ? '<div class="warnbox"><b>You’re on EODHD APIs’ free plan.</b> You have 1 year of prices. To test ideas on past prices, you need the All World plan. If you upgrade, remove your key here and connect it again.</div>' + plans : '') +
        (plan === 'free' ? '' : '<p><b>Next:</b> download the price history, so you can test your ideas on past prices.</p>') +
        personal + '<div class="row">' + (plan === 'free' ? '<a class="btn" href="#experiments">Go to My experiments</a>' : '<a class="btn" href="#prices">Set up price history</a>') + '<button class="btn-ghost" type="button" id="eodhd-remove">Remove key</button></div></section>';
    }
    return '<div class="page-head"><div><h1>Connect EODHD APIs</h1><p class="sub">EODHD APIs is a company that sells share price data. The Lab gets its real prices from your own EODHD APIs account.</p></div></div>' +
      '<section class="card guide-card"><ol class="guide">' +
      step(1, 'Create your EODHD APIs account', '<p>This opens their website in a new tab. Choose <b>Sign up</b> there, then come back here.</p>' + (cfg.affiliate ? '<p class="small muted">' + esc(cfg.disclosure) + '</p>' : '') + link(cfg.eodhdUrl, 'Sign up with EODHD APIs', 'btn')) +
      step(2, 'Choose a plan', plans) +
      step(3, 'Copy your API token', '<p>An API token, also called an API key, is a long password that lets the Lab get prices for you. EODHD APIs shows it on your dashboard and also emails it to you.</p>') +
      step(4, 'Paste it here', '<form class="field" id="eodhd-form"><label for="eodhd-key">Your API token</label><div class="key-row"><input id="eodhd-key" type="password" autocomplete="off" spellcheck="false" placeholder="Paste it here"><button class="btn" type="submit">Test and connect</button></div></form><div id="key-msg"></div>' +
        '<p class="small muted">It’s saved only in this browser and sent only to EODHD APIs. Fetchlake never sees it.</p>') +
      '</ol>' + personal + '</section>';
  }

  const data = () => '<div class="narrow"><h1>Your data</h1>' +
    '<section class="card soon"><ul><li>Your EODHD APIs key, AI key, experiments and notes are saved in this browser. The price history, your test results, reports and practice account are saved in a database file on this computer. Fetchlake can’t see any of it.</li>' +
    '<li>Clearing this browser’s site data deletes your keys, experiments and notes. There is no backup yet.</li>' +
    '<li>The Lab contacts EODHD APIs (only if you connect a key), Google Fonts for its lettering, jsDelivr for one code library, and GitHub to check for updates. If you add an AI key, the Lab sends OpenAI or Anthropic the ideas you describe, and the rule and results of each test you ask for a report on. If you connect Claude or Codex, that app can read your test results and practice account.</li></ul></section><section class="card soon"><h2>Close the Lab</h2><p class="small">This stops the Lab running on your computer. Nothing is deleted.</p><div class="row"><button class="btn-ghost" type="button" id="quit">Close the Lab</button></div></section></div>';

  // End-of-day strip under the header.
  async function tape(ctx) {
    const codes = ['XJO', 'BHP', 'CBA', 'CSL', 'WES', 'STW'];
    const real = ctx.source !== 'demo' && ctx.prices.XJO && ctx.prices.XJO.length > 1;
    const p = real ? ctx.prices : await Store.pricesFor('demo', codes);
    const last = p.XJO && p.XJO[p.XJO.length - 1];
    return '<span class="asof">' + (real ? 'Close' : 'Demo prices') + ' · ' + (last ? fdate(last.date) : '') + '</span>' + codes.map((c) => {
      const s = p[c] || []; if (s.length < 2) return '';
      const a = s[s.length - 2].close, b = s[s.length - 1].close, ch = (b - a) / a * 100;
      const idx = c === 'XJO';
      return '<span class="t"><b>' + c + '</b><span>' + (idx ? (b / 100).toLocaleString('en-AU', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) : (b / 100).toFixed(2)) + '</span><span class="' + cls(ch) + '">' + pct2(ch) + '</span></span>';
    }).join('');
  }

  root.Lab = Object.assign(root.Lab, {
    Views: { LOCKED, locked, experiments, experiment, data, connect, tape, PAGES, setRange: (k) => { range = k; } },
  });
})(this);
