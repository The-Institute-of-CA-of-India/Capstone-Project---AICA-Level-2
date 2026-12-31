import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { once } from 'node:events';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createInterface } from 'node:readline/promises';
import { fileURLToPath } from 'node:url';
import { Accounts } from './src/accounts.mjs';
import { loadKey } from './src/common.mjs';
import { Engine } from './src/engine.mjs';
import { adminServer, Workstation } from './src/http.mjs';
import { memberServer } from './src/member-server.mjs';
import { Relay } from './src/relay.mjs';

const connector = fileURLToPath(new URL('./runtime/cloudflared.exe', import.meta.url));
const checksum = '6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264';
const emailPattern = /^[A-Z0-9][A-Z0-9._%+-]{0,63}@[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?(?:\.[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?)+$/i;
const quickUrl = /https:\/\/[a-z0-9]+(?:-[a-z0-9]+)*\.trycloudflare\.com(?=[\s|"'<>])/;

console.log('Share Sulabham v1 with one friend. Only sample records will be available.');
const input = createInterface({ input: process.stdin, output: process.stdout });
const email = (await input.question("Enter your friend's email address for access: ")).trim();
input.close();
if (email.length > 254 || !emailPattern.test(email)) throw new Error('Enter one exact email address.');

const data = await mkdtemp(join(tmpdir(), 'private-udin-v2-share-'));
const listeners = [];
let tunnel;
let accounts;
let relay;
let engine;
let workstation;
let timer;
let closing = false;

async function stop() {
  if (closing) return;
  closing = true;
  clearInterval(timer);
  if (tunnel && tunnel.exitCode === null && tunnel.signalCode === null) tunnel.kill();
  await Promise.all(listeners.map(server => new Promise(resolve => {
    server.close(resolve);
    server.closeAllConnections();
  })));
  await workstation?.currentOperation?.catch(() => {});
  for (const service of [engine, accounts, relay]) service?.db.close();
  await rm(data, { recursive: true, force: true, maxRetries: 3 }).catch(() => {});
}
for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, () => { void stop(); });

async function bind() {
  let handler;
  const bridge = createServer({ requestTimeout: 20_000, headersTimeout: 10_000, maxHeaderSize: 10_240 }, (request, response) => {
    if (handler) handler.emit('request', request, response);
    else response.writeHead(503, { 'Cache-Control': 'no-store' }).end('The demonstration is starting.');
  });
  const listening = once(bridge, 'listening');
  bridge.listen(0, '127.0.0.1');
  listeners.push(bridge);
  await listening;
  return { port: bridge.address().port, setHandler: value => { handler = value; } };
}

function startTunnel(port) {
  tunnel = spawn(connector, [
    'tunnel', '--no-autoupdate', '--protocol', 'http2', '--url', 'http://127.0.0.1:' + port,
    '--allowed-mail', email,
  ], { cwd: data, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
  return new Promise((resolve, reject) => {
    let address;
    let registered = false;
    const timeout = setTimeout(() => reject(new Error('The protected tunnel did not connect. Check your internet connection and approved outbound tunnel access.')), 45_000);
    const fail = () => {
      clearTimeout(timeout);
      reject(new Error('Cloudflare closed before the protected tunnel was ready.'));
    };
    tunnel.once('error', fail);
    tunnel.once('exit', fail);
    for (const output of [tunnel.stdout, tunnel.stderr]) {
      let log = '';
      output.setEncoding('utf8');
      output.on('data', text => {
        log = (log + text).slice(-12_000);
        address ||= quickUrl.exec(log)?.[0];
        registered ||= log.includes('Registered tunnel connection');
        if (address && registered) {
          clearTimeout(timeout);
          resolve(address);
        }
      });
    }
  });
}

try {
  if (createHash('sha256').update(await readFile(connector)).digest('hex') !== checksum) {
    throw new Error('The Cloudflare connector does not match its published checksum.');
  }
  const [guest, owner] = await Promise.all([bind(), bind()]);
  const key = loadKey(join(data, 'storage.key'), true);
  accounts = new Accounts(join(data, 'accounts.sqlite'), key);
  relay = new Relay(join(data, 'requests.sqlite'), key, true);
  engine = new Engine(join(data, 'engine'), key, true);
  workstation = new Workstation(engine, { localRelay: relay });
  console.log('Creating the email-protected sample link…');
  const url = new URL(await startTunnel(guest.port));
  if (closing) throw new Error('Sharing was stopped.');
  const localOwner = new URL('http://127.0.0.1:' + owner.port);
  owner.setHandler(adminServer(workstation, localOwner, url.origin, accounts));
  guest.setHandler(memberServer(relay, engine, accounts, url));
  const exchange = () => { void workstation.background().catch(() => console.error('Sample queue processing failed.')); };
  exchange();
  timer = setInterval(exchange, 2000);
  tunnel.once('exit', () => { console.error('The HTTPS link is offline.'); void stop(); });
  console.log('Share this HTTPS link: ' + url.origin);
  console.log('Open this administrator console on your laptop: ' + localOwner.origin);
  console.log('Your friend verifies their email, then requests an account. Approve it in this administrator console.');
  console.log('Keep your laptop awake and this window open. Press Ctrl+C to stop sharing.');
} catch (error) {
  console.error(error.message);
  await stop();
  process.exitCode = 1;
}
