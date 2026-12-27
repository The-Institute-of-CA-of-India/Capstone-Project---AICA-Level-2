// Turns a finished HTML page into a PDF with the Edge or Chrome already on the computer. Works offline.
import { execFile } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const PREFIX = 'caerppro-', bases = [process.env['ProgramFiles(x86)'], process.env.ProgramFiles, process.env.LOCALAPPDATA].filter(Boolean);
const installed = () => ['Microsoft/Edge/Application/msedge.exe', 'Google/Chrome/Application/chrome.exe'].map((path) => bases.map((base) => join(base, path)).find((file) => existsSync(file))).filter(Boolean);
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const remove = (dir) => { try { rmSync(dir, { recursive: true, force: true, maxRetries: 3, retryDelay: 200 }); } catch { /* still in use: swept up later */ } };

/** Work folders a browser was still holding when we finished with them. */
function sweep() {
  for (const name of readdirSync(tmpdir()).filter((n) => n.startsWith(PREFIX))) {
    const dir = join(tmpdir(), name);
    try { if (Date.now() - statSync(dir).mtimeMs > 3600e3) remove(dir); } catch { /* already gone */ }
  }
}

/** The finished file, or null while it is missing or half written. */
function finished(file) {
  try { const data = readFileSync(file); return data.subarray(0, 5).toString() === '%PDF-' && data.subarray(-32).toString('latin1').includes('%%EOF') ? data : null; } catch { return null; }
}

/** The browser may hand over to a second process and exit at once, so the file is awaited, not the exit. */
export async function printWith(exe, html, { run = execFile, afterExit = 20000, afterFailure = 3000, limit = 45000 } = {}) {
  const dir = mkdtempSync(join(tmpdir(), PREFIX)), page = join(dir, 'page.html'), pdf = join(dir, 'page.pdf');
  try {
    writeFileSync(page, html);
    let until = Date.now() + limit, problem = 'no file was made in time';
    const stop = (error) => { until = Math.min(until, Date.now() + (error ? afterFailure : afterExit)); if (error) problem = `it stopped with ${error.code ?? error.message}`; };
    try {
      run(exe, ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--disable-sync', '--no-pdf-header-footer', '--do-not-de-elevate',
        `--user-data-dir=${join(dir, 'profile')}`, `--print-to-pdf=${pdf}`, pathToFileURL(page).href], { windowsHide: true, timeout: limit }, stop);
    } catch (error) { stop(error); }
    for (;;) {
      const data = finished(pdf);
      if (data) return data;
      if (Date.now() > until) throw new Error(problem);
      await wait(100);
    }
  } finally { remove(dir); }
}

async function print(html) {
  const browsers = installed();
  if (!browsers.length) throw new Error('Microsoft Edge or Google Chrome is needed on the server computer to make PDFs.');
  sweep();
  for (const exe of browsers) {
    try { return await printWith(exe, html); } catch (e) { console.error(`PDF: ${exe}: ${e.message}`); }
  }
  throw new Error('The PDF could not be made on this computer.');
}

let last = Promise.resolve();
/** One at a time, so a burst of invoices cannot start dozens of browsers. */
export function makePdf(html) {
  const job = last.then(() => print(html));
  last = job.catch(() => {});
  return job;
}

/** Shown when no PDF can be made, so the document can still be printed or saved. */
export const printable = (html) => html.replace(/<body>/, '<body><style>@media print{.no-print{display:none}}</style><p class="no-print" style="background:#fff3cd;padding:10px 14px;border-radius:6px">The PDF could not be made automatically. Press <b>Ctrl+P</b> and choose <b>Save as PDF</b> to keep this document.</p>');
