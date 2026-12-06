/*
 * SOP Maker - review page
 * Lets you edit the recorded steps and export the SOP as a PDF (jsPDF, bundled locally).
 */
'use strict';

const STATE_KEY = 'sop_state';
const STEP_PREFIX = 'sop_step_';
const META_KEY = 'sop_meta';

const $ = (id) => document.getElementById(id);
const stepsEl = $('steps');
const countEl = $('count');
const emptyEl = $('empty');
const recBanner = $('recBanner');
const errBanner = $('errBanner');
const titleInput = $('titleInput');
const purposeInput = $('purposeInput');
const pdfBtn = $('pdfBtn');
const discardBtn = $('discardBtn');

let steps = []; // [{ id, type, text, url, pageTitle, image, w, h, ts }]
let recording = false;
const saveTimers = {};
let metaTimer = null;
let discardArmed = false;
let discardTimer = null;

/* ------------------------------------------------------------------ */
/* helpers                                                             */
/* ------------------------------------------------------------------ */
function showError(text) {
  errBanner.hidden = !text;
  errBanner.textContent = text || '';
}

async function readAll() {
  const all = await chrome.storage.local.get(null);
  const st = all[STATE_KEY] || { order: [], recording: false };
  const meta = all[META_KEY] || {};
  const list = (st.order || []).map((id) => all[STEP_PREFIX + id]).filter(Boolean);
  return { st, meta, list };
}

async function persistOrder() {
  const r = await chrome.storage.local.get(STATE_KEY);
  const st = r[STATE_KEY] || { order: [] };
  st.order = steps.map((s) => s.id);
  await chrome.storage.local.set({ [STATE_KEY]: st });
}

function saveStepSoon(step) {
  clearTimeout(saveTimers[step.id]);
  saveTimers[step.id] = setTimeout(() => {
    chrome.storage.local.set({ [STEP_PREFIX + step.id]: step }).catch(() => {});
  }, 400);
}

function saveMetaSoon() {
  clearTimeout(metaTimer);
  metaTimer = setTimeout(() => {
    chrome.storage.local
      .set({ [META_KEY]: { title: titleInput.value, purpose: purposeInput.value } })
      .catch(() => {});
  }, 400);
}

/* ------------------------------------------------------------------ */
/* rendering                                                           */
/* ------------------------------------------------------------------ */
function makeTool(label, title, cls, handler, disabled) {
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'tool' + (cls ? ' ' + cls : '');
  b.textContent = label;
  b.title = title;
  b.disabled = !!disabled;
  b.addEventListener('click', handler);
  return b;
}

function render() {
  stepsEl.textContent = '';
  countEl.textContent = steps.length + (steps.length === 1 ? ' step' : ' steps');
  emptyEl.hidden = steps.length > 0;
  recBanner.hidden = !recording;
  pdfBtn.disabled = steps.length === 0;
  discardBtn.disabled = steps.length === 0 || recording;

  steps.forEach((step, i) => {
    const card = document.createElement('section');
    card.className = 'card step';

    const head = document.createElement('div');
    head.className = 'step-head';

    const num = document.createElement('div');
    num.className = 'num';
    num.textContent = String(i + 1);

    const body = document.createElement('div');
    body.className = 'step-body';
    const ta = document.createElement('textarea');
    ta.rows = 2;
    ta.maxLength = 400;
    ta.value = step.text || '';
    ta.addEventListener('input', () => {
      step.text = ta.value;
      saveStepSoon(step);
    });
    const url = document.createElement('div');
    url.className = 'url';
    url.textContent = step.url || '';
    body.appendChild(ta);
    body.appendChild(url);

    const tools = document.createElement('div');
    tools.className = 'tools';
    tools.appendChild(
      makeTool('↑', 'Move up', '', () => moveStep(i, -1), recording || i === 0)
    );
    tools.appendChild(
      makeTool('↓', 'Move down', '', () => moveStep(i, 1), recording || i === steps.length - 1)
    );
    tools.appendChild(makeTool('✕', 'Delete step', 'del', () => deleteStep(i), recording));

    head.appendChild(num);
    head.appendChild(body);
    head.appendChild(tools);

    const shot = document.createElement('div');
    shot.className = 'shot';
    const img = document.createElement('img');
    img.alt = 'Screenshot for step ' + (i + 1);
    img.src = step.image;
    shot.appendChild(img);

    card.appendChild(head);
    card.appendChild(shot);
    stepsEl.appendChild(card);
  });
}

async function moveStep(i, delta) {
  const j = i + delta;
  if (j < 0 || j >= steps.length) return;
  const tmp = steps[i];
  steps[i] = steps[j];
  steps[j] = tmp;
  render();
  await persistOrder();
}

async function deleteStep(i) {
  const [removed] = steps.splice(i, 1);
  render();
  if (removed) {
    clearTimeout(saveTimers[removed.id]);
    await chrome.storage.local.remove(STEP_PREFIX + removed.id);
  }
  await persistOrder();
}

/* ------------------------------------------------------------------ */
/* discard (two clicks, no popup dialogs)                              */
/* ------------------------------------------------------------------ */
discardBtn.addEventListener('click', async () => {
  if (!discardArmed) {
    discardArmed = true;
    discardBtn.textContent = 'Click again to delete everything';
    discardBtn.classList.add('confirm');
    discardTimer = setTimeout(resetDiscard, 4000);
    return;
  }
  resetDiscard();
  const all = await chrome.storage.local.get(null);
  const keys = Object.keys(all).filter((k) => k.startsWith(STEP_PREFIX));
  if (keys.length) await chrome.storage.local.remove(keys);
  const st = all[STATE_KEY] || {};
  st.order = [];
  st.recording = false;
  await chrome.storage.local.set({ [STATE_KEY]: st });
  steps = [];
  render();
});

function resetDiscard() {
  clearTimeout(discardTimer);
  discardArmed = false;
  discardBtn.textContent = 'Discard SOP';
  discardBtn.classList.remove('confirm');
}

/* ------------------------------------------------------------------ */
/* PDF                                                                 */
/* ------------------------------------------------------------------ */

/** jsPDF's built-in fonts only know Latin-1, so map/neutralise anything else. */
function pdfSafe(str) {
  return String(str == null ? '' : str)
    .replace(/[‘’‚′]/g, "'")
    .replace(/[“”„″]/g, '"')
    .replace(/[–—−]/g, '-')
    .replace(/…/g, '...')
    .replace(/[     ]/g, ' ')
    .replace(/[​-‍﻿]/g, '')
    .replace(/•/g, '-')
    .replace(/[\r\n\t]+/g, ' ')
    .replace(/[^\x20-\x7E\xA1-\xFF]/g, '?');
}

function slug(str) {
  const s = String(str || '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60);
  return s || 'sop';
}

function naturalSize(dataUrl) {
  return new Promise((resolve) => {
    const im = new Image();
    im.onload = () => resolve({ w: im.naturalWidth, h: im.naturalHeight });
    im.onerror = () => resolve({ w: 16, h: 9 });
    im.src = dataUrl;
  });
}

async function buildPdf() {
  if (!window.jspdf || !window.jspdf.jsPDF) throw new Error('PDF library failed to load.');
  const { jsPDF } = window.jspdf;

  const doc = new jsPDF({ unit: 'mm', format: 'a4', compress: true });
  const sf = doc.internal.scaleFactor;
  const PW = 210;
  const PH = 297;
  const M = 15;
  const CW = PW - 2 * M;
  const BOTTOM = PH - 18;
  const MAX_IMG_H = 150;
  const LH_FACTOR = 1.3;
  doc.setLineHeightFactor(LH_FACTOR);
  const lineMM = (pt) => (pt * LH_FACTOR) / sf;

  const title = pdfSafe(titleInput.value.trim() || 'Standard Operating Procedure');
  const purpose = pdfSafe(purposeInput.value.trim());
  const dateStr = pdfSafe(
    new Date().toLocaleDateString(undefined, { year: 'numeric', month: 'long', day: 'numeric' })
  );

  /* ---- header ---- */
  let y = M;
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(22);
  doc.setTextColor(15, 23, 42);
  const titleLines = doc.splitTextToSize(title, CW);
  doc.text(titleLines, M, y + 7);
  y += titleLines.length * lineMM(22) + 3;

  doc.setFillColor(255, 212, 0);
  doc.rect(M, y, CW, 1.2, 'F');
  y += 5;

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9.5);
  doc.setTextColor(100, 116, 139);
  doc.text(dateStr + '   |   ' + steps.length + (steps.length === 1 ? ' step' : ' steps'), M, y + 3);
  y += 8;

  if (purpose) {
    doc.setFontSize(11);
    doc.setTextColor(51, 65, 85);
    const pl = doc.splitTextToSize(purpose, CW);
    doc.text(pl, M, y + 3.5);
    y += pl.length * lineMM(11) + 4;
  }
  y += 3;

  /* ---- steps ---- */
  for (let i = 0; i < steps.length; i++) {
    const step = steps[i];

    doc.setFont('helvetica', 'bold');
    doc.setFontSize(12);
    const descLines = doc.splitTextToSize(pdfSafe(step.text) || 'Step ' + (i + 1), CW - 12);
    const headH = Math.max(9, 1.8 + descLines.length * lineMM(12));

    let w = Number(step.w);
    let h = Number(step.h);
    if (!(w > 0 && h > 0)) {
      const nat = await naturalSize(step.image);
      w = nat.w;
      h = nat.h;
    }
    let imgW = Math.min(CW, 160);
    let imgH = (imgW * h) / w;
    if (imgH > MAX_IMG_H) {
      imgH = MAX_IMG_H;
      imgW = (imgH * w) / h;
    }

    const urlText = pdfSafe(step.url);
    const blockH = headH + 5.5 + 1 + imgH + 9;
    if (y + blockH > BOTTOM && y > M + 1) {
      doc.addPage();
      y = M;
    }

    // numbered yellow badge
    doc.setFillColor(255, 212, 0);
    doc.circle(M + 4.5, y + 4.5, 4.5, 'F');
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(10);
    doc.setTextColor(30, 41, 59);
    doc.text(String(i + 1), M + 4.5, y + 5.9, { align: 'center' });

    // description
    doc.setFontSize(12);
    doc.setTextColor(15, 23, 42);
    doc.text(descLines, M + 12, y + 5.6);
    y += headH;

    // url (one line, shortened)
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(8);
    doc.setTextColor(120, 130, 145);
    let urlLine = doc.splitTextToSize(urlText, CW - 12)[0] || '';
    if (urlLine && urlLine.length < urlText.length) urlLine = urlLine.slice(0, -3) + '...';
    doc.text(urlLine, M + 12, y + 3);
    y += 5.5 + 1;

    // screenshot with thin border
    const imgX = M + (CW - imgW) / 2;
    doc.addImage(step.image, 'JPEG', imgX, y, imgW, imgH, 'step' + step.id, 'FAST');
    doc.setDrawColor(203, 213, 225);
    doc.setLineWidth(0.3);
    doc.rect(imgX, y, imgW, imgH, 'S');
    y += imgH + 9;
  }

  /* ---- footer on every page ---- */
  const pages = doc.getNumberOfPages();
  for (let p = 1; p <= pages; p++) {
    doc.setPage(p);
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(8);
    doc.setTextColor(148, 163, 184);
    let ft = title;
    if (ft.length > 70) ft = ft.slice(0, 67) + '...';
    doc.text(ft, M, PH - 9);
    doc.text('Page ' + p + ' of ' + pages, PW - M, PH - 9, { align: 'right' });
  }

  const d = new Date();
  const stamp =
    d.getFullYear() +
    '-' +
    String(d.getMonth() + 1).padStart(2, '0') +
    '-' +
    String(d.getDate()).padStart(2, '0');
  return { doc, fileName: slug(titleInput.value) + '-' + stamp + '.pdf' };
}

pdfBtn.addEventListener('click', async () => {
  showError('');
  if (!steps.length) return;
  const label = pdfBtn.innerHTML;
  pdfBtn.disabled = true;
  pdfBtn.textContent = 'Building PDF…';
  try {
    await new Promise((r) => setTimeout(r, 30)); // let the button repaint
    const { doc, fileName } = await buildPdf();
    doc.save(fileName);
  } catch (err) {
    console.error(err);
    showError('Could not create the PDF: ' + ((err && err.message) || err));
  } finally {
    pdfBtn.innerHTML = label;
    pdfBtn.disabled = steps.length === 0;
  }
});

/* ------------------------------------------------------------------ */
/* init                                                                */
/* ------------------------------------------------------------------ */
titleInput.addEventListener('input', saveMetaSoon);
purposeInput.addEventListener('input', saveMetaSoon);

chrome.storage.onChanged.addListener((changes, area) => {
  if (area !== 'local' || !changes[STATE_KEY]) return;
  const st = changes[STATE_KEY].newValue || { order: [], recording: false };
  const order = st.order || [];
  const sameOrder =
    order.length === steps.length && order.every((id, i) => steps[i] && steps[i].id === id);
  if (!!st.recording !== recording || !sameOrder) {
    // only re-sync when someone else changed things (e.g. recording still running)
    load().catch(() => {});
  }
});

async function load() {
  const { st, meta, list } = await readAll();
  recording = !!st.recording;
  steps = list;
  if (document.activeElement !== titleInput) titleInput.value = meta.title || '';
  if (document.activeElement !== purposeInput) purposeInput.value = meta.purpose || '';
  render();
}

load().catch((err) => showError('Could not load the recording: ' + ((err && err.message) || err)));
