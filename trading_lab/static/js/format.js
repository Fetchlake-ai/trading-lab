// Number, money and date formatting. Money is always whole cents (integers), never floats of dollars.
(function (root) {
  'use strict';
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const sign = (n) => (n > 0 ? '+' : n < 0 ? '−' : '');
  // $10,312 when whole dollars, otherwise $10,312.40.
  const money = (c) => (c < 0 ? '−' : '') + '$' + (Math.abs(c) / 100).toLocaleString('en-AU', { minimumFractionDigits: c % 100 ? 2 : 0, maximumFractionDigits: 2 });
  const money2 = (c) => (c < 0 ? '−' : '') + '$' + (Math.abs(c) / 100).toLocaleString('en-AU', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const moneyDelta = (c) => sign(c) + money2(Math.abs(c));
  const pct = (p) => sign(Math.round(p * 10)) + Math.abs(p).toFixed(1) + '%';
  const pct2 = (p) => sign(Math.round(p * 100)) + Math.abs(p).toFixed(2) + '%';
  const cls = (p) => (p > 0 ? 'up' : p < 0 ? 'down' : 'muted');
  const arrow = (p) => (p > 0 ? '▲' : p < 0 ? '▼' : '•');

  // Dates are ISO strings (YYYY-MM-DD) in Sydney time, compared as text.
  const fdate = (iso) => { const [y, m, d] = iso.split('-').map(Number); return d + ' ' + MONTHS[m - 1] + ' ' + y; };
  const toIso = (d) => d.toISOString().slice(0, 10);
  const addDays = (iso, n) => { const d = new Date(iso + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return toIso(d); };
  const daysBetween = (a, b) => Math.round((Date.parse(b + 'T00:00:00Z') - Date.parse(a + 'T00:00:00Z')) / 86400000);
  const isWeekday = (iso) => { const w = new Date(iso + 'T00:00:00Z').getUTCDay(); return w !== 0 && w !== 6; };
  // Today's date in Sydney, where the ASX is.
  const sydneyToday = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Australia/Sydney' }).format(new Date());

  const F = { esc, money, money2, moneyDelta, pct, pct2, cls, arrow, fdate, addDays, daysBetween, isWeekday, sydneyToday };
  if (typeof module !== 'undefined' && module.exports) module.exports = F;
  else root.Lab = Object.assign(root.Lab || {}, { F });
})(this);
