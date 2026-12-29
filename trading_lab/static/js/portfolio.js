// Works out an experiment's fills, positions, cash and value over time from its decisions and prices.
// Price rule (decided in Phase 0): an order fills at the NEXT trading day's OPEN, using unadjusted prices.
// Step 1 note: positions use average cost. Step 2 replaces this with the JS port of app/paper.py
// (FIFO parcels, brokerage tiers, CGT dates), tested against the Python version.
(function (root) {
  'use strict';
  let F;

  // Last row on or before `date` (binary search; rows are sorted by date).
  function rowOnOrBefore(rows, date) {
    let lo = 0, hi = rows.length - 1, hit = null;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (rows[mid].date <= date) { hit = rows[mid]; lo = mid + 1; } else hi = mid - 1;
    }
    return hit;
  }
  function rowAfter(rows, date) {
    let lo = 0, hi = rows.length - 1, hit = null;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (rows[mid].date > date) { hit = rows[mid]; hi = mid - 1; } else lo = mid + 1;
    }
    return hit;
  }

  /**
   * exp: { start_cents, started, ended?, benchmark }
   * trades: [{ decided, side, code, qty, fees_cents, why }]
   * prices: { CODE: [{ date, open, close }] } sorted by date
   * asOf: last date to value at (ISO)
   */
  function build(exp, trades, prices, asOf) {
    const end = exp.ended && exp.ended < asOf ? exp.ended : asOf;
    const due = [], pending = [], cancelled = [];
    for (const t of trades) {
      const next = prices[t.code] ? rowAfter(prices[t.code], t.decided) : null;
      if (next && next.date <= end) due.push(Object.assign({}, t, { fill_date: next.date, price: next.open }));
      else pending.push(t);
    }
    due.sort((a, b) => (a.fill_date < b.fill_date ? -1 : a.fill_date > b.fill_date ? 1 : 0));

    // Replay fills once, remembering the cash and holdings after each fill date.
    let cash = exp.start_cents, lowestCash = cash;
    const hold = {}; // code -> { qty, cost, first }
    const closed = []; // days held for positions that were sold out
    const fills = [];
    for (const f of due) {
      const h = hold[f.code] || (hold[f.code] = { qty: 0, cost: 0, first: f.fill_date });
      // A plan can say "spend 22% of the starting money" (weight, sized on the decision day's close)
      // or "sell all", instead of a number of shares.
      if (f.qty == null && f.weight != null) {
        const seen = rowOnOrBefore(prices[f.code], f.decided) || { close: f.price };
        f.qty = Math.floor(f.weight * exp.start_cents / seen.close);
      }
      if (f.qty == null && f.all) f.qty = h.qty;
      if (f.side === 'sell') f.qty = Math.min(f.qty, h.qty);
      // Cash never goes below $0: a buy it can't pay for at the open is cancelled (as in app/paper.py).
      if (!f.qty || (f.side === 'buy' && f.qty * f.price + f.fees_cents > cash)) { cancelled.push(f); continue; }
      fills.push(f);
      if (f.side === 'buy') {
        if (h.qty === 0) h.first = f.fill_date;
        cash -= f.qty * f.price + f.fees_cents;
        h.qty += f.qty; h.cost += f.qty * f.price;
      } else {
        const avg = h.qty ? h.cost / h.qty : 0;
        cash += f.qty * f.price - f.fees_cents;
        h.qty -= f.qty; h.cost -= avg * f.qty;
        if (h.qty <= 0) { closed.push(F.daysBetween(h.first, f.fill_date)); h.qty = 0; h.cost = 0; }
      }
      lowestCash = Math.min(lowestCash, cash);
    }

    const positions = Object.entries(hold).filter(([, h]) => h.qty > 0).map(([code, h]) => {
      const last = rowOnOrBefore(prices[code], end).close;
      const avg = Math.round(h.cost / h.qty);
      return { code, qty: h.qty, avg, last, value: h.qty * last, pl: h.qty * last - Math.round(h.cost),
        chg: (last - avg) / avg * 100, first: h.first, days: F.daysBetween(h.first, end) };
    });
    const invested = positions.reduce((s, p) => s + p.value, 0);
    const value = cash + invested;

    // Value on every trading day of the benchmark, from the start to the end.
    const bench = prices[exp.benchmark] || [];
    const days = bench.filter((r) => r.date >= exp.started && r.date <= end).map((r) => r.date);
    const series = [];
    let fi = 0, c = exp.start_cents;
    const q = {};
    for (const d of days) {
      while (fi < fills.length && fills[fi].fill_date <= d) {
        const f = fills[fi++];
        c += f.side === 'buy' ? -(f.qty * f.price + f.fees_cents) : f.qty * f.price - f.fees_cents;
        q[f.code] = (q[f.code] || 0) + (f.side === 'buy' ? f.qty : -f.qty);
      }
      let v = c;
      for (const code in q) if (q[code]) v += q[code] * rowOnOrBefore(prices[code], d).close;
      series.push({ date: d, value: v });
    }
    const b0 = days.length ? rowOnOrBefore(bench, days[0]).close : 0;
    const benchSeries = days.map((d) => ({ date: d, pct: b0 ? (rowOnOrBefore(bench, d).close / b0 - 1) * 100 : 0 }));

    let peak = -Infinity, dd = 0;
    for (const s of series) { peak = Math.max(peak, s.value); dd = Math.min(dd, (s.value - peak) / peak * 100); }
    const held = closed.concat(positions.map((p) => p.days));
    const prevDay = series.length > 1 ? series[series.length - 2].value : value;

    return {
      end, fills, pending, cancelled, positions, cash, invested, value, lowestCash,
      ret: (value - exp.start_cents) / exp.start_cents * 100,
      benchRet: benchSeries.length ? benchSeries[benchSeries.length - 1].pct : 0,
      series, benchSeries, drawdown: dd,
      avgHold: held.length ? Math.round(held.reduce((s, n) => s + n, 0) / held.length) : 0,
      runningDays: F.daysBetween(exp.started, end),
      dayChange: value - prevDay,
    };
  }

  const P = { build, rowOnOrBefore, rowAfter };
  if (typeof module !== 'undefined' && module.exports) { F = require('./format.js'); module.exports = P; }
  else { F = root.Lab.F; root.Lab = Object.assign(root.Lab, { Portfolio: P }); }
})(this);
