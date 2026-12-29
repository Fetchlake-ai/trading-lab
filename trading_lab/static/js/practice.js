// The Practice account page: pretend money, real prices. The sums are done by practice.py.
(function (root) {
  'use strict';
  const { Api, F, UI } = root.Lab;
  const { esc, fdate, pct, cls } = F;
  const $ = (s) => document.querySelector(s);
  const money = (v) => F.money2(Math.round(v * 100));
  const price = (v) => '$' + v.toLocaleString('en-AU', { minimumFractionDigits: 2, maximumFractionDigits: 3 });
  const n = (v) => v.toLocaleString('en-AU');
  const head = (sub) => '<div class="page-head"><div><h1>Practice account</h1><p class="sub">' + sub + '</p></div></div>';
  const RULES = '<ul class="plain small"><li>You use pretend money and real prices. No real orders are ever placed.</li><li>An order fills at the opening price on the next trading day after you place it.</li><li>The Lab only learns that price once you get the latest prices, usually the evening of that day or later.</li><li>Brokerage and Australian-dollar dividends are included. Tax isn’t.</li></ul>';
  const STATUS = { waiting: 'Waiting', filled: 'Filled', cancelled: 'Cancelled' };

  async function page() {
    const d = await Api.call('GET', '/practice'), a = d.account;
    if (!d.ready) return head('Trade with pretend money and real prices.') + '<section class="card soon"><p>' + (d.busy ? 'Your prices are being updated. Your account will be back when that’s finished.' : 'You need the price history first.') + '</p><div class="row"><a class="btn" href="#prices">' + (d.busy ? 'See how it’s going' : 'Set up price history') + '</a></div></section>';
    if (!a) {
      return head('Trade with pretend money and real prices.') + '<section class="card guide-card"><form id="practice-open" class="qa"><div class="field"><label for="p-cash">How much pretend money do you want to start with, in $?</label><input id="p-cash" type="number" min="1000" max="10000000" step="any" value="10000"></div><div id="p-msg"></div><div class="row"><button class="btn" type="submit">Open my practice account</button></div></form><h2 class="panel-title">How it works</h2>' + RULES + '</section>' + ideas(d);
    }
    const waiting = a.orders.filter((o) => o.status === 'waiting'), past = a.orders.filter((o) => o.status !== 'waiting');
    const box = (l, v, s) => '<div class="kpi"><span class="eyebrow">' + l + '</span><span class="kpi-val">' + v + '</span><span class="small muted">' + s + '</span></div>';
    const A = a.days.map((x) => ({ date: x.day, pct: (x.value / a.start_cash - 1) * 100 })), B = a.days.map((x) => ({ date: x.day, pct: (x.bench - 1) * 100 }));
    const table = (cols, rows) => '<div class="scroll-x"><table class="tbl-min"><thead><tr>' + cols.map((c) => '<th' + (c[0] === '#' ? ' class="num">' + c.slice(1) : '>' + c) + '</th>').join('') + '</tr></thead><tbody>' + rows.join('') + '</tbody></table></div>';
    const card = (title, body, side) => '<section class="card table-card"><div class="section-title"><h2>' + title + '</h2>' + (side ? '<span class="small muted">' + side + '</span>' : '') + '</div>' + body + '</section>';

    let h = head('Prices up to ' + fdate(d.as_of) + '. <button class="linkish" type="button" data-job="update">Get the latest prices</button>') + '<div id="data-msg"></div>' +
      '<div class="kpis">' + box('Account value', money(a.value), 'started with ' + money(a.start_cash)) + box('Result so far', pct(a.pct), 'index fund ' + (a.bench_pct === null ? '–' : pct(a.bench_pct))) + box('Cash', money(a.cash), 'not invested') + box('Shares held', n(a.holdings.length), waiting.length + (waiting.length === 1 ? ' order' : ' orders') + ' waiting') + '</div>' +
      '<div class="workspace"><div class="stack"><section class="card"><h2 class="panel-title">Your account compared with an index fund</h2><div class="legend" style="margin-bottom:6px"><span><i class="key-solid"></i>Your account</span><span><i class="key-dash"></i>ASX 200 index fund (STW), with dividends</span></div><div class="chart">' + UI.perfChart(A, B) + '</div></section>';
    if (waiting.length) h += card('Waiting to fill', table(['Share', 'Order', '#Number', '#About', ''], waiting.map((o) => '<tr><td>' + UI.symbol(o.code) + '</td><td>' + (o.side === 'buy' ? 'Buy' : 'Sell') + '<br><span class="small muted">placed ' + fdate(o.placed) + '</span></td><td class="num">' + n(o.qty) + '</td><td class="num">' + (o.estimate ? money(o.estimate) : '–') + '</td><td><button class="btn-ghost" type="button" data-cancel="' + o.id + '">Cancel</button></td></tr>')), 'at the next open');
    h += card('Your shares', a.holdings.length ? table(['Share', '#Number', '#Paid', '#Last price', '#Worth now', '#Profit or loss', ''], a.holdings.map((x) => { const g = x.value - x.cost; return '<tr><td>' + UI.symbol(x.code) + '<br><span class="small muted">' + esc(x.name) + (x.listed ? '' : ' (no longer on the ASX)') + '</span></td><td class="num">' + n(x.qty) + '</td><td class="num">' + money(x.cost) + '</td><td class="num">' + (x.price ? price(x.price) : '–') + '</td><td class="num">' + money(x.value) + '</td><td class="num ' + cls(g) + '">' + pct(g / x.cost * 100) + '</td><td><button class="btn-ghost" type="button" data-sell="' + esc(x.code) + '" data-qty="' + x.qty + '">Sell</button></td></tr>'; })) : '<p class="muted small pad">You don’t hold any shares yet.</p>');
    if (past.length) h += card('Past orders', '<div class="trades">' + table(['Date', 'Order', '#Price', '#Brokerage', '#Profit or loss', 'Note'], past.map((o) => '<tr><td>' + fdate(o.filled || o.placed) + '</td><td>' + (o.side === 'buy' ? 'Buy ' : 'Sell ') + n(o.qty) + ' ' + esc(o.code) + (o.status === 'filled' ? '' : '<br><span class="small muted">' + STATUS[o.status] + ': ' + esc(o.reason || '') + '</span>') + '</td><td class="num">' + (o.price ? price(o.price) : '–') + '</td><td class="num">' + (o.fee ? money(o.fee) : '–') + '</td><td class="num ' + cls(o.profit || 0) + '">' + (o.profit === null ? '–' : money(o.profit)) + '</td><td class="small wrap">' + esc(o.note || '') + '</td></tr>')) + '</div>');
    if (a.events.length) h += card('Dividends and splits', table(['Date', 'What happened', '#Cash'], a.events.map((e) => '<tr><td>' + fdate(e.day) + '</td><td class="wrap">' + esc(e.text) + '</td><td class="num">' + (e.amount === null ? '–' : money(e.amount)) + '</td></tr>')));
    h += '</div><div class="stack"><section class="card" id="order-card"><h2 class="panel-title">Place a practice order</h2><form id="order-form" class="qa">' +
      '<div class="field"><label for="o-side">Buy or sell?</label><select id="o-side"><option value="buy">Buy</option><option value="sell">Sell</option></select></div>' +
      '<div class="field"><label for="o-code">ASX code</label><input id="o-code" type="text" maxlength="6" autocomplete="off" spellcheck="false" required></div>' +
      '<div class="field"><label for="o-qty">How many shares?</label><input id="o-qty" type="number" min="1" step="1" required></div><p class="small muted" id="o-quote" aria-live="polite">Type a code to see its last price.</p>' +
      '<div class="field"><label for="o-note">Why? (optional, for your own records)</label><input id="o-note" type="text" maxlength="300"></div><div id="p-msg"></div><div class="row"><button class="btn" type="submit">Place practice order</button></div></form></section>' +
      '<section class="card"><h2 class="panel-title">How it works</h2>' + RULES + '<div class="row"><button class="btn-ghost" type="button" id="practice-reset">Start again</button></div></section><p class="nfa">Pretend money only. Not financial advice.</p></div></div>';
    return h + ideas(d);
  }

  const ideas = (d) => '<div class="section-title"><h2>Ideas you’re following</h2></div>' + (d.follows ? '<div id="ideas"><p class="loading">Working out how they’re going…</p></div>'
    : '<p class="small muted">After you test an idea, choose <b>Follow this idea</b> on its result. The Lab then runs the same rule on new prices, so you can see how it goes on days nobody could have known about.</p>');

  // Ideas load after the page, because the first one can take a while.
  async function after() {
    const el = $('#ideas');
    if (!el) return;
    try {
      const fs = await Api.call('GET', '/follows');
      el.innerHTML = '<div class="grid">' + fs.map((f) => '<section class="card sug"><h3>' + esc(f.name) + '</h3><p class="small muted">Since ' + fdate(f.since) + ' · ' + f.days + (f.days === 1 ? ' trading day' : ' trading days') + '</p>' +
        (f.days ? '<p><span class="kpi-val ' + cls(f.pct) + '">' + pct(f.pct) + '</span> <span class="small muted">index fund ' + (f.bench_pct === null ? '–' : pct(f.bench_pct)) + '</span></p><div class="chips">' + (f.holding.map((x) => '<span class="chip">' + esc(x.code) + '</span>').join('') || '<span class="small muted">Holding no shares</span>') + '</div>' : '<p class="small">Waiting for the first new day of prices.</p>') +
        (f.days && f.finished < 30 ? '<p class="small muted">' + f.finished + ' finished ' + (f.finished === 1 ? 'trade' : 'trades') + ' so far. Too few to judge yet.</p>' : '') +
        '<div class="row"><button class="btn-ghost" type="button" data-unfollow="' + f.id + '">Stop following</button></div></section>').join('') + '</div>';
    } catch (e) { el.innerHTML = '<div class="alert">' + esc(e.message) + '</div>'; }
  }

  let quoting = 0;
  async function quote() {
    const mine = ++quoting, code = $('#o-code').value.trim(), el = $('#o-quote');
    if (!code) { el.textContent = 'Type a code to see its last price.'; return; }
    let text;
    try {
      const q = await Api.call('GET', '/practice/quote?code=' + encodeURIComponent(code)), k = Number($('#o-qty').value);
      text = q.name + ' closed at ' + price(q.price) + ' on ' + fdate(q.day) + '.' + (k > 0 ? ' ' + n(k) + ' shares: about ' + money(k * q.price) + ', plus brokerage.' : '');
    } catch (e) { text = e.message; }
    if (mine === quoting && $('#o-quote')) $('#o-quote').textContent = text;
  }

  async function act(path, body, btn) {
    if (btn) btn.disabled = true;
    try { await Api.call('POST', path, null, body || undefined); await root.Lab.route(); return true; } catch (e) {
      if (btn) btn.disabled = false;
      const m = $('#p-msg') || $('#rule-msg') || $('#data-msg');
      if (m) m.innerHTML = '<div class="alert">' + esc(e.message) + '</div>';
    }
  }

  let wait;
  document.addEventListener('input', (e) => { if (e.target.id === 'o-code' || e.target.id === 'o-qty') { clearTimeout(wait); wait = setTimeout(quote, 250); } });
  document.addEventListener('submit', (e) => {
    const btn = e.target.querySelector('button[type=submit]');
    if (e.target.id === 'practice-open') { e.preventDefault(); act('/practice/open', { cash: Number($('#p-cash').value) }, btn); }
    if (e.target.id === 'order-form') { e.preventDefault(); act('/practice/order', { side: $('#o-side').value, code: $('#o-code').value, qty: Number($('#o-qty').value), note: $('#o-note').value }, btn); }
  });
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.cancel) act('/practice/orders/' + b.dataset.cancel + '/cancel', null, b);
    if (b.dataset.unfollow && root.confirm('Stop following this idea? Its record so far will be deleted.')) act('/follows/' + b.dataset.unfollow + '/delete', null, b);
    if (b.dataset.follow) { b.disabled = true; try { await Api.call('POST', '/follows', null, { test_id: Number(b.dataset.follow) }); location.hash = 'practice'; } catch (err) { b.disabled = false; $('#follow-msg').innerHTML = '<div class="alert">' + esc(err.message) + '</div>'; } }
    if (b.id === 'practice-reset' && root.confirm('Start again? This deletes your practice account, its orders and its history. Ideas you’re following are kept.')) act('/practice/close', null, b);
    if (b.dataset.sell) { $('#o-side').value = 'sell'; $('#o-code').value = b.dataset.sell; $('#o-qty').value = b.dataset.qty; quote(); $('#order-card').scrollIntoView({ block: 'center' }); $('#o-qty').focus(); }
  });

  root.Lab = Object.assign(root.Lab, { Practice: { page, after } });
})(this);
