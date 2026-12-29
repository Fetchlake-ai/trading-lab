// The terms of use. terms.txt is the only copy: the Windows installer shows the same file.
// People agree to a version (its "Last updated" date), so changing that date asks them again.
(function (root) {
  'use strict';
  const { F } = root.Lab;
  let loaded = null;

  function toHtml(text) {
    let html = '', list = false;
    for (const line of text.split(/\r?\n/).slice(1)) {
      const item = line.startsWith('- ');
      if (list && !item) { html += '</ul>'; list = false; }
      if (item) { html += (list ? '' : '<ul class="plain">') + '<li>' + F.esc(line.slice(2)) + '</li>'; list = true; }
      else if (/^\d+\. /.test(line)) html += '<h2>' + F.esc(line) + '</h2>';
      else if (line.trim()) html += '<p>' + F.esc(line) + '</p>';
    }
    return html + (list ? '</ul>' : '');
  }

  async function load() {
    if (loaded) return loaded;
    const r = await fetch('terms.txt');
    if (!r.ok) throw new Error('The terms couldn’t load');
    const text = await r.text(), v = text.match(/^Last updated: (.+)$/m);
    if (!v) throw new Error('The terms have no date');
    loaded = { version: v[1].trim(), html: toHtml(text) };
    return loaded;
  }

  const page = async () => '<div class="page-head"><div><h1>Terms of use</h1></div></div><section class="card terms">' + (await load()).html + '</section>';

  root.Lab = Object.assign(root.Lab, { Terms: { load, page } });
})(this);
