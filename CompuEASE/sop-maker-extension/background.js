/*
 * SOP Maker - background service worker
 * - owns the recording state
 * - takes a screenshot for every click / page load
 * - paints the yellow click marker onto the screenshot
 * - stores steps in chrome.storage.local (unlimitedStorage)
 */
'use strict';

const STATE_KEY = 'sop_state';
const STEP_PREFIX = 'sop_step_';
const MIN_CAPTURE_GAP_MS = 650; // Chrome allows ~2 captureVisibleTab calls per second
const MAX_IMG_WIDTH = 1600;

let lastCaptureAt = 0;
let queue = Promise.resolve();

/* ------------------------------------------------------------------ */
/* small utilities                                                     */
/* ------------------------------------------------------------------ */
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** Run tasks strictly one after another so steps never interleave. */
function enqueue(task) {
  queue = queue
    .then(() => task())
    .catch((err) => console.error('[SOP Maker]', err));
  return queue;
}

/** Like enqueue, but resolves with the task's return value (never rejects). */
function enqueueValue(task) {
  return new Promise((resolve) => {
    enqueue(async () => {
      try {
        resolve(await task());
      } catch (err) {
        console.error('[SOP Maker]', err);
        resolve({ ok: false, error: String((err && err.message) || err) });
      }
    });
  });
}

function arrayBufferToBase64(buf) {
  const bytes = new Uint8Array(buf);
  const chunk = 0x8000;
  let bin = '';
  for (let i = 0; i < bytes.length; i += chunk) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  }
  return btoa(bin);
}

/* ------------------------------------------------------------------ */
/* state                                                               */
/* ------------------------------------------------------------------ */
async function getState() {
  const r = await chrome.storage.local.get(STATE_KEY);
  return Object.assign(
    {
      recording: false,
      captureNav: true,
      order: [],
      nextId: 1,
      startedAt: 0,
      lastNavUrl: '',
      lastStepType: ''
    },
    r[STATE_KEY] || {}
  );
}

async function setState(st) {
  await chrome.storage.local.set({ [STATE_KEY]: st });
}

async function setBadge(on) {
  try {
    await chrome.action.setBadgeText({ text: on ? 'REC' : '' });
    if (on) await chrome.action.setBadgeBackgroundColor({ color: '#dc2626' });
  } catch (e) {
    /* ignore */
  }
}

/* ------------------------------------------------------------------ */
/* screenshot + annotation                                             */
/* ------------------------------------------------------------------ */
async function captureTab(windowId) {
  const wait = MIN_CAPTURE_GAP_MS - (Date.now() - lastCaptureAt);
  if (wait > 0) await sleep(wait);

  const opts = { format: 'jpeg', quality: 92 };
  let lastErr = null;
  for (let attempt = 0; attempt < 4; attempt++) {
    try {
      lastCaptureAt = Date.now();
      return windowId == null
        ? await chrome.tabs.captureVisibleTab(opts)
        : await chrome.tabs.captureVisibleTab(windowId, opts);
    } catch (err) {
      lastErr = err;
      const msg = String((err && err.message) || err);
      if (/MAX_CAPTURE_VISIBLE_TAB_CALLS_PER_SECOND|quota|rate/i.test(msg)) {
        await sleep(800);
        continue;
      }
      throw err;
    }
  }
  throw lastErr || new Error('Screenshot failed');
}

function drawMarker(ctx, x, y, k) {
  const r = Math.max(18, 26 * k); // marker radius in image pixels
  const lw = Math.max(3, 3.5 * k);
  const halo = Math.max(1.5, 1.6 * k);
  const TAU = Math.PI * 2;

  ctx.save();

  // translucent yellow disc
  ctx.beginPath();
  ctx.arc(x, y, r, 0, TAU);
  ctx.fillStyle = 'rgba(255, 221, 0, 0.42)';
  ctx.fill();

  // dark halo (keeps the ring visible on yellow / white backgrounds)
  ctx.beginPath();
  ctx.arc(x, y, r, 0, TAU);
  ctx.lineWidth = lw + halo * 2;
  ctx.strokeStyle = 'rgba(20, 20, 20, 0.55)';
  ctx.stroke();

  // solid yellow ring
  ctx.beginPath();
  ctx.arc(x, y, r, 0, TAU);
  ctx.lineWidth = lw;
  ctx.strokeStyle = '#FFD400';
  ctx.stroke();

  // outer thin ring
  ctx.beginPath();
  ctx.arc(x, y, r * 1.45, 0, TAU);
  ctx.lineWidth = Math.max(2, lw * 0.55);
  ctx.strokeStyle = 'rgba(255, 212, 0, 0.9)';
  ctx.stroke();

  // centre dot
  ctx.beginPath();
  ctx.arc(x, y, Math.max(4, r * 0.2), 0, TAU);
  ctx.fillStyle = '#FFD400';
  ctx.fill();
  ctx.lineWidth = Math.max(1.5, 1.5 * k);
  ctx.strokeStyle = 'rgba(20, 20, 20, 0.85)';
  ctx.stroke();

  ctx.restore();
}

/**
 * Takes the raw screenshot (data URL), optionally paints the click marker,
 * downsizes to MAX_IMG_WIDTH and returns { dataUrl, w, h }.
 * `p` = { x, y, vw, vh } in CSS pixels of the page viewport, or null.
 */
async function annotate(shotDataUrl, p) {
  const blob = await (await fetch(shotDataUrl)).blob();
  const bmp = await createImageBitmap(blob);

  const scale = Math.min(1, MAX_IMG_WIDTH / bmp.width);
  const W = Math.max(1, Math.round(bmp.width * scale));
  const H = Math.max(1, Math.round(bmp.height * scale));

  const canvas = new OffscreenCanvas(W, H);
  const ctx = canvas.getContext('2d');
  ctx.drawImage(bmp, 0, 0, W, H);
  if (bmp.close) bmp.close();

  if (p && p.vw > 0 && p.vh > 0) {
    const cx = (p.x / p.vw) * W;
    const cy = (p.y / p.vh) * H;
    if (cx >= 0 && cy >= 0 && cx <= W && cy <= H) {
      drawMarker(ctx, cx, cy, W / p.vw);
    }
  }

  const out = await canvas.convertToBlob({ type: 'image/jpeg', quality: 0.85 });
  const b64 = arrayBufferToBase64(await out.arrayBuffer());
  return { dataUrl: 'data:image/jpeg;base64,' + b64, w: W, h: H };
}

/* ------------------------------------------------------------------ */
/* adding steps                                                        */
/* ------------------------------------------------------------------ */
async function addStep(st, data) {
  const id = st.nextId;
  st.nextId = id + 1;
  st.order = st.order.concat([id]);
  st.lastStepType = data.type;
  if (data.type === 'nav') st.lastNavUrl = data.url;
  await chrome.storage.local.set({
    [STEP_PREFIX + id]: Object.assign({ id }, data),
    [STATE_KEY]: st
  });
}

async function handleClick(p, tab) {
  if (!p || !tab || tab.id == null) return;
  let st = await getState();
  if (!st.recording) return;

  const t = await chrome.tabs.get(tab.id).catch(() => null);
  if (!t || !t.active) return;

  const shot = await captureTab(t.windowId);
  const img = await annotate(shot, {
    x: Number(p.x),
    y: Number(p.y),
    vw: Number(p.vw),
    vh: Number(p.vh)
  });

  st = await getState();
  if (!st.recording) return;
  await addStep(st, {
    type: 'click',
    text: String(p.text || 'Click on the highlighted area'),
    url: String(p.url || t.url || ''),
    pageTitle: String(p.title || t.title || ''),
    image: img.dataUrl,
    w: img.w,
    h: img.h,
    ts: Date.now()
  });
}

/** Screenshot of the page itself (no click marker) - page loads / tab switches. */
async function captureNavStep(tabId) {
  let st = await getState();
  if (!st.recording || !st.captureNav) return;

  let t = await chrome.tabs.get(tabId).catch(() => null);
  if (!t || !t.active || !/^https?:/i.test(t.url || '')) return;

  // ignore duplicate events for the same page with no click in between
  if (st.lastStepType === 'nav' && st.lastNavUrl === t.url) return;

  await sleep(500); // let the page paint
  t = await chrome.tabs.get(tabId).catch(() => null);
  if (!t || !t.active || !/^https?:/i.test(t.url || '')) return;

  const shot = await captureTab(t.windowId);
  const img = await annotate(shot, null);

  st = await getState();
  if (!st.recording) return;
  const title = (t.title || '').trim();
  await addStep(st, {
    type: 'nav',
    text: title ? 'Open the page "' + title.slice(0, 100) + '"' : 'Open ' + t.url.slice(0, 120),
    url: t.url,
    pageTitle: title,
    image: img.dataUrl,
    w: img.w,
    h: img.h,
    ts: Date.now()
  });
}

/* ------------------------------------------------------------------ */
/* start / stop / open review                                          */
/* ------------------------------------------------------------------ */
async function injectIntoOpenTabs() {
  let tabs = [];
  try {
    tabs = await chrome.tabs.query({ url: ['http://*/*', 'https://*/*'] });
  } catch (e) {
    return;
  }
  await Promise.all(
    tabs.map((t) =>
      chrome.scripting
        .executeScript({ target: { tabId: t.id, allFrames: true }, files: ['content.js'] })
        .catch(() => {})
    )
  );
}

async function startRecording(captureNav) {
  const all = await chrome.storage.local.get(null);
  const old = Object.keys(all).filter((k) => k.startsWith(STEP_PREFIX));
  if (old.length) await chrome.storage.local.remove(old);

  const st = {
    recording: true,
    captureNav: !!captureNav,
    order: [],
    nextId: 1,
    startedAt: Date.now(),
    lastNavUrl: '',
    lastStepType: ''
  };
  await setState(st);
  await setBadge(true);
  await injectIntoOpenTabs();

  if (st.captureNav) {
    try {
      const tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
      if (tabs[0]) await captureNavStep(tabs[0].id);
    } catch (e) {
      console.error('[SOP Maker] initial capture failed', e);
    }
  }
  return { ok: true };
}

async function stopRecording() {
  const st = await getState();
  st.recording = false;
  await setState(st);
  await setBadge(false);
  return { ok: true, count: st.order.length };
}

async function openReview() {
  const url = chrome.runtime.getURL('review.html');
  const existing = await chrome.tabs.query({ url }).catch(() => []);
  if (existing && existing.length) {
    await chrome.tabs.update(existing[0].id, { active: true });
    await chrome.windows.update(existing[0].windowId, { focused: true }).catch(() => {});
    await chrome.tabs.reload(existing[0].id).catch(() => {});
  } else {
    await chrome.tabs.create({ url });
  }
}

/* ------------------------------------------------------------------ */
/* wiring                                                              */
/* ------------------------------------------------------------------ */
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || typeof msg.type !== 'string') return false;

  switch (msg.type) {
    case 'SOP_CLICK':
      if (sender && sender.tab) {
        const tab = sender.tab;
        const payload = msg.payload;
        enqueue(() => handleClick(payload, tab));
      }
      sendResponse({ ok: true });
      return false;

    case 'SOP_START':
      enqueueValue(() => startRecording(msg.captureNav)).then(sendResponse);
      return true;

    case 'SOP_STOP':
      enqueueValue(async () => {
        const res = await stopRecording();
        if (res.count > 0) await openReview();
        return res;
      }).then(sendResponse);
      return true;

    case 'SOP_OPEN_REVIEW':
      enqueueValue(async () => {
        await openReview();
        return { ok: true };
      }).then(sendResponse);
      return true;

    default:
      return false;
  }
});

// page loads (complete) in the active tab
chrome.tabs.onUpdated.addListener((tabId, info) => {
  if (info.status === 'complete') enqueue(() => captureNavStep(tabId));
});

// switching to another tab
chrome.tabs.onActivated.addListener((info) => {
  enqueue(() => captureNavStep(info.tabId));
});

// keep the REC badge right after the service worker wakes up / browser restarts
getState()
  .then((st) => setBadge(st.recording))
  .catch(() => {});
