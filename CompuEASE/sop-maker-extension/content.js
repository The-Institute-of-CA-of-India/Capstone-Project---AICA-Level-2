/*
 * SOP Maker - content script
 * Silently watches for left-clicks while a recording is active and tells the
 * background service worker where the click happened. Shows nothing on the page.
 */
(() => {
  'use strict';

  if (window.__sopMakerLoaded) return;
  window.__sopMakerLoaded = true;

  const STATE_KEY = 'sop_state';
  const MSG_KEY = '__sopMakerClick';
  let recording = false;
  let lastClick = { t: 0, x: -999, y: -999 };

  /* ---------- recording state (read straight from storage) ---------- */
  function applyState(st) {
    recording = !!(st && st.recording);
  }

  try {
    chrome.storage.local
      .get(STATE_KEY)
      .then((r) => applyState(r && r[STATE_KEY]))
      .catch(() => {});
    chrome.storage.onChanged.addListener((changes, area) => {
      if (area === 'local' && changes[STATE_KEY]) {
        applyState(changes[STATE_KEY].newValue);
      }
    });
  } catch (e) {
    /* extension context gone (e.g. extension was reloaded) */
  }

  /* ---------- helpers to describe the clicked element ---------- */
  function clean(str, max) {
    const s = String(str || '').replace(/\s+/g, ' ').trim();
    if (!max || s.length <= max) return s;
    return s.slice(0, max - 1).trim() + '…';
  }

  const INTERACTIVE =
    'a,button,input,select,textarea,summary,label,option,' +
    '[role="button"],[role="link"],[role="menuitem"],[role="tab"],[role="checkbox"],' +
    '[role="radio"],[role="switch"],[role="option"],[role="treeitem"],[onclick]';

  function labelOf(el) {
    try {
      const aria = el.getAttribute('aria-label');
      if (aria && aria.trim()) return clean(aria, 80);

      const by = el.getAttribute('aria-labelledby');
      if (by) {
        const txt = by
          .split(/\s+/)
          .map((id) => {
            const n = document.getElementById(id);
            return n ? n.textContent : '';
          })
          .join(' ');
        if (clean(txt)) return clean(txt, 80);
      }

      if (el.labels && el.labels.length) {
        const t = clean(el.labels[0].textContent, 80);
        if (t) return t;
      }

      const tag = el.tagName.toLowerCase();
      const type = (el.getAttribute('type') || '').toLowerCase();

      if (tag === 'input' && ['button', 'submit', 'reset'].includes(type)) {
        const v = clean(el.value, 80);
        if (v) return v;
      }

      const own = clean(el.innerText || el.textContent, 80);
      const isBig = (el.innerText || el.textContent || '').length > 80;
      if (own && !isBig) return own;

      const ph = el.getAttribute('placeholder');
      if (ph && ph.trim()) return clean(ph, 80);
      const title = el.getAttribute('title');
      if (title && title.trim()) return clean(title, 80);
      const alt = el.getAttribute('alt');
      if (alt && alt.trim()) return clean(alt, 80);
      const img = el.querySelector && el.querySelector('img[alt]');
      if (img && img.getAttribute('alt').trim()) return clean(img.getAttribute('alt'), 80);
      const name = el.getAttribute('name');
      if (name && name.trim()) return clean(name, 60);
    } catch (e) {
      /* ignore */
    }
    return '';
  }

  function kindOf(el) {
    const tag = el.tagName.toLowerCase();
    const role = (el.getAttribute('role') || '').toLowerCase();
    const type = (el.getAttribute('type') || 'text').toLowerCase();

    if (tag === 'a' || role === 'link') return 'link';
    if (tag === 'button' || role === 'button') return 'button';
    if (tag === 'input') {
      if (['button', 'submit', 'reset', 'image'].includes(type)) return 'button';
      if (type === 'checkbox') return 'checkbox';
      if (type === 'radio') return 'radio button';
      if (type === 'file') return 'file upload field';
      return 'field';
    }
    if (tag === 'textarea') return 'field';
    if (tag === 'select') return 'dropdown';
    if (tag === 'option' || role === 'option') return 'option';
    if (role === 'tab') return 'tab';
    if (role === 'menuitem') return 'menu item';
    if (role === 'checkbox' || role === 'switch') return 'toggle';
    if (role === 'radio') return 'radio button';
    if (tag === 'img') return 'image';
    if (tag === 'summary') return 'section';
    return 'item';
  }

  function describeClick(target) {
    try {
      let el = target && target.nodeType === 1 ? target : target && target.parentElement;
      if (!el) return 'Click on the highlighted area';
      const interactive = el.closest ? el.closest(INTERACTIVE) : null;
      if (interactive) el = interactive;

      const kind = kindOf(el);
      const label = labelOf(el);
      if (label) {
        if (kind === 'item') return 'Click on "' + label + '"';
        return 'Click on the "' + label + '" ' + kind;
      }
      if (kind === 'item') return 'Click on the highlighted area';
      return 'Click on the highlighted ' + kind;
    } catch (e) {
      return 'Click on the highlighted area';
    }
  }

  /* ---------- sending ---------- */
  function sendToBackground(payload) {
    try {
      const p = chrome.runtime.sendMessage({ type: 'SOP_CLICK', payload });
      if (p && typeof p.catch === 'function') p.catch(() => {});
    } catch (e) {
      /* extension context invalidated - ignore */
    }
  }

  function forward(payload) {
    if (window === window.top) {
      sendToBackground(payload);
    } else {
      try {
        window.parent.postMessage({ [MSG_KEY]: 1, payload }, '*');
      } catch (e) {
        /* ignore */
      }
    }
  }

  /* ---------- the click listener ---------- */
  function onMouseDown(e) {
    if (!recording || !e.isTrusted || e.button !== 0) return;

    // ignore the 2nd press of a double-click
    const now = Date.now();
    if (
      now - lastClick.t < 500 &&
      Math.abs(e.clientX - lastClick.x) < 12 &&
      Math.abs(e.clientY - lastClick.y) < 12
    ) {
      lastClick.t = now;
      return;
    }
    lastClick = { t: now, x: e.clientX, y: e.clientY };

    const target = (e.composedPath && e.composedPath()[0]) || e.target;
    forward({
      x: e.clientX,
      y: e.clientY,
      vw: window.innerWidth,
      vh: window.innerHeight,
      text: describeClick(target),
      url: location.href,
      title: document.title || ''
    });
  }

  window.addEventListener('mousedown', onMouseDown, true);

  /* ---------- clicks coming up from child iframes ---------- */
  window.addEventListener('message', (ev) => {
    const d = ev && ev.data;
    if (!d || typeof d !== 'object' || d[MSG_KEY] !== 1 || !d.payload) return;
    if (!recording) return;

    let frame = null;
    const frames = document.querySelectorAll('iframe,frame');
    for (let i = 0; i < frames.length; i++) {
      if (frames[i].contentWindow === ev.source) {
        frame = frames[i];
        break;
      }
    }
    if (!frame) return;

    const src = d.payload;
    if (typeof src.x !== 'number' || typeof src.y !== 'number') return;
    const r = frame.getBoundingClientRect();
    forward({
      x: src.x + r.left + frame.clientLeft,
      y: src.y + r.top + frame.clientTop,
      vw: window.innerWidth,
      vh: window.innerHeight,
      text: String(src.text || 'Click on the highlighted area').slice(0, 200),
      url: location.href,
      title: document.title || ''
    });
  });
})();
