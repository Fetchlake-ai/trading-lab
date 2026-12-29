// The 4 demo experiments, and MADE-UP prices for people who haven't connected real prices yet.
// Made-up prices come from a seeded random walk, so every browser gets exactly the same numbers.
// With real prices connected, the same 4 experiments are worked out on real prices instead.
// Buys say what share of the starting money to spend (`weight`); the number of shares is worked out
// from the close on the decision day, so the same plan works on made-up and real prices.
(function (root) {
  'use strict';
  const START = '2025-12-01';

  // code: [name, first close in cents (index points × 100 for indices), yearly drift, daily swing, seed]
  const SERIES = {
    XJO: ['S&P/ASX 200', 838000, 0.06, 0.008, 1, true],
    STW: ['SPDR S&P/ASX 200 ETF', 7700, 0.06, 0.008, 3],
    BHP: ['BHP Group', 4210, 0.08, 0.014, 4],
    CSL: ['CSL', 28900, 0.02, 0.012, 5],
    WES: ['Wesfarmers', 7020, 0.07, 0.011, 6],
    CBA: ['Commonwealth Bank', 15120, 0.05, 0.010, 7],
    NAB: ['National Australia Bank', 3880, 0.04, 0.010, 8],
    TLS: ['Telstra', 460, 0.03, 0.009, 9],
    WOW: ['Woolworths', 3020, 0.01, 0.010, 10],
    PLS: ['Pilbara Minerals', 290, 0.20, 0.030, 11],
    NXT: ['NextDC', 1690, 0.10, 0.020, 12],
    WTC: ['WiseTech Global', 10400, 0.05, 0.022, 13],
    FMG: ['Fortescue', 1980, 0.02, 0.018, 14],
  };

  function walk(code, end) {
    const [, first, drift, vol, seedNo] = SERIES[code];
    let seed = (seedNo * 2654435761) >>> 0;
    const rnd = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };
    const z = () => (rnd() + rnd() + rnd() + rnd() - 2) * 1.732; // roughly normal, mean 0, sd 1
    const out = [];
    let prev = first;
    for (let d = START; d <= end; d = addDays(d, 1)) {
      if (!isWeekday(d)) continue;
      const open = out.length ? Math.max(1, Math.round(prev * (1 + vol * 0.3 * z()))) : first;
      const close = out.length ? Math.max(1, Math.round(prev * Math.exp(drift / 252 + vol * z()))) : first;
      out.push({ date: d, open, close });
      prev = close;
    }
    return out;
  }

  // Every trade has a decision date; it fills at the NEXT trading day's open (the Lab's price rule).
  const B = (decided, code, weight, why) => ({ decided, side: 'buy', code, weight, fees_cents: 1000, why });
  const S = (decided, code, why) => ({ decided, side: 'sell', code, all: true, fees_cents: 1000, why });
  const EXPERIMENTS = [
    { demo_key: 'cgt', title: '12-month hold (CGT discount)', model: 'Rule-based', market: 'ASX 200', freq: 'Checks monthly',
      approach: 'Buys 4 large ASX shares and holds each past the 12-month CGT mark. Sells early only if a share falls 15%.',
      question: 'Does holding past 12 months for the CGT discount cost much return compared with selling sooner?',
      hypothesis: 'After tax, the 12-month hold does about as well as a 6-month rotation, with fewer trades.',
      start_cents: 1000000, started: '2026-04-01', status: 'running', benchmark: 'STW',
      trades: [B('2026-04-01', 'BHP', 0.22, 'Monthly check: large, liquid share'), B('2026-04-01', 'CSL', 0.22, 'Monthly check: large, liquid share'),
        B('2026-05-05', 'WES', 0.22, 'Monthly check: large, liquid share'), B('2026-06-02', 'CBA', 0.22, 'Monthly check: large, liquid share')] },
    { demo_key: 'mom', title: 'Momentum + volume', model: 'Technical', market: 'ASX 200', freq: 'Checks weekly',
      approach: 'Buys shares rising on above-average volume. Sells when the 20-day trend turns down.',
      question: 'Do rising shares with unusually high volume keep rising for a few weeks?',
      hypothesis: 'Volume-confirmed risers beat the index over 3 months, but with bigger swings.',
      start_cents: 1000000, started: '2026-08-28', status: 'running', benchmark: 'STW',
      trades: [B('2026-08-28', 'FMG', 0.24, 'Up 6% on 2× normal volume'), S('2026-09-25', 'FMG', '20-day trend turned down'),
        B('2026-10-23', 'PLS', 0.24, 'Up 9% on 3× normal volume'), B('2026-10-30', 'NXT', 0.24, 'Up 5% on 2× normal volume'),
        B('2026-11-13', 'WTC', 0.24, 'Up 7% on 2× normal volume')] },
    { demo_key: 'div', title: 'Franked dividend income', model: 'Rule-based (fundamentals)', market: 'ASX 200', freq: 'Checked quarterly',
      approach: 'Held 5 shares known for fully franked dividends for a year, then sold. (Dividends aren’t counted in the demo yet.)',
      question: 'Do high-franking dividend payers keep up with the index?',
      hypothesis: 'Price return trails the index a little; dividends would make up the gap.',
      start_cents: 1000000, started: '2025-12-02', status: 'completed', ended: '2026-11-30', benchmark: 'STW',
      trades: [B('2025-12-02', 'CBA', 0.18, 'Fully franked payer'), B('2025-12-02', 'NAB', 0.18, 'Fully franked payer'),
        B('2025-12-02', 'WES', 0.18, 'Fully franked payer'), B('2025-12-02', 'TLS', 0.18, 'Fully franked payer'),
        B('2025-12-02', 'WOW', 0.18, 'Fully franked payer'),
        S('2026-11-27', 'CBA', 'One year up'), S('2026-11-27', 'NAB', 'One year up'), S('2026-11-27', 'WES', 'One year up'),
        S('2026-11-27', 'TLS', 'One year up'), S('2026-11-27', 'WOW', 'One year up')] },
    { demo_key: 'pass', title: 'Passive ASX 200 benchmark', model: 'Buy and hold', market: 'ASX 200', freq: 'No trading',
      approach: 'Buys one ASX 200 index ETF on day one and never trades again.',
      question: 'What would doing nothing clever have returned?',
      hypothesis: 'A yardstick for the other experiments, not a test.',
      start_cents: 1000000, started: '2026-06-01', status: 'running', benchmark: 'STW',
      trades: [B('2026-06-01', 'STW', 0.95, 'Day one: buy the index')] },
  ];

  const BENCH_LABEL = { STW: 'Buy and hold an ASX 200 ETF (STW)' };

  let addDays, isWeekday;
  function init(F) { addDays = F.addDays; isWeekday = F.isWeekday; }

  // Every code the demos need, plus the index for the market strip.
  const neededCodes = () => [...new Set(EXPERIMENTS.flatMap((e) => e.trades.map((t) => t.code).concat([e.benchmark])).concat(['XJO']))];
  const D = { START, SERIES, EXPERIMENTS, BENCH_LABEL, VERSION: 2, walk, init, neededCodes, codes: () => Object.keys(SERIES) };
  if (typeof module !== 'undefined' && module.exports) { init(require('./format.js')); module.exports = D; }
  else { init(root.Lab.F); root.Lab = Object.assign(root.Lab, { Demo: D }); }
})(this);
