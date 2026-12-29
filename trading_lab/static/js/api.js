// Calls to the Lab's own small server on this computer.
(function (root) {
  'use strict';
  const cfg = {
    // Where the sign-up button goes. When affiliate is true, the page says Fetchlake may earn a commission.
    eodhdUrl: 'https://eodhd.com/register',
    eodhdPricingUrl: 'https://eodhd.com/pricing',
    affiliate: false,
  };

  async function call(method, path, headers) {
    let res;
    try {
      res = await fetch('/api' + path, { method, headers: headers || {} });
    } catch (e) {
      throw new Error('Can’t reach the Lab. Check it’s still running in your terminal, then reload the page.');
    }
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error((data && typeof data.detail === 'string' && data.detail) || 'Something went wrong (' + res.status + ').');
    return data;
  }

  root.Lab = Object.assign(root.Lab || {}, { Api: { cfg, call } });
})(this);
