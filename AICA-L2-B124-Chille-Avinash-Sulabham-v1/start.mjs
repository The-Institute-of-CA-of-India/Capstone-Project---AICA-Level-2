import { once } from 'node:events';
import { homedir } from 'node:os';
import { join, resolve } from 'node:path';
import { Accounts } from './src/accounts.mjs';
import { loadKey } from './src/common.mjs';
import { Engine } from './src/engine.mjs';
import { adminServer, Workstation } from './src/http.mjs';
import { memberServer } from './src/member-server.mjs';
import { Relay } from './src/relay.mjs';

const guestPort = Number(process.env.PRIVATE_UDIN_V2_GUEST_PORT ?? 8792);
const ownerPort = Number(process.env.PRIVATE_UDIN_V2_OWNER_PORT ?? 8793);
if (![guestPort, ownerPort].every(port => Number.isInteger(port) && port >= 1024 && port <= 65535) || guestPort === ownerPort) {
  throw new Error('Choose two distinct local ports.');
}
const args = process.argv.slice(2);
const demo = args.includes('--sample');
const localOrigin = 'http://127.0.0.1:' + guestPort;
const origin = new URL(args.find(value => value !== '--sample') ?? localOrigin);
if (origin.origin !== localOrigin &&
    (origin.protocol !== 'https:' || !origin.hostname.endsWith('.ts.net') || origin.port)) {
  throw new Error('Use your private Tailscale Serve HTTPS address, or omit it for the local preview.');
}
if (origin.username || origin.password || origin.pathname !== '/' || origin.search || origin.hash) {
  throw new Error('Use the base portal address without a page path or credentials.');
}
const profile = process.env.LOCALAPPDATA || homedir();
const data = resolve(process.env.PRIVATE_UDIN_V2_DATA ?? join(profile, 'Sulabham v1'));
const modeDir = join(data, demo ? 'sample' : 'live');
const key = loadKey(join(data, 'storage.key'), true);
const relay = new Relay(join(modeDir, 'requests.sqlite'), key, demo);
const engine = new Engine(join(modeDir, 'engine'), key, demo);
const accounts = new Accounts(join(data, 'accounts.sqlite'), key);
const workstation = new Workstation(engine, { localRelay: relay });
const ownerOrigin = new URL('http://127.0.0.1:' + ownerPort);
const owner = adminServer(workstation, ownerOrigin, origin.origin, accounts);
const guest = memberServer(relay, engine, accounts, origin);
const listeners = [owner, guest];

try {
  await Promise.all([[owner, ownerPort], [guest, guestPort]].map(async ([server, port]) => {
    const listening = once(server, 'listening');
    server.listen(port, '127.0.0.1');
    await listening;
  }));
} catch (error) {
  for (const listener of listeners) listener.close();
  throw error;
}
function exchange() {
  void workstation.background().catch(error => console.error('Local portal processing failed:', error.code ?? error.name));
}
exchange();
const timer = setInterval(exchange, 2000);
let stopping = false;
async function stop() {
  if (stopping) return;
  stopping = true;
  clearInterval(timer);
  await Promise.all(listeners.map(listener => new Promise(resolveClose => listener.close(resolveClose))));
  await workstation.currentOperation?.catch(() => {});
  for (const service of [engine, relay, accounts]) service.db.close();
}
for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, () => { void stop(); });
console.log(demo ? 'Sulabham v1 — sample mode' : 'Sulabham v1 — live ICAI workflow');
console.log('Administrator console: ' + ownerOrigin.origin);
console.log('Member portal: ' + origin.origin);
console.log('Keep this window open while using the portal.');
