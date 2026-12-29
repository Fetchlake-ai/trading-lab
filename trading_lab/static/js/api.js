// Calls to the Lab's own small server on this computer.
(function (root) {
  'use strict';
  const cfg = {
    // Fetchlake's affiliate link, exactly as EODHD APIs gave it. Every use needs the disclosure right beside it.
    eodhdUrl: 'https://eodhd.com?via=fetchlake',
    disclosure: 'Ad · Affiliate link: Fetchlake may earn a commission if you buy a subscription through this link. You sign up and pay EODHD APIs directly.',
    eodhdPricingUrl: 'https://eodhd.com/pricing',   // for information only, not an affiliate link
    affiliate: true,
    supportUrl: 'https://www.fetchlake.com/',
    reportUrl: 'https://github.com/Fetchlake-ai/trading-lab/issues/new/choose',
  };

  async function call(method, path, headers, body) {
    let res;
    try {
      res = await fetch('/api' + path, {
        method,
        headers: Object.assign({ 'X-Lab': '1' }, body ? { 'Content-Type': 'application/json' } : {}, headers || {}),
        body: body ? JSON.stringify(body) : undefined,
      });
    } catch (e) {
      throw new Error('Can’t reach the Lab. Check it’s still open on your computer, then reload the page.');
    }
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error((data && typeof data.detail === 'string' && data.detail) || 'Something went wrong (' + res.status + ').');
    return data;
  }

  root.Lab = Object.assign(root.Lab || {}, { Api: { cfg, call } });
})(this);
