'use strict';

const STATE_KEY = 'sop_state';
const PREF_KEY = 'sop_prefs';

const $ = (id) => document.getElementById(id);
const startBtn = $('startBtn');
const stopBtn = $('stopBtn');
const openBtn = $('openBtn');
const navOpt = $('navOpt');
const statusBox = $('statusBox');
const statusText = $('statusText');
const timerEl = $('timer');
const stepInfo = $('stepInfo');
const msg = $('msg');

let state = { recording: false, order: [], startedAt: 0 };
let busy = false;
let tick = null;

function showMsg(text) {
  if (!text) {
    msg.hidden = true;
    msg.textContent = '';
    return;
  }
  msg.hidden = false;
  msg.textContent = text;
}

function fmt(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return String(m).padStart(2, '0') + ':' + String(r).padStart(2, '0');
}

function render() {
  const count = (state.order || []).length;
  const rec = !!state.recording;

  statusBox.className = 'status ' + (rec ? 'rec' : 'idle');
  statusText.textContent = rec ? 'Recording…' : 'Not recording';
  startBtn.disabled = busy || rec;
  stopBtn.disabled = busy || !rec;
  navOpt.disabled = rec;

  if (rec) {
    timerEl.textContent = fmt(Date.now() - (state.startedAt || Date.now()));
    stepInfo.textContent = count + (count === 1 ? ' step captured' : ' steps captured');
  } else {
    timerEl.textContent = '';
    stepInfo.textContent = count ? 'Last recording: ' + count + (count === 1 ? ' step' : ' steps') : '';
  }

  openBtn.hidden = rec || count === 0;
  openBtn.textContent = 'Open last SOP (' + count + (count === 1 ? ' step)' : ' steps)');
}

async function loadState() {
  const r = await chrome.storage.local.get([STATE_KEY, PREF_KEY]);
  if (r[STATE_KEY]) state = r[STATE_KEY];
  if (r[PREF_KEY] && typeof r[PREF_KEY].captureNav === 'boolean') {
    navOpt.checked = r[PREF_KEY].captureNav;
  } else if (state.recording) {
    navOpt.checked = !!state.captureNav;
  }
  render();
}

function send(message) {
  return chrome.runtime.sendMessage(message).catch((e) => ({ ok: false, error: String(e && e.message || e) }));
}

startBtn.addEventListener('click', async () => {
  showMsg('');
  busy = true;
  render();
  await chrome.storage.local.set({ [PREF_KEY]: { captureNav: navOpt.checked } });
  const res = await send({ type: 'SOP_START', captureNav: navOpt.checked });
  busy = false;
  await loadState();
  if (!res || res.ok === false) {
    showMsg('Could not start recording: ' + ((res && res.error) || 'unknown error'));
  }
});

stopBtn.addEventListener('click', async () => {
  showMsg('');
  busy = true;
  render();
  const res = await send({ type: 'SOP_STOP' });
  busy = false;
  await loadState();
  if (!res || res.ok === false) {
    showMsg('Could not stop recording: ' + ((res && res.error) || 'unknown error'));
  } else if (!res.count) {
    showMsg('No steps were recorded. Click around on a web page while recording, then stop.');
  } else {
    window.close(); // the review tab has been opened
  }
});

openBtn.addEventListener('click', async () => {
  await send({ type: 'SOP_OPEN_REVIEW' });
  window.close();
});

chrome.storage.onChanged.addListener((changes, area) => {
  if (area === 'local' && changes[STATE_KEY] && changes[STATE_KEY].newValue) {
    state = changes[STATE_KEY].newValue;
    render();
  }
});

tick = setInterval(() => {
  if (state.recording) render();
}, 1000);

loadState();
