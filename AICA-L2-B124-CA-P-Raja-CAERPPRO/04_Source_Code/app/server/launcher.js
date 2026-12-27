// Entry point for CAERPPRO.exe.
//   (no option)  serve the office network over HTTPS
//   --local      this computer only
//   --demo       fictional data, this computer only
//   --backup     write one backup and stop
import { existsSync, mkdirSync, readdirSync, rmSync } from 'node:fs';
import { get } from 'node:http';
import { connect, createServer as createPort } from 'node:net';
import { hostname } from 'node:os';
import { openDb } from './db.js';
import { createApp } from './app.js';
import { createSetup, hasUsers } from './setup.js';
import { addShortcut, openBrowser } from './desktop.js';
import { createDemo } from './seed.js';
import { officeCertificate, lanAddresses } from './certificate.js';
import { createMailer } from './mail.js';
import { runRetainers } from './retainers.js';
import { startUpdates } from './updates.js';
import { fail, today } from './util.js';
import { secretStore } from './secret.js';
import { APP_ID, DEFAULT_PORT, DEMO_DB, FOLDER_ID, LIVE_DB, VERSION, root } from './config.js';

const KEEP_BACKUPS = 30;

export function backup(db) {
  const dir = root('backups');
  mkdirSync(dir, { recursive: true });
  const target = `${dir}/office-${new Date().toISOString().replace(/[:.]/g, '-')}.db`;
  db.backupTo(target);
  for (const old of readdirSync(dir).filter((f) => /^office-.*\.db$/.test(f)).sort().slice(0, -KEEP_BACKUPS)) rmSync(`${dir}/${old}`);
  return target;
}

const listen = (server, port, host) => new Promise((resolve, reject) => { server.once('error', reject); server.listen(port, host, resolve); });
/** Who answers on a port: null when nobody does, otherwise its app mark ('' for any other program). Not fetch(), which refuses port 4190. */
const whoIsOn = (port) => new Promise((resolve) => {
  const req = get({ host: '127.0.0.1', port, path: '/api/config', timeout: 3000 }, (res) => { res.resume(); resolve(res.headers['x-app'] ?? ''); });
  req.on('timeout', () => { resolve(''); req.destroy(); });
  req.on('error', (e) => resolve(e.code === 'ECONNREFUSED' ? null : ''));
});
/** True when nothing holds the port, either for this computer only or for the office network. Quick, unlike a refused connection on Windows. */
const canHold = (port, host) => new Promise((resolve) => { const s = createPort(); s.once('error', () => resolve(false)); s.listen({ port, host, exclusive: true }, () => s.close(() => resolve(true))); });
const isFree = async (port) => await canHold(port, '127.0.0.1') && await canHold(port, '0.0.0.0');
/** One copy per folder: the first start holds a named pipe, and tells the later ones which address to open. */
let address = null, waiting = [];
const announce = (url) => { address = url; for (const s of waiting) s.end(url); waiting = []; };
function claimFolder(kind) {
  const pipe = `\\\\.\\pipe\\CAERPPRO-${FOLDER_ID}${kind}`;
  return new Promise((resolve, reject) => {
    const server = createPort((s) => { s.on('error', () => {}); if (address) s.end(address); else waiting.push(s); });
    server.once('error', (e) => {
      if (e.code !== 'EADDRINUSE') return reject(e);
      let url = '';
      const s = connect(pipe);
      s.setTimeout(60000, () => s.destroy(new Error('CAERPPRO is already starting but does not answer. Restart the computer and try again.')));
      s.on('data', (d) => { url += d; });
      s.on('error', (err) => reject(err.code ? e : err));
      return s.on('end', () => (url ? resolve(url) : reject(e)));
    });
    server.listen(pipe, () => { server.unref(); resolve(null); });
  });
}
/** Finds this same copy if it is open, or else a free port. Another copy on the usual port no longer stops a new one. */
async function choosePort(existing) {
  const fixed = Number(process.env.PORT), ports = fixed ? [fixed] : Array.from({ length: 10 }, (_, i) => DEFAULT_PORT + i);
  let free = null;
  const marks = await Promise.all(ports.map(async (port) => {
    if (await isFree(port)) return null;
    // Nobody answered: it was only another start checking the same port, or something that cannot be used.
    return await whoIsOn(port) ?? (await isFree(port) ? null : '');
  }));
  for (const [i, port] of ports.entries()) {
    const mark = marks[i];
    if (mark === APP_ID) return { port, running: true };
    if (mark?.endsWith(FOLDER_ID)) throw new Error(`An older version is open from this same folder. In it, choose Settings > This computer > Close CAERPPRO. Then start ${VERSION} again.`);
    // Versions before 2.0 carry no mark, so one of them could be using this very data.
    if (mark === '' && existing && port === DEFAULT_PORT) throw new Error(`An older CAERPPRO or another program is open on this computer (port ${port}). Close it, then start ${VERSION} again.`);
    if (mark === null && free === null) free = port;
  }
  if (free === null) throw new Error(`No free port was found (${ports[0]} to ${ports.at(-1)}). Restart the computer and try again.`);
  return { port: free, running: false };
}
/** Shows the setup page on this computer only, and waits until an account exists. */
async function firstSetup(port, show) {
  let ready;
  const finished = new Promise((resolve) => { ready = resolve; });
  const server = createApp(null, { setup: createSetup(ready, { prepare: officeCertificate, shortcut: addShortcut }) });
  await listen(server, port, '127.0.0.1');
  console.log(`CAERPPRO ${VERSION}: finish the setup at http://localhost:${port}`);
  announce(`http://localhost:${port}`);
  show(`http://localhost:${port}`);
  const result = await finished;
  await new Promise((resolve) => { server.close(resolve); setTimeout(() => server.closeAllConnections(), 300); });
  return result;
}

/** Another program can take the port, or the first copy can be closing, at just this moment. Then it looks again. */
export async function main(args) {
  for (let tries = 1; ; tries++) {
    try { return await start(args); } catch (e) {
      if (e.code !== 'EADDRINUSE' || tries === 5) throw e;
      await new Promise((resolve) => setTimeout(resolve, 1000));
    }
  }
}

let mine = false;
async function start(args) {
  let demo = args.includes('--demo'), shown = false;
  if (args.includes('--backup')) {
    if (!existsSync(LIVE_DB)) throw new Error('There is no database to back up yet.');
    const db = openDb(LIVE_DB);
    console.log('Backup written to ' + backup(db));
    return db.close();
  }
  if (!mine) {
    const open = await claimFolder(demo ? '-demo' : '');
    if (open) {
      console.log('CAERPPRO is already open. Showing it in the browser.');
      if (!args.includes('--no-browser')) openBrowser(open);
      return;
    }
    mine = true;
  }
  let ready;
  try { ready = hasUsers(LIVE_DB); } catch (e) { console.error(e); throw new Error('The data file (data\\office.db) cannot be read. This can happen when data files are replaced while CAERPPRO is open. Close every CAERPPRO, put the program in a new empty folder, and on its first page choose "Bring my data from an older version".'); }
  const { port, running } = await choosePort(ready), show = (url) => { if (!args.includes('--no-browser')) openBrowser(url); };
  if (running) {
    console.log('CAERPPRO is already running. Opening it in the browser.');
    show(`http://localhost:${port}`);
    return;
  }
  if (!demo && !ready) { ({ demo } = await firstSetup(port, show)); shown = true; }
  else if (demo && !hasUsers(DEMO_DB)) {
    createDemo();
    console.log('Demo sign-in details are in ' + root('data/demo-logins.txt'));
  } else if (!demo && hasUsers(DEMO_DB)) {
    const live = openDb(LIVE_DB);
    demo = live.meta('testing') === '1';
    live.close();
  }
  await serve({ demo, port, show, shown, args });
}

/** Opens one office, real or test, and keeps it open. */
async function serve({ demo, port, show, shown, args }) {
  const db = openDb(demo ? DEMO_DB : LIVE_DB);
  // Offices set up before this choice existed were always on the office network.
  const local = demo || args.includes('--local') || db.meta('network') === 'local';
  const tls = local ? undefined : officeCertificate();
  const scheme = tls ? 'https' : 'http';

  const mailer = createMailer(db, { secrets: secretStore });
  const control = {
    info: () => ({ demo, canFinishTesting: demo && hasUsers(LIVE_DB), network: demo ? 'local' : db.meta('network') ?? 'office', running: tls ? 'office' : 'local', address: `${scheme}://localhost:${port}`,
      others: tls ? [hostname(), ...lanAddresses()].map((host) => `https://${host}:${port}`) : [], certificate: tls?.cer ?? null, folder: root('') }),
    setNetwork(value, note) {
      if (demo) fail(409, 'Test data works on this computer only.');
      if (!['local', 'office'].includes(value)) fail(422, 'Choose who can use CAERPPRO.');
      db.setMeta('network', value); note();
      return { ok: true, restart: value !== (tls ? 'office' : 'local') };
    },
    /** Leaves the test data and opens the real office, which was made with the same sign-in. */
    finishTesting() {
      if (!demo || !hasUsers(LIVE_DB)) fail(409, 'This office is not in test mode.');
      const live = openDb(LIVE_DB), network = live.meta('network');
      live.setMeta('testing', '0');
      live.close();
      setTimeout(() => {
        server.close(() => { db.close(); serve({ demo: false, port, show, shown: true, args }).catch((e) => { console.error(e); process.exit(1); }); });
        server.closeAllConnections();
      }, 500);
      return { network };
    },
    stop() { setTimeout(() => { try { db.close(); } finally { process.exit(0); } }, 700); return { ok: true }; },
  };
  const server = createApp(db, { mailer, control, tls: tls && { pfx: tls.pfx, passphrase: tls.passphrase } });
  try { await listen(server, port, process.env.HOST || (local ? '127.0.0.1' : '0.0.0.0')); } catch (e) { db.close(); throw e; }

  announce(`${scheme}://localhost:${port}`);
  console.log(`\nCAERPPRO ${VERSION} is running${demo ? ' with TEST data' : ''}. Close it from Settings > This computer.\n`);
  console.log(`  On this computer:   ${scheme}://localhost:${port}`);
  if (tls) {
    for (const host of [hostname(), ...lanAddresses()]) console.log(`  On other computers: ${scheme}://${host}:${port}`);
    console.log(`\n  Install this certificate once on each office computer:\n    ${tls.cer}`);
    if (tls.renewed) console.log('  (A new certificate was just made. Computers holding an older one need this file again.)');
    console.log('\n  If Windows asks about the firewall, allow "Private networks" only.');
  }
  if (!demo) {
    const run = () => { try { console.log('Backup written: ' + backup(db)); } catch (e) { console.error('BACKUP FAILED: ' + e.message); } };
    run();
    setInterval(run, 24 * 3600e3);
    const retainers = () => { try { db.tx(() => runRetainers(db, today())); } catch (e) { console.error('RETAINERS: ' + e.message); } };
    retainers();
    setInterval(retainers, 3600e3);
    startUpdates(db);
    mailer.start();
  }
  if (!shown) show(`${scheme}://localhost:${port}`);
}
