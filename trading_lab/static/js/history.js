// The Price history page: download, progress, and the choice to tidy the data or not.
(function (root) {
  'use strict';
  const { Api, Store, F } = root.Lab;
  const { esc, fdate } = F;
  const n = (v) => Number(v).toLocaleString('en-AU');
  let timer = null;

  const STAGE = { starting: 'Starting', downloading: 'Downloading price history', updating: 'Adding the latest days', tidying: 'Tidying the data. This can take a minute or two' };
  const head = '<div class="page-head"><div><h1>Price history</h1><p class="sub">Past prices for every ASX company, saved on this computer so you can test your ideas on them.</p></div></div>';

  function choice(mode, live) {
    const opt = (k, title, text) => '<label class="pick"><input type="radio" name="mode" value="' + k + '"' + (mode === k ? ' checked' : '') + (live ? ' data-live="1"' : '') + '><span><b>' + title + '</b><span class="small muted">' + text + '</span></span></label>';
    return '<fieldset class="picks"><legend>Should the Lab tidy the data?</legend>' +
      opt('clean', 'Yes, tidy it (suggested)', 'Leaves out prices that are almost certainly mistakes, and corrects missed share splits.') +
      opt('raw', 'No, use it exactly as EODHD APIs sends it', 'Mistakes stay in, and can make a test look far better or worse than it should.') +
      '</fieldset><p class="small">The original prices are always kept, so you can change this at any time without downloading again. <a href="#tidying">See what tidying does</a></p>';
  }

  function progress(s) {
    const pct = s.total ? Math.floor(s.done / s.total * 100) : 0;
    const what = s.stage === 'updating' ? 'days' : 'companies';
    return '<b>' + (STAGE[s.stage] || 'Working') + '…</b>' +
      (s.total && s.stage !== 'tidying' ? '<div class="bar" role="progressbar" aria-label="Progress" aria-valuenow="' + pct + '" aria-valuemin="0" aria-valuemax="100"><i style="width:' + pct + '%"></i></div><p class="small">' + n(s.done) + ' of ' + n(s.total) + ' ' + what + ' (' + pct + '%)</p>' : '');
  }

  async function page(ctx) {
    clearTimeout(timer);
    const s = await Api.call('GET', '/data');
    const key = await Store.getSetting(ctx.owner, 'eodhd_key', ''), plan = await Store.getSetting(ctx.owner, 'eodhd_plan', null);
    let h = head;
    if (s.error) h += '<div class="alert">' + esc(s.error) + '</div>';
    if (s.busy) {
      timer = setTimeout(poll, 1500);
      return h + '<section class="card guide-card" id="job"><div id="job-now" class="stack">' + progress(s) + '</div><p class="small muted">Keep the Lab open. You can use other pages while this runs. If you stop, your progress is saved.</p><div class="row"><button class="btn-ghost" type="button" id="data-stop">Stop for now</button></div></section>';
    }
    if (s.ready) {
      const r = s.report;
      return h + '<section class="card guide-card"><div class="row"><span class="badge-real"><span class="dot ok"></span>Ready</span><span class="small">Prices up to ' + fdate(s.as_of) + '</span></div>' +
        '<div class="kpis"><div class="kpi"><span class="eyebrow">Companies</span><span class="kpi-val">' + n(s.companies) + '</span></div><div class="kpi"><span class="eyebrow">Daily prices</span><span class="kpi-val">' + n(r.total) + '</span></div><div class="kpi"><span class="eyebrow">Space used</span><span class="kpi-val">' + n(s.size_mb) + ' MB</span></div></div>' +
        choice(s.mode, true) + '<div id="data-msg"></div><div class="row"><a class="btn" href="#backtest">Test an idea</a><a class="btn-ghost" href="#practice">Practice account</a>' +
        (key ? '<button class="btn-ghost" type="button" data-job="update">Get the latest prices</button>' : '') + '<button class="btn-ghost" type="button" id="data-delete">Delete price history</button></div></section>';
    }
    if (!key) return h + '<section class="card soon"><p>First connect your EODHD APIs account.</p><div class="row"><a class="btn" href="#connect">Show me how</a></div></section>';
    if (plan === 'free') return h + '<section class="card guide-card"><div class="warnbox"><b>The full history needs a paid EODHD APIs plan.</b> Your free plan has 1 year of prices and 20 requests a day. The plan to look for is <b>EOD Historical Data: All World</b>.</div>' +
      '<div class="row"><a class="btn" href="' + esc(Api.cfg.eodhdPricingUrl) + '" rel="noopener sponsored" target="_blank">See plans on EODHD APIs</a><a class="btn-ghost" href="#connect">I’ve upgraded</a></div><p class="small muted">This is an affiliate link: Fetchlake may earn a commission if you subscribe.</p></section>';
    return h + '<section class="card guide-card">' + (s.saved ? '<p><b>' + n(s.saved) + ' of ' + n(s.companies) + ' companies are saved.</b> Carry on where you left off.</p>' :
      '<ul class="plain"><li><b>Time:</b> usually 30 to 60 minutes, once. After that, getting the latest prices is quick.</li><li><b>Space:</b> allow 5 GB of free disk space.</li><li><b>EODHD APIs requests:</b> about 11,500 of the 100,000 you get each day.</li></ul>') +
      choice(s.mode, false) + '<div id="data-msg"></div><div class="row"><button class="btn" type="button" data-job="download">' + (s.saved ? 'Carry on' : 'Download price history') + '</button></div></section>';
  }

  async function poll() {
    if (location.hash !== '#prices') return;
    try {
      const s = await Api.call('GET', '/data');
      const box = document.querySelector('#job-now');
      if (!s.busy || !box) return root.Lab.route();
      box.innerHTML = progress(s);
    } catch (e) { /* try again next time */ }
    timer = setTimeout(poll, 1500);
  }

  async function notes() {
    const [t, s] = await Promise.all([Api.call('GET', '/data/notes'), Api.call('GET', '/data')]);
    const c = s.report;
    const row = (r, count) => '<tr><td><b>' + esc(r[1]) + '</b><br><span class="small muted">' + esc(r[2]) + '</span></td>' + (c ? '<td class="num">' + n(count) + '</td>' : '') + '</tr>';
    const table = (title, last, rows) => '<section class="card table-card"><div class="section-title"><h2>' + title + '</h2></div><table class="notes-table"><thead><tr><th>Rule</th>' + (c ? '<th class="num">' + last + '</th>' : '') + '</tr></thead><tbody>' + rows + '</tbody></table></section>';
    return '<a href="#prices" class="small">← Price history</a><div class="page-head"><div><h1>How tidying works</h1><p class="sub">Price data always has some mistakes. One wrong price can turn a poor idea into a fake winner, so the Lab looks for them.</p></div></div><div class="stack notes-page">' +
      (c ? '<div class="tip">In your data, tidying left out <b>' + n(c.left_out) + '</b> of ' + n(c.total) + ' daily prices.' + (s.mode === 'raw' ? ' <b>Tidying is off</b>, so your tests still use them.' : '') + '</div>' : '') +
      table('Prices left out', 'In your data', t.rules.map((r) => row(r, c && c.rules[r[0]])).join('')) +
      table('Prices corrected', 'In your data', row(t.fix, c && c.missed_split)) +
      table('Unusual, but kept', 'In your data', row(t.kept, c && c.big_move)) +
      '<section class="card"><h2 class="panel-title">Why you might not want it</h2><ul class="plain"><li>You’d rather check and tidy the data yourself.</li><li>You want to compare with another tool that uses the same EODHD APIs prices.</li><li>You want to see how much the mistakes matter. Run a test both ways and compare.</li></ul><p class="small">Tidying can’t find every mistake. If a result looks too good to be true, check the trades behind it.</p></section></div>';
  }

  document.addEventListener('change', async (e) => {
    if (e.target.name === 'mode' && e.target.dataset.live) {
      await Api.call('POST', '/data/mode', null, { mode: e.target.value });
      document.querySelector('#data-msg').innerHTML = '<div class="flash">Saved. New tests will use ' + (e.target.value === 'clean' ? 'the tidied prices.' : 'the prices exactly as sent.') + '</div>';
    }
  });
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    const msg = document.querySelector('#data-msg');
    try {
      if (b.dataset.job) {
        b.disabled = true;
        const mode = document.querySelector('input[name=mode]:checked');
        await Api.call('POST', '/data/start', { 'X-EODHD-Key': await Store.getSetting('local', 'eodhd_key', '') }, { kind: b.dataset.job, mode: mode ? mode.value : null });
        if (location.hash === '#prices') root.Lab.route(); else location.hash = 'prices';
      } else if (b.id === 'data-stop') {
        b.disabled = true; b.textContent = 'Stopping…';
        await Api.call('POST', '/data/stop');
      } else if (b.id === 'data-delete') {
        if (!root.confirm('Delete the downloaded price history from this computer? Your saved tests are kept. To test more ideas you’d need to download it again.')) return;
        await Api.call('POST', '/data/delete');
        root.Lab.route();
      }
    } catch (err) {
      b.disabled = false;
      if (msg) msg.innerHTML = '<div class="alert">' + esc(err.message) + '</div>';
    }
  });

  root.Lab = Object.assign(root.Lab, { History: { page, notes } });
})(this);
