// Your own experiments: the form, and the page for each one with its versions and results.
(function (root) {
  'use strict';
  const { Api, F, UI, AiKey, Tests } = root.Lab;
  const { esc, fdate, pct, cls } = F;
  const $ = (s) => document.querySelector(s);
  const BENCH = { index: 'The ASX 200 index fund', share: 'Holding one share I choose', random: 'The same rule, buying random shares' };
  const YEARS = { practice: '2005 to 2022', check: '2023 to now' };
  const benchWords = (b) => (b.kind === 'share' ? 'Holding ' + b.code : BENCH[b.kind]);
  let draft = null;   // fills the form once: { for: 'new' or an id, ...settings }

  const area = (name, label, value, hint, max) => '<div class="field"><label for="x-' + name + '">' + label + '</label><textarea id="x-' + name + '" name="' + name + '" maxlength="' + max + '" placeholder="' + esc(hint) + '">' + esc(value || '') + '</textarea></div>';
  const part = (title, body) => '<fieldset class="qa"><legend>' + title + '</legend>' + body + '</fieldset>';

  async function form(id) {
    const [d, key, saved] = await Promise.all([Api.call('GET', '/data'), AiKey.get(), id ? Api.call('GET', '/experiments/' + encodeURIComponent(id)) : null]);
    const x = draft && draft.for === (id || 'new') ? draft : saved || {}, b = x.benchmark || { kind: 'index' }, ai = x.ai;
    draft = null;
    let told = '';
    if (ai && !ai.can_test) told = '<div class="warnbox"><b>The Lab can’t test that as you wrote it.</b> ' + esc(ai.reason) + '</div>';
    if (ai && ai.can_test) told = '<div class="tip"><b>Is this what you meant?</b> ' + esc(Tests.words(ai.rule)) + '</div>' + Tests.list('Not included, because the Lab can’t test it:', ai.left_out) + Tests.list('You didn’t say, so the AI chose:', ai.assumed) + '<p class="small">The rule below is filled in to match. Change anything that’s wrong.</p>';
    return (id ? '<a href="#my-' + id + '" class="small">← Back to the experiment</a>' : '') +
      '<div class="page-head"><div><h1>' + (id ? 'Edit experiment' : 'New experiment') + '</h1><p class="sub">' + (id ? 'Saving a change makes a new version. Earlier versions and their results are kept.' : 'Write down what you expect first, then test it on past prices. No real money is involved.') + '</p></div></div>' +
      (d.ready ? '' : '<div class="warnbox">You can write and save your experiment now. To run it you need the price history. <a href="#prices">' + (d.busy ? 'See how the download is going' : 'Set up price history') + '</a></div>') +
      '<form id="exp-form" class="card guide-card" data-id="' + (id || '') + '">' +
      part('1. Your experiment',
        '<div class="field"><label for="x-title">Name</label><input id="x-title" name="title" type="text" maxlength="80" value="' + esc(x.title || '') + '" placeholder="Buying big shares after a fall"></div>' +
        area('question', 'What question are you asking?', x.question, 'Do big shares bounce back after they fall 10%?', 1000) +
        area('hypothesis', 'What do you expect to happen, and why?', x.hypothesis, 'I expect it to beat the index fund, because people sell too quickly when they’re worried.', 1000) +
        area('approach', 'How will you test it? (optional)', x.approach, 'Buy big shares that have fallen 10%, and sell them after 3 months.', 2000) +
        (key ? '<div class="row"><button class="btn-ghost" type="button" id="exp-ai">Fill in the rule from this</button><span class="small muted">Uses your AI key.</span></div>' : '<p class="small muted"><a href="#ai">Add an AI key</a> and the AI can fill in the rule from what you write here.</p>') +
        '<div id="exp-ai-msg" class="stack" aria-live="polite">' + told + '</div>') +
      Tests.ruleFields(x.rule || {}, 2) +
      part('6. What will you compare it with?', Tests.select('bench', 'Benchmark', BENCH, b.kind) + '<div data-if="bench=share"><div class="field"><label for="r-bench_code">Which share?</label><input id="r-bench_code" name="bench_code" type="text" maxlength="6" value="' + esc(b.code || '') + '" placeholder="BHP"></div></div>' +
        '<p class="small muted">Every result also shows the ASX 200 index fund.</p>') +
      (id ? part('7. Why are you changing it? (optional)', '<div class="field"><label for="x-note">Note for the version history</label><input id="x-note" name="note" type="text" maxlength="300" placeholder="I meant to include a stop-loss"></div>') : '') +
      '<div id="exp-msg" aria-live="polite"></div><div class="row"><button class="btn" type="submit" value="run"' + (d.ready ? '' : ' disabled') + '>Save and run on 2005 to 2022</button><button class="btn-ghost" type="submit" value="save">Save without running</button></div>' +
      '<p class="small muted">Years from 2023 are kept aside for one final check, once you’ve finished changing your experiment.</p></form>';
  }

  function read(f) {
    const d = Tests.read(f), { title, question, hypothesis, approach, note, bench, bench_code, ...rule } = d;
    return { title, question, hypothesis, approach, note, rule, benchmark: { kind: bench, code: bench_code } };
  }

  const settings = (s) => [['Question', s.question], ['Hypothesis', s.hypothesis], ['Approach', s.approach], ['Rule', Tests.words(s.rule)], ['Benchmark', benchWords(s.benchmark)]].filter((r) => r[1])
    .map((r) => '<div class="dt"><span>' + r[0] + '</span><span class="pre">' + esc(r[1]) + '</span></div>').join('');

  async function page(id) {
    const [x, d] = await Promise.all([Api.call('GET', '/experiments/' + encodeURIComponent(id)), Api.call('GET', '/data')]);
    const rows = x.runs.map((r) => '<tr><td><a href="#test-' + r.id + '">' + fdate(r.created.slice(0, 10)) + '</a></td><td>v' + r.version_no + '</td><td>' + YEARS[r.period] + '</td><td class="num ' + cls(r.total_pct) + '">' + pct(r.total_pct) + '</td><td class="num">' + (r.benchmark_pct === null ? '–' : pct(r.benchmark_pct)) + '</td><td class="small muted">' + esc(r.benchmark) + '</td><td class="num">' + pct(r.worst_fall_pct) + '</td></tr>').join('');
    const ran = x.runs.some((r) => r.version_no === x.version_no && r.period === 'practice');
    return '<a href="#experiments" class="small">← My experiments</a><div class="page-head"><div><h1>' + esc(x.title) + '</h1><p class="sub">Version ' + x.version_no + ' · saved ' + fdate(x.versions[0].created.slice(0, 10)) + '</p></div>' +
      '<div class="row"><a class="btn-ghost" href="#my-' + x.id + '-edit">Edit</a><button class="btn" type="button" data-exp-run="' + x.id + '"' + (d.ready ? '' : ' disabled') + '>' + (ran ? 'Run it again' : 'Run on 2005 to 2022') + '</button></div></div><div id="exp-msg" aria-live="polite"></div>' +
      (d.ready ? '' : '<div class="warnbox">To run this you need the price history. <a href="#prices">' + (d.busy ? 'See how the download is going' : 'Set up price history') + '</a></div>') +
      '<div class="workspace"><div class="stack"><section class="card table-card"><div class="section-title"><h2>Results</h2><span class="small muted">' + x.runs.length + (x.runs.length === 1 ? ' run' : ' runs') + '</span></div><div class="scroll-x"><table class="tbl-min"><thead><tr><th>Run</th><th>Version</th><th>Years</th><th class="num">Result</th><th class="num">Benchmark</th><th>Compared with</th><th class="num">Worst fall</th></tr></thead><tbody>' +
      (rows || '<tr><td colspan="7" class="muted">Not run yet.</td></tr>') + '</tbody></table></div></section>' +
      '<section class="card"><h2 class="panel-title">Version history</h2><ol class="versions">' + x.versions.map((v) => '<li><span class="vno">v' + v.version_no + '</span><span><b>' + esc(v.note) + '</b><br><span class="muted small">' + fdate(v.created.slice(0, 10)) + '</span><details class="small"><summary>What it said</summary><div class="detail-grid">' + settings(v.settings) + '</div></details></span></li>').join('') + '</ol></section></div>' +
      '<div class="stack"><section class="card"><h2 class="panel-title">The experiment</h2><div class="detail-grid">' + settings(x) + '</div></section>' +
      '<p class="nfa">Simulated research only. Not financial advice.</p><div class="row"><button class="btn-ghost" type="button" data-exp-delete="' + x.id + '">Delete this experiment</button></div></div></div>';
  }

  // The list on My experiments, plus any tests that aren't part of one.
  async function mine() {
    const [list, tests] = await Promise.all([Api.call('GET', '/experiments'), Api.call('GET', '/tests')]);
    const loose = tests.saved.filter((t) => !t.experiment_id);
    let h = '';
    if (list.length) {
      h += '<section class="card table-card"><div class="section-title"><h2>Your experiments</h2></div><div class="scroll-x"><table class="tbl-min"><thead><tr><th>Experiment</th><th>Version</th><th>Latest run</th><th class="num">Result</th><th class="num">Benchmark</th></tr></thead><tbody>' +
        list.map((x) => { const r = x.latest; return '<tr><td><a href="#my-' + x.id + '">' + esc(x.title) + '</a></td><td>v' + x.version_no + '</td><td>' + (r ? YEARS[r.period] + (r.version_no !== x.version_no ? ' (v' + r.version_no + ')' : '') : 'Not run yet') + '</td><td class="num ' + (r ? cls(r.total_pct) : '') + '">' + (r ? pct(r.total_pct) : '–') + '</td><td class="num">' + (r && r.benchmark_pct !== null ? pct(r.benchmark_pct) : '–') + '</td></tr>'; }).join('') + '</tbody></table></div></section>';
    }
    if (loose.length) h += Tests.savedTable(Object.assign({}, tests, { saved: loose }), 'Tests that aren’t part of an experiment');
    return { html: h, any: list.length > 0 };
  }

  async function run(id, body, btn) {
    const label = btn.textContent, msg = $('#exp-msg') || $('#rule-msg');
    btn.disabled = true; btn.textContent = 'Running. The first test can take a minute…'; msg.innerHTML = '';
    try { location.hash = 'test-' + (await Api.call('POST', '/experiments/' + id + '/run', null, body)).id; return true; } catch (e) {
      msg.innerHTML = '<div class="alert">' + esc(e.message) + '</div>'; btn.disabled = false; btn.textContent = label; return false;
    }
  }

  document.addEventListener('input', (e) => { const f = e.target.closest('#exp-form'); if (f) Tests.showParts(f); });
  document.addEventListener('submit', async (e) => {
    if (e.target.id !== 'exp-form') return;
    e.preventDefault();
    const f = e.target, btn = e.submitter || f.querySelector('[value=save]'), msg = $('#exp-msg');
    if (btn.disabled) return;
    btn.disabled = true; msg.innerHTML = '';
    let s;
    try { s = await Api.call('POST', '/experiments' + (f.dataset.id ? '/' + f.dataset.id : ''), null, read(f)); } catch (err) { msg.innerHTML = '<div class="alert">' + esc(err.message) + '</div>'; btn.disabled = false; return; }
    f.dataset.id = s.id;   // if the run fails, saving again edits this one instead of making a second
    btn.disabled = false;
    if (btn.value === 'run') await run(s.id, { period: 'practice', version_no: s.version_no }, btn); else location.hash = 'my-' + s.id;
  });
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.id === 'exp-ai') {
      const f = b.closest('form'), now = read(f), msg = $('#exp-ai-msg');
      b.disabled = true; msg.innerHTML = '<p class="small muted">Working out the rule…</p>';
      try {
        const ai = await AiKey.call('/ai-rule', { idea: now.approach.trim() });
        if (!b.isConnected) return;   // they've moved to another page
        const rule = ai.can_test ? ai.rule : Object.assign({}, now.rule, { codes: (now.rule.codes || '').split(/[\s,]+/).filter(Boolean) });
        draft = Object.assign(now, { for: f.dataset.id || 'new', title: now.title || ai.name || '', rule, ai });
        await root.Lab.route();
      } catch (err) { b.disabled = false; msg.innerHTML = '<div class="alert">' + esc(err.message) + '</div>'; }
    }
    if (b.dataset.expRun) run(b.dataset.expRun, { period: 'practice' }, b);
    if (b.dataset.expCheck) run(b.dataset.expCheck, { period: 'check', version_no: Number(b.dataset.version) }, b);
    if (b.dataset.expFrom) { const t = Tests.current(); draft = { for: 'new', title: t.name, rule: t.rule }; location.hash = 'new'; }
    if (b.dataset.expDelete && root.confirm('Delete this experiment, its versions and all its results?')) { await Api.call('POST', '/experiments/' + b.dataset.expDelete + '/delete'); location.hash = 'experiments'; }
  });

  root.Lab = Object.assign(root.Lab, { Experiments: { form, page, mine } });
})(this);
