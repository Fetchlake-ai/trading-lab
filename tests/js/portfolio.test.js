// Run with: node --test "tests/js/*.test.js"
// Checks the browser's money maths and the demo experiments, without a browser.
const test = require('node:test');
const assert = require('node:assert/strict');
const F = require('../../trading_lab/static/js/format.js');
const D = require('../../trading_lab/static/js/demo.js');
const P = require('../../trading_lab/static/js/portfolio.js');

const row = (date, open, close) => ({ date, open, close });
// Thu 3 Dec to Tue 8 Dec 2026: the weekend (5–6 Dec) has no prices.
const XYZ = [row('2026-12-03', 1000, 1010), row('2026-12-04', 1020, 1030), row('2026-12-07', 1100, 1090), row('2026-12-08', 1080, 1200)];
const exp = { start_cents: 100000, started: '2026-12-03', benchmark: 'XYZ' };
const buy = (decided, qty, fees = 500) => ({ decided, side: 'buy', code: 'XYZ', qty, fees_cents: fees });
const sell = (decided, qty, fees = 500) => ({ decided, side: 'sell', code: 'XYZ', qty, fees_cents: fees });

test('an order fills at the next trading day’s open', () => {
  const r = P.build(exp, [buy('2026-12-03', 10)], { XYZ }, '2026-12-08');
  assert.equal(r.fills[0].fill_date, '2026-12-04');
  assert.equal(r.fills[0].price, 1020);
});

test('a Friday decision fills on Monday, skipping the weekend', () => {
  const r = P.build(exp, [buy('2026-12-04', 10)], { XYZ }, '2026-12-08');
  assert.equal(r.fills[0].fill_date, '2026-12-07');
  assert.equal(r.fills[0].price, 1100);
});

test('an order with no next trading day yet is waiting, not filled', () => {
  const r = P.build(exp, [buy('2026-12-08', 10)], { XYZ }, '2026-12-08');
  assert.equal(r.fills.length, 0);
  assert.equal(r.pending.length, 1);
  assert.equal(r.value, 100000);
});

test('cash, value and return are exact whole cents, brokerage included', () => {
  const r = P.build(exp, [buy('2026-12-03', 10), sell('2026-12-07', 4)], { XYZ }, '2026-12-08');
  // buy 10 @ 1020 + 500 fee = 10700 out; sell 4 @ 1080 − 500 fee = 3820 in
  assert.equal(r.cash, 100000 - 10700 + 3820);
  assert.equal(r.positions[0].qty, 6);
  assert.equal(r.value, r.cash + 6 * 1200);
  assert.ok(Number.isInteger(r.cash) && Number.isInteger(r.value));
  assert.equal(r.ret, (r.value - 100000) / 100000 * 100);
});

test('the value series follows the fills day by day', () => {
  const r = P.build(exp, [buy('2026-12-03', 10)], { XYZ }, '2026-12-08');
  assert.deepEqual(r.series.map((s) => s.value), [100000, 100000 - 10700 + 10300, 100000 - 10700 + 10900, 100000 - 10700 + 12000]);
});

test('demo prices are the same every time (seeded), and only on weekdays', () => {
  const a = D.walk('BHP', '2026-12-02'), b = D.walk('BHP', '2026-12-02');
  assert.deepEqual(a, b);
  assert.ok(a.every((r) => F.isWeekday(r.date)));
  assert.equal(a[0].date, D.START);
});

test('every demo experiment fills all its trades and never goes below $0 cash', () => {
  const end = '2026-12-02', prices = {};
  for (const c of D.codes()) prices[c] = D.walk(c, end);
  for (const e of D.EXPERIMENTS) {
    const r = P.build(e, e.trades, prices, end);
    assert.equal(r.pending.length, 0, e.demo_key);
    assert.ok(r.lowestCash >= 0, e.demo_key + ' cash went below $0');
    assert.ok(r.series.length > 20, e.demo_key);
  }
});

test('the finished demo stops counting at its end date and holds nothing', () => {
  const prices = {};
  for (const c of D.codes()) prices[c] = D.walk(c, '2027-03-01');
  const div = D.EXPERIMENTS.find((e) => e.demo_key === 'div');
  const r = P.build(div, div.trades, prices, '2027-03-01');
  assert.equal(r.end, '2026-11-30');
  assert.equal(r.positions.length, 0);
});

test('money formatting', () => {
  assert.equal(F.money(1031240), '$10,312.40');
  assert.equal(F.money(1000000), '$10,000');
  assert.equal(F.moneyDelta(-2800), '−$28.00');
  assert.equal(F.pct(3.14), '+3.1%');
  assert.equal(F.pct(-0.04), '0.0%');
});

test('a buy can spend a share of the starting money, sized on the decision day’s close', () => {
  // 25% of $1,000 = $250; close on 3 Dec is $10.10 → 24 shares, filled at the 4 Dec open ($10.20)
  const r = P.build(exp, [{ decided: '2026-12-03', side: 'buy', code: 'XYZ', weight: 0.25, fees_cents: 500 }], { XYZ }, '2026-12-08');
  assert.equal(r.fills[0].qty, 24);
  assert.equal(r.cash, 100000 - 24 * 1020 - 500);
});

test('"sell all" sells whatever is held at the time', () => {
  const r = P.build(exp, [buy('2026-12-03', 10), { decided: '2026-12-04', side: 'sell', code: 'XYZ', all: true, fees_cents: 500 }], { XYZ }, '2026-12-08');
  assert.equal(r.fills[1].qty, 10);
  assert.equal(r.positions.length, 0);
});

test('a buy the cash can’t cover at the open is cancelled, so cash never goes below $0', () => {
  const r = P.build(exp, [buy('2026-12-03', 90), buy('2026-12-04', 10)], { XYZ }, '2026-12-08');
  // 90 @ $10.20 + $5 = $923; then 10 @ $11.00 + $5 = $115 > $77 left → cancelled
  assert.equal(r.fills.length, 1);
  assert.equal(r.cancelled.length, 1);
  assert.ok(r.cash >= 0);
});

test('the demos need only codes the made-up prices have, plus the index', () => {
  const codes = D.neededCodes();
  assert.ok(codes.includes('STW') && codes.includes('XJO') && !codes.includes('IOZ'));
  for (const c of codes) assert.ok(D.SERIES[c], c);
});
