// The person's own OpenAI or Claude API key: saved in this browser, and sent with each request that needs it.
(function (root) {
  'use strict';
  const { Api, F, Store } = root.Lab;
  const { esc } = F;
  const $ = (s) => document.querySelector(s);
  const OWNER = 'local';
  const WHO = {
    openai: { name: 'OpenAI', keys: 'https://platform.openai.com/api-keys' },
    claude: { name: 'Claude (Anthropic)', keys: 'https://platform.claude.com/settings/keys' },
  };

  const get = () => Store.getSetting(OWNER, 'ai_key', null);   // { provider, key } or null
  const headers = (k) => ({ 'X-AI-Provider': k.provider, 'X-AI-Key': k.key });
  async function call(path, body) {
    const k = await get();
    if (!k) throw new Error('Add your AI key on the AI setup page first.');
    return Api.call('POST', path, headers(k), body);
  }

  async function card() {
    const k = await get();
    const what = '<p class="small">With an API key, the Lab can turn your own words into a test and write a report on the result. An API key is a long password that lets the Lab use the AI for you.</p>';
    if (k) {
      return '<section class="card guide-card"><h2>Rules and reports inside the Lab</h2><div class="row"><span class="badge-real"><span class="dot ok"></span>Key saved</span><span class="small">' + esc(WHO[k.provider].name) + ' <span class="mono">••••' + esc(k.key.slice(-4)) + '</span></span></div>' + what +
        '<div class="row"><a class="btn" href="#test-new" data-blank="1">Describe an idea</a><button class="btn-ghost" type="button" id="aikey-remove">Remove key</button></div></section>';
    }
    return '<section class="card guide-card"><h2>Rules and reports inside the Lab</h2>' + what +
      '<form id="aikey-form" class="qa"><div class="field"><label for="k-who">Which AI?</label><select id="k-who">' + Object.entries(WHO).map(([v, w]) => '<option value="' + v + '">' + esc(w.name) + '</option>').join('') + '</select></div>' +
      '<p class="small">Get a key from ' + Object.values(WHO).map((w) => '<a href="' + w.keys + '" target="_blank" rel="noopener">' + esc(w.name) + '</a>').join(' or ') + '. You pay them for each use, usually a few US cents a report. This is separate from a ChatGPT or Claude subscription. You can set a spending limit on their website.</p>' +
      '<div class="field"><label for="k-key">Your API key</label><div class="key-row"><input id="k-key" type="password" autocomplete="off" spellcheck="false" placeholder="Paste it here"><button class="btn" type="submit">Check and save</button></div></div><div id="aikey-msg"></div>' +
      '<p class="small muted">It’s saved only in this browser and sent only to the company you choose. Fetchlake never sees it. For a report, they receive your rule and the test’s results, including some of its trades.</p></form></section>';
  }

  document.addEventListener('submit', async (e) => {
    if (e.target.id !== 'aikey-form') return;
    e.preventDefault();
    const k = { provider: $('#k-who').value, key: $('#k-key').value.trim() }, btn = e.target.querySelector('button[type=submit]');
    if (!k.key) return;
    btn.disabled = true; $('#aikey-msg').innerHTML = '<p class="small muted">Checking your key…</p>';
    try {
      await Api.call('POST', '/ai-key/check', headers(k));
      await Store.setSetting(OWNER, 'ai_key', k);
      await root.Lab.route();
    } catch (err) { btn.disabled = false; $('#aikey-msg').innerHTML = '<div class="alert">' + esc(err.message) + '</div>'; }
  });
  document.addEventListener('click', async (e) => {
    if (!e.target.closest('#aikey-remove')) return;
    await Store.db.settings.delete([OWNER, 'ai_key']);
    root.Lab.route();
  });

  root.Lab = Object.assign(root.Lab, { AiKey: { get, call, card } });
})(this);
