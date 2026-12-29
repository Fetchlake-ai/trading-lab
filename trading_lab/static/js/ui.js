// Small drawing helpers shared by the pages: sparklines, the performance chart, share badges, cards.
(function (root) {
  'use strict';
  const { F } = root.Lab;
  const { esc, money, pct, cls, arrow } = F;

  const symbol = (code) => '<span class="sym"><i>' + esc(code.slice(0, 3)) + '</i>' + esc(code) + '</span>';

  // values: numbers (percent). Coloured by the last value.
  function spark(id, values, W = 120, H = 40) {
    if (values.length < 2) return '<svg class="spark" aria-hidden="true"></svg>';
    const n = values.length, lo = Math.min(...values, 0), hi = Math.max(...values, 0);
    const X = (i) => 1 + (W - 2) * i / (n - 1), Y = (v) => 3 + (H - 6) * (hi - v) / ((hi - lo) || 1);
    const d = values.map((v, i) => (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1)).join(' ');
    const col = values[n - 1] >= 0 ? 'var(--up)' : 'var(--down)', gid = 'sg-' + id;
    return '<svg class="spark" viewBox="0 0 ' + W + ' ' + H + '" aria-hidden="true"><defs><linearGradient id="' + gid + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="' + col + '" stop-opacity="0.28"/><stop offset="1" stop-color="' + col + '" stop-opacity="0"/></linearGradient></defs>' +
      '<line x1="0" x2="' + W + '" y1="' + Y(0) + '" y2="' + Y(0) + '" stroke="var(--line)" stroke-dasharray="2 3"/>' +
      '<path d="' + d + ' L' + X(n - 1) + ' ' + H + ' L' + X(0) + ' ' + H + 'Z" fill="url(#' + gid + ')"/>' +
      '<path d="' + d + '" fill="none" stroke="' + col + '" stroke-width="1.6"/><circle cx="' + X(n - 1) + '" cy="' + Y(values[n - 1]) + '" r="2.5" fill="' + col + '"/></svg>';
  }

  // A: [{date, pct}] experiment, B: [{date, pct}] benchmark (same dates).
  function perfChart(A, B) {
    const n = A.length;
    if (n < 2) return '<div class="chart-empty">The chart starts after the first full trading day.</div>';
    const all = A.map((p) => p.pct).concat(B.map((p) => p.pct), [0]);
    const lo = Math.floor(Math.min(...all) - 0.5), hi = Math.ceil(Math.max(...all) + 0.5);
    const W = 800, Ht = 300, L = 48, R = 12, T = 12, Bm = 28;
    const X = (i) => L + (W - L - R) * i / (n - 1), Y = (v) => T + (Ht - T - Bm) * (hi - v) / (hi - lo);
    const path = (s) => s.map((p, i) => (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(p.pct).toFixed(1)).join(' ');
    let ticks = '';
    const step = Math.max(1, Math.ceil((hi - lo) / 5));
    for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
      ticks += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(v) + '" y2="' + Y(v) + '" stroke="var(--' + (v === 0 ? 'line' : 'grid') + ')" stroke-width="1"' + (v === 0 ? ' stroke-dasharray="4 4"' : '') + ' vector-effect="non-scaling-stroke"/>' +
        '<text x="' + (L - 8) + '" y="' + (Y(v) + 4) + '" text-anchor="end">' + (v > 0 ? '+' : '') + v + '%</text>';
    }
    const xl = [0, Math.floor((n - 1) / 2), n - 1].map((i, k) => '<text x="' + X(i) + '" y="' + (Ht - 6) + '" text-anchor="' + ['start', 'middle', 'end'][k] + '">' + F.fdate(A[i].date) + '</text>').join('');
    const end = A[n - 1].pct;
    return '<svg viewBox="0 0 ' + W + ' ' + Ht + '" preserveAspectRatio="none" role="img" aria-label="Return over time: experiment ' + pct(end) + ', benchmark ' + pct(B[n - 1].pct) + '">' + ticks + xl +
      '<defs><linearGradient id="perf-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--accent)" stop-opacity="0.3"/><stop offset="1" stop-color="var(--accent)" stop-opacity="0"/></linearGradient></defs>' +
      '<path d="' + path(A) + ' L' + X(n - 1) + ' ' + (Ht - Bm) + ' L' + X(0) + ' ' + (Ht - Bm) + 'Z" fill="url(#perf-fill)"/>' +
      '<path d="' + path(B) + '" fill="none" stroke="var(--faint)" stroke-width="1.6" stroke-dasharray="5 5" vector-effect="non-scaling-stroke"/>' +
      '<path d="' + path(A) + '" fill="none" stroke="var(--accent)" stroke-width="2.2" vector-effect="non-scaling-stroke"/>' +
      '<circle cx="' + X(n - 1) + '" cy="' + Y(end) + '" r="4.5" fill="var(--accent)" stroke="var(--panel)" stroke-width="2"/></svg>';
  }

  // Example experiments say whether they're on made-up or real prices.
  const exampleTag = (x, r) => (!x.is_demo ? '' : r.priced === 'demo' ? '<span class="tag demo">Demo data</span>' : '<span class="tag">Example</span>');
  const statusPill = (x) => (x.status === 'running' ? '<span class="status"><span class="dot run"></span>Running</span>' : '<span class="status done">Completed</span>');

  // x: experiment, r: Portfolio.build result
  function card(x, r) {
    const chips = r.positions.length
      ? r.positions.map((p) => '<span class="chip">' + esc(p.code) + ' <span class="' + cls(p.chg) + '">' + pct(p.chg) + '</span></span>').join('')
      : '<span class="muted small">No shares held' + (x.status === 'completed' ? ' (finished)' : '') + '</span>';
    return '<a class="card xcard" href="#exp-' + esc(x.id) + '">' +
      '<div class="xcard-top"><span class="xcard-title">' + esc(x.title) + '</span>' + statusPill(x) + '</div>' +
      '<div class="row"><span class="xcard-meta">' + esc(x.model) + ' · ' + esc(x.market) + '</span>' + exampleTag(x, r) + '</div>' +
      '<div class="xcard-quote"><div class="xcard-money"><span class="bal">' + money(r.value) + '</span><span class="from">from ' + money(x.start_cents) + '</span></div>' +
      spark(x.id, r.series.map((s) => (s.value / x.start_cents - 1) * 100)) + '</div>' +
      '<div class="row"><span class="delta ' + cls(r.ret) + '">' + arrow(r.ret) + ' ' + pct(r.ret) + '</span><span class="small muted">vs benchmark <span class="mono ' + cls(r.benchRet) + '">' + pct(r.benchRet) + '</span></span></div>' +
      '<p class="xcard-approach">' + esc(x.approach) + '</p>' +
      '<div class="chips">' + chips + '</div>' +
      '<div class="xcard-stats"><div><span>Worst fall</span><span class="' + cls(r.drawdown) + '">' + pct(r.drawdown) + '</span></div><div><span>Avg hold</span><span>' + r.avgHold + 'd</span></div><div><span>Running</span><span>' + r.runningDays + 'd</span></div></div>' +
      '<div class="xcard-foot"><span class="nfa">Simulated. Not financial advice.</span></div></a>';
  }

  root.Lab = Object.assign(root.Lab, { UI: { symbol, spark, perfChart, card, statusPill, exampleTag } });
})(this);
