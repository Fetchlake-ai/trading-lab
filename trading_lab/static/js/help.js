// The AI setup page, and Updates and help.
(function (root) {
  'use strict';
  const { Api, F, AiKey } = root.Lab;
  const { esc } = F;
  const $ = (s) => document.querySelector(s);

  const HOW = {
    claude: { get: 'https://claude.com/download', restart: 'Quit Claude Desktop completely, then open it again. On Windows, right-click its icon near the clock and choose Quit. On a Mac, press Command and Q.' },
    codex: { get: 'https://openai.com/codex/', restart: 'Close Codex or the ChatGPT desktop app completely, then open it again. This doesn’t work in ChatGPT on the web or a phone.' },
  };
  const ASK = ['Look at my Trading Lab. What have I tested so far?', 'I think big shares bounce back after a bad week. Help me turn that into a test.', 'Explain my last test result in plain words. What could be fooling me?'];

  async function ai() {
    const apps = await Api.call('GET', '/ai-setup');
    return '<div class="page-head"><div><h1>AI setup</h1><p class="sub">Use AI to turn an idea into a test, and to explain the result. The Lab works without it too.</p></div></div>' +
      '<div class="warnbox"><b>AI can be wrong.</b> Check the rule and the numbers in the Lab yourself. It isn’t a financial adviser, so don’t use it to decide what to buy or sell.</div>' + (await AiKey.card()) +
      '<div class="section-title"><h2>Or use the Lab from Claude or Codex</h2></div><p class="small muted">If you have one of these apps on your computer, you can chat about your tests there instead. This doesn’t need an API key.</p>' +
      '<div class="grid">' + apps.map((a) => '<section class="card sug"><div class="row"><h3>' + esc(a.name) + '</h3>' + (a.connected ? '<span class="badge-real"><span class="dot ok"></span>Added</span>' : '') + '</div>' +
        (a.problem ? '<div class="alert">' + esc(a.problem) + '</div>' : a.connected ? '<p class="small"><b>Last step:</b> ' + HOW[a.key].restart + '</p><p class="small">Keep the Lab open while you use it.</p>'
          : a.found ? '<p class="small">Found on this computer. This adds the Lab to its settings, and keeps a copy of the old settings.</p>' : '<p class="small">Not found on this computer. Install it, sign in once, then come back.</p>') +
        '<div data-msg="' + a.key + '"></div><div class="row">' + (a.connected ? '<button class="btn-ghost" type="button" data-ai="' + a.key + '" data-on="">Disconnect</button>' : a.found ? '<button class="btn" type="button" data-ai="' + a.key + '" data-on="1"' + (a.problem ? ' disabled' : '') + '>Connect</button>' : '<a class="btn-ghost" href="' + HOW[a.key].get + '" target="_blank" rel="noopener">Get it</a><button class="btn-ghost" type="button" data-again="1">Check again</button>') + '</div></section>').join('') + '</div>' +
      '<div class="grid"><section class="card"><h2 class="panel-title">Things to ask</h2><ul class="plain small">' + ASK.map((t) => '<li>“' + t + '”</li>').join('') + '</ul></section>' +
      '<section class="card"><h2 class="panel-title">What these apps can see and do</h2><ul class="plain small"><li><b>It can</b> read your test results and practice account, and run tests on 2005 to 2022.</li><li><b>It can’t</b> see your EODHD APIs key, place practice orders or run the final check.</li><li>What it reads is sent to Anthropic (Claude) or OpenAI (Codex) through your own account with them. Their plans and limits apply.</li><li>Keep its answers to yourself. To share results that contain EODHD APIs’ data, you need a commercial licence from them.</li></ul></section></div>';
  }

  async function help() {
    const u = await Api.call('GET', '/update');
    const state = u.latest ? '<p><b>Version ' + esc(u.latest.version) + ' is ready.</b> You have ' + esc(u.current) + '.</p>' + (u.latest.notes ? '<div class="notes-text small">' + esc(u.latest.notes) + '</div>' : '') + button(u)
      : u.needs_key ? '<p>You have version ' + esc(u.current) + '. <b>Updates are private while the Lab is being tested.</b> If you’re a tester, paste your update key here once.</p>' +
        '<form id="update-key-form" class="field"><label for="update-key">Update key (a read-only GitHub key)</label><div class="key-row"><input id="update-key" type="password" autocomplete="off" spellcheck="false" placeholder="Paste it here"><button class="btn" type="submit">Check and save</button></div><div id="update-key-msg"></div><p class="small muted">It’s saved on this computer and sent only to GitHub.</p></form>'
      : '<p>You have version ' + esc(u.current) + '. ' + (u.checked ? 'It’s the latest.' : 'The Lab couldn’t check for a newer one just now.') + '</p><div class="row"><button class="btn-ghost" type="button" id="update-check">Check again</button></div>';
    return '<div class="narrow"><h1>Updates and help</h1><section class="card soon"><h2>Updates</h2><div id="update-box" class="stack">' + state + '</div></section>' +
      '<section class="card soon"><h2>Help</h2><p class="small">Found a problem, or have an idea? Tell us on GitHub. You need a free GitHub account, and what you post is public. Leave out your EODHD APIs key, and any prices, results or screenshots that show their data.</p><div class="row"><a class="btn-ghost" href="' + Api.cfg.reportUrl + '" target="_blank" rel="noopener">Report a problem</a><a class="btn-ghost" href="' + Api.cfg.supportUrl + '" target="_blank" rel="noopener">Go to fetchlake.com</a></div></section></div>';
  }
  const button = (u) => (u.can_install ? '<p class="small">The Lab closes, updates and opens again. Your tests, practice account and prices are kept.</p><div class="row"><button class="btn" type="button" id="update-go">Update now</button></div>' : '<p class="small">Download it from the Fetchlake website, or if you run the Lab from its code, use <span class="mono">git pull</span>.</p>');

  // A small notice at the top of every page when there's a new version.
  async function notice() {
    try {
      const u = await Api.call('GET', '/update');
      if (u.latest) $('#saved').insertAdjacentHTML('beforebegin', '<a class="badge-real" href="#help">Update ready</a>');
    } catch (e) { /* the Lab works without it */ }
  }

  async function update() {
    const box = $('#update-box');
    const was = (await Api.call('GET', '/update')).current;
    box.innerHTML = '<p><b>Downloading the update…</b> This can take a few minutes. Keep this page open.</p>';
    try {
      const r = await Api.call('POST', '/update/install');
      if (r.result === 'opened') { box.innerHTML = '<p><b>One step left.</b> Close the Lab on the <a href="#data">Your data</a> page. Then drag the new Trading Lab into Applications in the window that just opened, choose Replace, and open it.</p>'; return; }
    } catch (e) { box.innerHTML = '<div class="alert">' + esc(e.message) + '</div>'; return; }
    box.innerHTML = '<p><b>Updating…</b> This page will reload when it’s done.</p>';
    for (let i = 0; i < 90; i++) {
      await new Promise((r) => setTimeout(r, 2000));
      try { const h = await (await fetch('/api/health')).json(); if (h.version !== was) return location.reload(); } catch (e) { /* still closed */ }
    }
    box.innerHTML = '<div class="alert">The Lab hasn’t opened again yet. Open it from its icon. If it doesn’t start, download it again from the Fetchlake website. Your data is safe.</div>';
  }

  document.addEventListener('submit', async (e) => {
    if (e.target.id !== 'update-key-form') return;
    e.preventDefault();
    const key = $('#update-key').value.trim(), btn = e.target.querySelector('button');
    if (!key) return;
    btn.disabled = true;
    try { await Api.call('POST', '/update/key', { 'X-Update-Key': key }); root.Lab.route(); }
    catch (err) { btn.disabled = false; $('#update-key-msg').innerHTML = '<div class="alert">' + esc(err.message) + '</div>'; }
  });

  document.addEventListener('click', async (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.ai) {
      b.disabled = true;
      try { await Api.call('POST', '/ai-setup', null, { app: b.dataset.ai, on: !!b.dataset.on }); root.Lab.route(); } catch (err) { b.disabled = false; $('[data-msg=' + b.dataset.ai + ']').innerHTML = '<div class="alert">' + esc(err.message) + '</div>'; }
    }
    if (b.dataset.again) root.Lab.route();
    if (b.id === 'update-check') { b.disabled = true; await Api.call('GET', '/update?force=true'); root.Lab.route(); }
    if (b.id === 'update-go') update();
  });

  root.Lab = Object.assign(root.Lab, { Help: { ai, help, notice } });
})(this);
