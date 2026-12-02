// Runs on mail.google.com. Drives Gmail's own compose window so mail is sent from
// whichever Google account is signed in to this Chrome (no Google Cloud / OAuth).
(() => {
  if (window.__maaGmailLoaded) return;
  window.__maaGmailLoaded = true;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const visible = (el) => !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
  async function waitFor(fn, timeout = 30000, step = 400) {
    const t0 = Date.now();
    while (Date.now() - t0 < timeout) { const v = fn(); if (v) return v; await sleep(step); }
    return null;
  }

  function accountEmail() {
    const links = document.querySelectorAll('a[aria-label*="Google Account"], a[href*="SignOutOptions"]');
    for (const a of links) {
      const m = (a.getAttribute('aria-label') || '').match(/[\w.+-]+@[\w.-]+\.\w+/);
      if (m) return m[0];
    }
    return null;
  }

  const sendButton = () => [...document.querySelectorAll('[role="button"][aria-label^="Send"], [role="button"][data-tooltip^="Send"], div.T-I.aoO')]
    .filter(visible)
    .find((b) => !/schedule|later|feedback|option/i.test(b.getAttribute('aria-label') || b.getAttribute('data-tooltip') || ''));

  function toFile(f) {
    const bin = atob(f.b64);
    const u8 = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
    return new File([u8], f.name, { type: f.mime || 'application/octet-stream' });
  }

  const commands = {
    ping: async () => ({ ok: true }),

    whoami: async ({ quick } = {}) => {
      const email = quick ? accountEmail() : await waitFor(accountEmail, 30000, 500);
      return email ? { ok: true, email } : { ok: false, error: 'Not signed in to Gmail in this Chrome profile' };
    },

    // The compose window is opened by URL (to/cc/subject/body prefilled); this attaches files and sends.
    attachAndSend: async ({ files = [], html = '' }) => {
      const fileInput = () => document.querySelector('input[type="file"][name="Filedata"]') || document.querySelector('input[type="file"]');
      const input = await waitFor(fileInput, 45000);
      if (!input) return { ok: false, error: 'Gmail compose window did not open (is Gmail signed in?)' };
      if (html) {
        // Replace the plain-text body (prefilled from the URL) with a formatted version, e.g. the summary table.
        const bodyEl = await waitFor(() => document.querySelector('div[aria-label="Message Body"][contenteditable="true"], div[role="textbox"][g_editable="true"]'), 15000);
        if (bodyEl) { bodyEl.innerHTML = html; bodyEl.dispatchEvent(new Event('input', { bubbles: true })); await sleep(500); }
      }
      if (files.length) {
        const dt = new DataTransfer();
        files.forEach((f) => dt.items.add(toFile(f)));
        input.files = dt.files;
        input.dispatchEvent(new Event('change', { bubbles: true }));
        const names = files.map((f) => f.name);
        const attached = await waitFor(() => {
          const t = document.body.innerText;
          return names.every((n) => t.includes(n)) && !document.querySelector('[role="progressbar"]');
        }, 240000, 500);
        if (!attached) return { ok: false, error: 'Attachments did not finish uploading in Gmail' };
        await sleep(1500);
      }
      const btn = await waitFor(sendButton, 15000);
      if (!btn) {
        const seen = [...document.querySelectorAll('[role="button"]')].filter(visible).map((b) => b.getAttribute('aria-label') || b.getAttribute('data-tooltip') || '').filter(Boolean).slice(0, 12).join(' | ');
        return { ok: false, error: `Gmail Send button not found (buttons seen: ${seen})` };
      }
      btn.click();
      const sent = await waitFor(() => !sendButton() || /message sent/i.test(document.body.innerText), 90000, 500);
      if (!sent) return { ok: false, error: 'Gmail did not confirm the send' };
      await sleep(1500);
      return { ok: true };
    },
  };

  chrome.runtime.onMessage.addListener((msg, _s, reply) => {
    const fn = msg && commands[msg.cmd];
    if (!fn) return false;
    fn(msg).then(reply, (e) => reply({ ok: false, error: String(e) }));
    return true;
  });
})();
