// Runs inside the .exe: unpacks the application beside it, then starts it from there.
const { getAsset, getAssetKeys } = require('node:sea');
const { appendFileSync, existsSync, mkdirSync, readFileSync, renameSync, statSync, writeFileSync } = require('node:fs');
const { spawn } = require('node:child_process');
const { dirname, join } = require('node:path');
const { createRequire } = require('node:module');

const home = dirname(process.execPath);
const app = join(home, 'app');
// There is no console window, so messages also go to a small log file and problems open as a page.
const logs = join(home, 'logs'), log = join(logs, 'app.log');
try {
  mkdirSync(logs, { recursive: true });
  if (existsSync(log) && statSync(log).size > 1e6) renameSync(log, join(logs, 'app-old.log'));
} catch {}
for (const level of ['log', 'error']) {
  const write = console[level].bind(console);
  console[level] = (...args) => {
    try { appendFileSync(log, `${new Date().toISOString()} ${args.map((a) => a?.stack ?? String(a)).join(' ')}\n`); } catch {}
    try { write(...args); } catch {}
  };
}
const safe = (s) => String(s).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
function stop(error) {
  console.error(error);
  const quiet = process.argv.some((a) => ['--no-browser', '--backup'].includes(a));
  try {
    const page = join(logs, 'problem.html');
    writeFileSync(page, `<!doctype html><meta charset="utf-8"><title>CAERPPRO could not start</title><body style="font:17px Segoe UI,sans-serif;max-width:620px;margin:12vh auto;padding:0 20px"><h1>CAERPPRO could not start</h1><p>${safe(error?.message ?? error)}</p><p>Your data has not been changed. Details are in <b>${safe(log)}</b>.</p>`);
    if (!quiet) spawn('explorer.exe', [page], { detached: true, stdio: 'ignore' }).unref();
  } catch {}
  setTimeout(() => process.exit(1), 500);
}
try {
  if (/[\\/]temp[\\/].*\.zip/i.test(home)) throw new Error('CAERPPRO was opened from inside the ZIP file. Close this page, right-click the ZIP file, choose Extract All, and then open CAERPPRO from the extracted folder.');
  process.env.CA_HOME = home;
  // The optional test files are placed beside the program once, on its very first start in a folder. Deleting them removes the option.
  const first = !existsSync(app) && !existsSync(join(home, 'data')) && !existsSync(join(home, 'Test_Data'));
  for (const key of getAssetKeys()) {
    const test = key.startsWith('Test_Data/');
    if (test && !first) continue;
    const target = join(test ? home : app, key);
    mkdirSync(dirname(target), { recursive: true });
    const content = Buffer.from(getAsset(key));
    // Unchanged files are left alone, so that later starts are quick.
    if (!existsSync(target) || !readFileSync(target).equals(content)) writeFileSync(target, content);
  }
  createRequire(join(app, 'start.cjs'))('./start.cjs')(process.argv.slice(2)).catch(stop);
} catch (e) { stop(e); }
