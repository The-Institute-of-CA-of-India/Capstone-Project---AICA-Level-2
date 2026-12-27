import { readFileSync, existsSync } from 'node:fs';
import { openDb } from './db.js';
import { createApp } from './app.js';
import { createMailer } from './mail.js';
import { secretStore } from './secret.js';
import { DEFAULT_PORT, DEMO_DB, LIVE_DB } from './config.js';

const demo = process.argv.includes('--demo');
const file = demo ? DEMO_DB : LIVE_DB;
const host = process.env.HOST || '127.0.0.1';
const port = Number(process.env.PORT) || DEFAULT_PORT;
const tls = process.env.TLS_CERT && process.env.TLS_KEY
  ? { cert: readFileSync(process.env.TLS_CERT), key: readFileSync(process.env.TLS_KEY) } : undefined;

if (!existsSync(file)) {
  console.error(demo ? 'No demo data yet. Run: npm run demo' : 'No database yet. Start the program once and finish the setup page.');
  process.exit(1);
}
const local = ['127.0.0.1', 'localhost', '::1'].includes(host);
if (!local && !tls && process.env.ALLOW_HTTP !== '1') {
  console.error('Refusing to serve other computers without HTTPS. Set TLS_CERT and TLS_KEY (see README).');
  process.exit(1);
}
const db = openDb(file);
createApp(db, { tls, mailer: createMailer(db, { secrets: secretStore }) }).listen(port, host, () =>
  console.log(`CAERPPRO${demo ? ' (DEMO data)' : ''}: ${tls ? 'https' : 'http'}://${local ? 'localhost' : host}:${port}`));
