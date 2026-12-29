// The Backtesting pages: suggested tests, your own rule, and results.
(function (root) {
  'use strict';
  const { Api, F, UI, AiKey } = root.Lab;
  const { esc, fdate, pct, cls } = F;
  const dollars = (v) => (v < 0 ? '−$' : '$') + Math.abs(Math.round(v)).toLocaleString('en-AU');
  const PERIOD = { practice: 'Practice years, 2005 to 2022', check: 'Final check, 2023 to now' };
  const OPTS = {
    universe: { liquid: 'Shares that trade at least $1 million a day', top200: 'The 200 most-traded shares', all: 'Every share', codes: 'Only the shares I list' },
    signal: { random: 'Any share, at random', dip: 'Shares that have fallen from their recent high', momentum: 'The biggest risers over 6 months (skipping the latest month)', high: 'Shares at their highest price in a year', risers: 'The biggest risers', fallers: 'The biggest fallers', volume: 'Shares trading much more than normal' },
    look: { week: 'the past week', month: 'the past month', '3 months': 'the past 3 months', '6 months': 'the past 6 months' },
    freq: { week: 'Every week', month: 'Every month', quarter: 'Every 3 months' },
    hold_unit: { days: 'trading days', months: 'months' },
  };
  const WHY = { hold: 'Time was up', stop: 'Stop-loss', recovered: 'Back at its old high', stopped_trading: 'Stopped trading' };
  let draft = null, draftName = '';
  let idea = '', drafted = null;   // what someone typed in their own words, and what the AI made of it

  function words(r) {
    const buy = { random: 'shares picked at random', dip: 'shares at least ' + r.dip_pct + '% below their highest close in 60 days', momentum: 'the biggest risers over 6 months, skipping the latest month', high: 'shares at their highest price in a year', risers: 'the biggest risers over ' + OPTS.look[r.look], fallers: 'the biggest fallers over ' + OPTS.look[r.look], volume: 'shares trading at least ' + r.volx + ' times their normal amount' }[r.signal];
    const from = { liquid: 'shares that trade at least $1 million a day', top200: 'the 200 most-traded shares', all: 'every ASX share', codes: (r.codes || []).join(', ') }[r.universe];
    return 'Start with ' + dollars(r.cash) + '. ' + OPTS.freq[r.freq] + ', buy ' + buy + ', chosen from ' + from + '. Hold up to ' + r.top_n + ' at once. Sell each one after ' + r.hold_n + ' ' + (r.hold_n === 1 ? OPTS.hold_unit[r.hold_unit].replace(/s$/, '') : OPTS.hold_unit[r.hold_unit]) +
      (r.recover_on ? ', or sooner if it gets back to that high' : '') + (r.stop_on ? ', or if it falls ' + r.stop_pct + '% below what you paid' : '') + '.';
  }

  // Everything this person has tested. Also shown on My experiments.
  const savedTable = (t, title) => '<section class="card table-card"><div class="section-title"><h2>' + title + '</h2><span class="small muted">' + t.tried + (t.tried === 1 ? ' idea' : ' different ideas') + ' tried</span></div><div class="scroll-x"><table class="tbl-min"><thead><tr><th>Test</th><th>Years</th><th class="num">Result</th><th class="num">Index fund</th><th class="num">Worst fall</th></tr></thead><tbody>' +
        t.saved.map((s) => '<tr><td><a href="#test-' + s.id + '">' + esc(s.name) + '</a>' + (s.mode === 'raw' ? ' <span class="tag">Not tidied</span>' : '') + '</td><td>' + (s.period === 'check' ? '2023 to now' : '2005 to 2022') + '</td><td class="num ' + cls(s.total_pct) + '">' + pct(s.total_pct) + '</td><td class="num">' + (s.bench_total_pct === null ? '–' : pct(s.bench_total_pct)) + '</td><td class="num">' + pct(s.worst_fall_pct) + '</td></tr>').join('') + '</tbody></table></div></section>';

  async function page() {
    const [d, t] = await Promise.all([Api.call('GET', '/data'), Api.call('GET', '/tests')]);
    let h = '<div class="page-head"><div><h1>Test an idea before you risk money</h1><p class="sub">See how a simple rule would have gone on past ASX prices, compared with just holding an index fund.</p></div>' + (d.ready ? '<div class="row"><a class="btn" href="#new">New experiment</a><a class="btn-ghost" href="#test-new" data-blank="1">Quick test</a></div>' : '') + '</div>';
    if (!d.ready) h += '<div class="warnbox">You need the price history before you can run a test. <a href="#prices">' + (d.busy ? 'See how the download is going' : 'Set up price history') + '</a></div>';
    if (t.saved.length) {
      h += savedTable(t, 'Your results');
      if (t.tried >= 10) h += '<div class="warnbox"><b>You’ve tried ' + t.tried + ' ideas.</b> The more you try, the more likely it is that one looks good by luck. Be extra careful with your best result.</div>';
    }
    h += '<div class="section-title"><h2>Suggested tests to start with</h2></div><p class="small muted">These are for learning how to test an idea. They aren’t trading recommendations. Run them on your own data to see how they turn out.</p><div class="grid">' +
      t.suggested.map((s) => '<section class="card sug"><h3>' + esc(s.title) + '</h3><p>' + esc(s.question) + '</p><p class="small"><b>What to look at:</b> ' + esc(s.look) + '</p><p class="small"><b>What could fool you:</b> ' + esc(s.fool) + '</p><div class="row"><button class="btn-ghost" type="button" data-suggest="' + esc(s.key) + '"' + (d.ready ? '' : ' disabled') + '>Set up this test</button></div></section>').join('') + '</div>';
    suggested = t.suggested;
    return h;
  }
  let suggested = [];

  const select = (name, label, opts, value) => '<div class="field"><label for="r-' + name + '">' + label + '</label><select id="r-' + name + '" name="' + name + '">' + Object.entries(opts).map(([k, v]) => '<option value="' + k + '"' + (k === value ? ' selected' : '') + '>' + esc(v) + '</option>').join('') + '</select></div>';
  const input = (name, label, value, extra) => '<div class="field"><label for="r-' + name + '">' + label + '</label><input id="r-' + name + '" name="' + name + '" value="' + esc(value) + '" ' + (extra || 'type="number" inputmode="decimal" step="any"') + '></div>';
  const tick = (name, label, on) => '<label class="check"><input type="checkbox" name="' + name + '"' + (on ? ' checked' : '') + '> ' + label + '</label>';

  const list = (title, items) => (items.length ? '<p class="small"><b>' + title + '</b></p><ul class="plain small">' + items.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>' : '');

  function ownWords(hasKey) {
    if (!hasKey) return '<div class="tip"><b>Rather use your own words?</b> <a href="#ai">Add an AI key</a> and the AI can fill in these questions for you.</div>';
    let out = '';
    if (drafted && !drafted.can_test) out = '<div class="warnbox"><b>The Lab can’t test that as you wrote it.</b> ' + esc(drafted.reason) + '</div>';
    if (drafted && drafted.can_test) {
      out = '<div class="tip"><b>Is this what you meant?</b> ' + esc(words(drafted.rule)) + '</div>' + list('Not included, because the Lab can’t test it:', drafted.left_out) + list('You didn’t say, so the AI chose:', drafted.assumed) +
        '<p class="small">The questions below are filled in to match. Change anything that’s wrong, then run the test.</p>';
    }
    return '<form id="idea-form" class="card guide-card"><div class="field"><label for="idea">Describe your idea in your own words</label><textarea id="idea" maxlength="2000" placeholder="Buy big shares that have fallen 10%, and sell them after 3 months">' + esc(idea) + '</textarea></div>' +
      '<div class="row"><button class="btn" type="submit">Turn it into a test</button><span class="small muted">Or answer the questions below yourself.</span></div><div id="idea-msg" class="stack" aria-live="polite">' + out + '</div></form>';
  }

  // The questions that make up a rule, numbered from `from`. Used here and by experiments.
  function ruleFields(rule, from) {
    const r = Object.assign({ universe: 'liquid', signal: 'dip', freq: 'month', top_n: 10, hold_n: 3, hold_unit: 'months', cash: 10000, look: 'month', volx: 3, dip_pct: 10, stop_pct: 15 }, rule);
    const codes = Array.isArray(r.codes) ? r.codes.join(', ') : r.codes || '';
    const part = (i, title, body) => '<fieldset class="qa"><legend>' + (from + i) + '. ' + title + '</legend>' + body + '</fieldset>';
    return part(0, 'Which shares can it choose from?', select('universe', 'Choose from', OPTS.universe, r.universe) + '<div data-if="universe=codes">' + input('codes', 'ASX codes, separated by commas', codes, 'type="text" placeholder="BHP, CBA, WES"') + '</div>') +
      part(1, 'What should it buy?', select('signal', 'Buy', OPTS.signal, r.signal) +
        '<div data-if="signal=risers,fallers">' + select('look', 'Measured over', OPTS.look, r.look) + '</div>' +
        '<div data-if="signal=volume">' + input('volx', 'How many times normal trading?', r.volx) + '</div>' +
        '<div data-if="signal=dip">' + input('dip_pct', 'How big a fall, in %?', r.dip_pct) + '</div>' + select('freq', 'How often should it look?', OPTS.freq, r.freq)) +
      part(2, 'When should it sell?', '<div class="pair">' + input('hold_n', 'Sell after', r.hold_n) + select('hold_unit', 'Days or months', OPTS.hold_unit, r.hold_unit) + '</div>' +
        '<div data-if="signal=dip">' + tick('recover_on', 'Sell sooner if it gets back to its old high', r.recover_on) + '</div>' +
        tick('stop_on', 'Use a stop-loss: sell if it falls too far below what you paid', r.stop_on) + '<div data-if="stop_on">' + input('stop_pct', 'Sell after a fall of, in %', r.stop_pct) + '</div>') +
      part(3, 'How much pretend money?', '<div class="pair">' + input('cash', 'Starting money, in $', r.cash) + input('top_n', 'Hold up to how many shares at once?', r.top_n) + '</div>');
  }

  async function form() {
    const [hasKey, d] = [!!(await AiKey.get()), await Api.call('GET', '/data')];
    return '<a href="#backtest" class="small">← Backtesting</a><div class="page-head"><div><h1>Quick test</h1><p class="sub">Try a rule on past prices. To record your question and what you expect as well, start a <a href="#new">new experiment</a>.</p></div></div>' +
      (d.ready ? '' : '<div class="warnbox">You need the price history before you can run this. <a href="#prices">' + (d.busy ? 'See how the download is going' : 'Set up price history') + '</a></div>') + '<div class="stack">' + ownWords(hasKey) +
      '<form id="rule-form" class="card guide-card"><fieldset class="qa"><legend>1. What do you want to call it?</legend>' + input('name', 'Name', draftName, 'type="text" maxlength="80" placeholder="My test"') + '</fieldset>' + ruleFields(draft || {}, 2) +
      '<div id="rule-msg"></div><div class="row"><button class="btn" type="submit"' + (d.ready ? '' : ' disabled') + '>Run the test on 2005 to 2022</button></div>' +
      '<p class="small muted">Years from 2023 are kept aside for one final check, once you’re happy with your idea.</p></form></div>';
  }

  function read(f) {
    const d = Object.fromEntries(new FormData(f));
    for (const k of ['recover_on', 'stop_on']) d[k] = f.elements[k].checked;
    return d;
  }
  function showParts(f) {
    const d = read(f);
    f.querySelectorAll('[data-if]').forEach((el) => {
      const [k, v] = el.dataset.if.split('=');
      el.hidden = v ? !v.split(',').includes(d[k]) : !d[k];
    });
  }

  function reportCard(t, hasKey) {
    const p = t.report, para = (h, x) => '<h3>' + h + '</h3><p>' + esc(x) + '</p>', points = (h, xs) => '<h3>' + h + '</h3><ul class="plain">' + xs.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>';
    const button = (label, cls) => '<div class="row"><button class="' + cls + '" type="button" data-report="' + t.id + '">' + label + '</button></div>';
    let h = '<section class="card report" id="report"><h2 class="panel-title">AI report</h2>';
    if (p) {
      h += (p.unmatched_numbers.length ? '<div class="warnbox"><b>Check these numbers:</b> ' + p.unmatched_numbers.map(esc).join(', ') + '. The Lab couldn’t find them in your test’s results, so they may be wrong.</div>' : '') +
        '<p>' + esc(p.summary) + '</p>' + (p.hypothesis_check ? para('Was your hypothesis right?', p.hypothesis_check) : '') + para('Compared with the index fund', p.against_index_fund) + para('How it got there', p.how_it_got_there) + para('Could it be luck?', p.could_be_luck) + points('What to be careful about', p.be_careful) + points('Fair ways to check it further', p.try_next) +
        '<p class="small muted">Written by AI (' + esc(p.model) + ') on ' + fdate(p.written) + '. It can be wrong, so check it against the results on this page. It isn’t financial advice.</p>';
    } else h += '<p class="small">The AI explains this result in plain words: how it compares with the index fund, what drove it, and what could be fooling you.</p>';
    h += '<div id="report-msg" aria-live="polite"></div>' + (hasKey ? button(p ? 'Write it again' : 'Write my report', p ? 'btn-ghost' : 'btn') : '<div class="row"><a class="btn-ghost" href="#ai">Add an AI key' + (p ? ' to write it again' : ' to get a report') + '</a></div>');
    return h + '</section>';
  }

  // What the result is compared with on the page: the chosen benchmark, or the index fund.
  const against = (r) => (r.versus ? Object.assign({ name: r.versus.label }, r.versus) : { name: 'index fund', final: r.bench_final, total_pct: r.bench_total_pct, cagr_pct: r.bench_cagr_pct, worst_fall_pct: r.bench_worst_fall_pct, curve: r.curve.bench });

  function verdict(r) {
    if (r.bench_total_pct === null) return 'Your data has no index fund prices for these years, so there’s nothing to compare with.';
    const gap = r.final - r.bench_final;
    const gapWords = (g, name) => dollars(Math.abs(g)) + (g >= 0 ? ' ahead of ' : ' behind ') + name;
    return 'It ended ' + (r.versus ? gapWords(r.final - r.versus.final, '“' + esc(r.versus.label) + '”') + ', and ' : '') + gapWords(gap, 'the index fund') + '.';
  }

  async function result(id) {
    const t = await Api.call('GET', '/tests/' + encodeURIComponent(id)), r = t.result, c = r.curve, v = against(r), x = t.experiment, hasKey = !!(await AiKey.get());
    const A = c.dates.map((d, i) => ({ date: d, pct: (c.strategy[i] / r.cash - 1) * 100 }));
    const B = v.curve ? c.dates.map((d, i) => ({ date: d, pct: (v.curve[i] / r.cash - 1) * 100 })) : A.map((a) => ({ date: a.date, pct: 0 }));
    const box = (l, v, s) => '<div class="kpi"><span class="eyebrow">' + l + '</span><span class="kpi-val">' + v + '</span><span class="small muted">' + s + '</span></div>';
    const care = [];
    if (r.sells < 30) care.push('It only finished ' + r.sells + (r.sells === 1 ? ' trade' : ' trades') + '. That’s too few to tell skill from luck.');
    if (r.few_failures_before) care.push('Your data has few companies that left the ASX before ' + r.few_failures_before + '. Missing the ones that failed makes the earlier years look better than they really were.');
    if (r.exits.stopped_trading) care.push(r.exits.stopped_trading + ' of its shares stopped trading and were sold at their last price. In real life you may have got less, or nothing.');
    if (v.kind === 'random') care.push('The random benchmark is just one random run, which can be lucky or unlucky.');
    if (r.mode === 'raw') care.push('This test used prices that weren’t tidied, so mistakes in the data may have affected it.');
    care.push('Tax isn’t counted. Real trades may also fill at worse prices than these.');
    let h = (x ? '<a href="#my-' + x.id + '" class="small">← Back to the experiment</a>' : '<a href="#backtest" class="small">← Backtesting</a>') + '<div class="page-head"><div><h1>' + esc(t.name) + '</h1><p class="sub">' + (x ? 'Version ' + x.version_no + ' · ' : '') + PERIOD[t.period] + ' · ' + fdate(r.start) + ' to ' + fdate(r.end) + '</p></div></div>' +
      '<div class="tip"><b>' + dollars(r.cash) + ' became ' + dollars(r.final) + '.</b> ' + verdict(r) + '</div>' +
      '<div class="kpis">' + box('Each year, on average', pct(r.cagr_pct), esc(v.name) + ' ' + (v.cagr_pct === null ? '–' : pct(v.cagr_pct))) + box('Worst fall', pct(r.worst_fall_pct), esc(v.name) + ' ' + (v.worst_fall_pct === null ? '–' : pct(v.worst_fall_pct))) +
      box('Winning trades', r.win_rate_pct === null ? '–' : r.win_rate_pct + '%', 'of ' + r.sells.toLocaleString('en-AU') + ' finished') + box('Brokerage paid', dollars(r.brokerage), r.trades.toLocaleString('en-AU') + ' buys and sells') + '</div>' +
      '<div class="workspace"><div class="stack"><section class="card"><h2 class="panel-title">Your test compared with ' + (r.versus ? '“' + esc(v.name) + '”' : 'an index fund') + '</h2><div class="legend" style="margin-bottom:6px"><span><i class="key-solid"></i>Your test</span>' + (v.curve ? '<span><i class="key-dash"></i>' + (r.versus ? esc(v.name) : 'ASX 200 index fund (STW), with dividends') + '</span>' : '') + '</div><div class="chart">' + UI.perfChart(A, B) + '</div></section>' + reportCard(t, hasKey) +
      '<section class="card table-card"><div class="section-title"><h2>Trades</h2><span class="small muted">' + (r.sells > r.trade_list.length ? 'latest ' + r.trade_list.length + ' of ' + r.sells.toLocaleString('en-AU') : r.sells + ' finished') + '</span></div><div class="scroll-x trades"><table class="tbl-min"><thead><tr><th>Share</th><th>Bought</th><th>Sold</th><th class="num">Spent</th><th class="num">Got back</th><th class="num">Result</th><th>Why it sold</th></tr></thead><tbody>' +
      (r.trade_list.map((x) => '<tr><td>' + UI.symbol(x.code) + '</td><td>' + fdate(x.bought) + '</td><td>' + fdate(x.sold) + '</td><td class="num">' + dollars(x.spent) + '</td><td class="num">' + dollars(x.got) + '</td><td class="num ' + cls(x.pct) + '">' + pct(x.pct) + '</td><td class="small muted">' + WHY[x.why] + '</td></tr>').join('') || '<tr><td colspan="7" class="muted">It never finished a trade.</td></tr>') + '</tbody></table></div></section></div>' +
      '<div class="stack">' + (x ? '<section class="card"><h2 class="panel-title">What you expected</h2><p class="small pre">' + esc(x.hypothesis) + '</p><p class="small muted">Your question: ' + esc(x.question) + '</p></section>' : '') + '<section class="card"><h2 class="panel-title">The rule</h2><p class="small">' + esc(words(t.rule)) + '</p><div class="row">' + (x ? '<a class="btn-ghost" href="#my-' + x.id + '-edit">Edit the experiment</a>' : '<button class="btn-ghost" type="button" data-edit="1">Change it and run again</button><button class="btn-ghost" type="button" data-exp-from="1">Make it an experiment</button>') + '</div></section>' +
      '<section class="card"><h2 class="panel-title">Before you trust this</h2><ul class="plain small">' + care.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul></section>';
    if (t.period === 'practice') h += '<section class="card"><h2 class="panel-title">Final check</h2>' + (t.check_id
      ? '<p class="small">You’ve run this idea on 2023 to now.</p><div class="row"><a class="btn-ghost" href="#test-' + t.check_id + '">See the final check</a></div>'
      : '<p class="small">When you’ve finished changing your idea, try it on 2023 to now. If you keep adjusting it after that, the check stops meaning anything.</p><div id="rule-msg"></div><div class="row"><button class="btn-ghost" type="button" ' + (x ? 'data-exp-check="' + x.id + '" data-version="' + x.version_no + '"' : 'data-check="1"') + '>Run the final check</button></div>') + '</section>';
    h += '<section class="card"><h2 class="panel-title">Follow this idea</h2><p class="small">Run the same rule on new prices from now on, with pretend money. It’s the fairest test, because nobody knows what comes next.</p><div id="follow-msg"></div><div class="row"><button class="btn-ghost" type="button" data-follow="' + t.id + '">Follow this idea</button></div></section>';
    h += '<p class="nfa">This shows what would have happened in the past. It isn’t financial advice, and it doesn’t tell you what will happen next.</p><div class="row"><button class="btn-ghost" type="button" data-remove="' + t.id + '">Delete this result</button></div></div></div>';
    current = t;
    return h;
  }
  let current = null;

  async function run(rule, name, period, btn) {
    const msg = document.querySelector('#rule-msg'), label = btn.textContent;
    btn.disabled = true; btn.textContent = 'Running. The first test can take a minute…'; msg.innerHTML = '';
    try {
      const r = await Api.call('POST', '/tests/run', null, { rule, name, period });
      location.hash = 'test-' + r.id;
    } catch (e) {
      msg.innerHTML = '<div class="alert">' + esc(e.message) + '</div>'; btn.disabled = false; btn.textContent = label;
    }
  }

  document.addEventListener('input', (e) => { const f = e.target.closest('#rule-form'); if (f) showParts(f); });
  document.addEventListener('submit', async (e) => {
    if (e.target.id !== 'idea-form') return;
    e.preventDefault();
    const btn = e.target.querySelector('button'), msg = document.querySelector('#idea-msg'), text = document.querySelector('#idea').value.trim();
    btn.disabled = true; idea = text; msg.innerHTML = '<p class="small muted">Working out the settings…</p>';
    try {
      const d = await AiKey.call('/ai-rule', { idea: text });
      if (!btn.isConnected) return;   // they've moved to another page
      drafted = d;
      if (d.can_test) { draft = d.rule; draftName = d.name; }
      await root.Lab.route();
    } catch (err) { btn.disabled = false; msg.innerHTML = '<div class="alert">' + esc(err.message) + '</div>'; }
  });
  document.addEventListener('submit', (e) => {
    if (e.target.id !== 'rule-form') return;
    e.preventDefault();
    const { name, ...rule } = read(e.target);
    draft = Object.assign({}, rule, { codes: rule.codes ? rule.codes.split(/[\s,]+/).filter(Boolean) : [] }); draftName = name;
    run(rule, name, 'practice', e.target.querySelector('button[type=submit]'));
  });
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('button, a');
    if (!b) return;
    if (b.dataset.blank) { draft = null; draftName = ''; idea = ''; drafted = null; }
    if (b.dataset.suggest || b.dataset.edit) { idea = ''; drafted = null; }
    if (b.dataset.report) {
      const msg = document.querySelector('#report-msg');
      b.disabled = true; msg.innerHTML = '<p class="small muted">Writing your report. This can take a minute or two…</p>';
      try {
        await AiKey.call('/tests/' + b.dataset.report + '/report');
        if (b.isConnected) await root.Lab.route();
      } catch (err) { b.disabled = false; msg.innerHTML = '<div class="alert">' + esc(err.message) + '</div>'; }
    }
    if (b.dataset.suggest) { const s = suggested.find((x) => x.key === b.dataset.suggest); draft = s.rule; draftName = s.title; location.hash = 'test-new'; }
    if (b.dataset.edit) { draft = current.rule; draftName = current.name; location.hash = 'test-new'; }
    if (b.dataset.check) run(Object.assign({}, current.rule, { codes: (current.rule.codes || []).join(',') }), current.name, 'check', b);
    if (b.dataset.remove && root.confirm('Delete this result?')) { await Api.call('POST', '/tests/' + b.dataset.remove + '/delete'); location.hash = current.experiment ? 'my-' + current.experiment.id : 'backtest'; }
  });

  root.Lab = Object.assign(root.Lab, { Tests: { page, form, result, showParts, savedTable, ruleFields, select, read, words, list, current: () => current } });
})(this);
