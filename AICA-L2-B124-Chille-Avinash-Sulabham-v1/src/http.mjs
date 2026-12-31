import { createServer } from 'node:http';
import { readFileSync } from 'node:fs';
import { DAY, ensure, HttpError, LABELS, randomToken, same } from './common.mjs';
import { batchWorkbook, excel, pdf } from './reports.mjs';
import { currentBatch, publishReview, reviewExtract } from './verification-batch.mjs';
import { createIcaiAssistant } from './icai-assist.mjs';

const assets = new Map(Object.entries({
  '/': ['portal.html', 'text/html; charset=utf-8'],
  '/admin': ['admin.html', 'text/html; charset=utf-8'],
  '/style.css': ['style.css', 'text/css; charset=utf-8'],
  '/portal.js': ['portal.js', 'text/javascript; charset=utf-8'],
  '/admin.js': ['admin.js', 'text/javascript; charset=utf-8'],
  '/ui.js': ['ui.js', 'text/javascript; charset=utf-8'],
  '/member.js': ['member.js', 'text/javascript; charset=utf-8'],
  '/member': ['member.html', 'text/html; charset=utf-8'],
  '/admin-workflow.js': ['admin-workflow.js', 'text/javascript; charset=utf-8'],
  '/pdf-engine.mjs': ['vendor/pdf.mjs', 'text/javascript; charset=utf-8'],
  '/pdf-worker.mjs': ['vendor/pdf.worker.mjs', 'text/javascript; charset=utf-8'],
}).map(([route, [file, type]]) => [route, { type, file: new URL('../public/' + file, import.meta.url) }]));
const bodyLimit = 1_500_000;
const sessionLife = 8 * 60 * 60_000;
function responseHeaders(response, isSecure) {
  response.setHeader('Cache-Control', 'no-store, max-age=0');
  response.setHeader('X-Content-Type-Options', 'nosniff');
  response.setHeader('X-Frame-Options', 'DENY');
  response.setHeader('Referrer-Policy', 'no-referrer');
  response.setHeader('Cross-Origin-Resource-Policy', 'same-origin');
  response.setHeader('Permissions-Policy', 'camera=(), microphone=(), geolocation=()');
  response.setHeader('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'");
  if (isSecure) response.setHeader('Strict-Transport-Security', 'max-age=31536000');
}
export function send(response, body, type = 'application/json; charset=utf-8', status = 200) {
  const bytes = Buffer.isBuffer(body) ? body : Buffer.from(JSON.stringify(body));
  response.writeHead(status, { 'Content-Type': type, 'Content-Length': bytes.length });
  response.end(bytes);
}
export async function json(request, limit = 32_768) {
  ensure(request.headers['content-type']?.split(';')[0] === 'application/json', 415, 'Use a JSON request.');
  ensure(Number(request.headers['content-length'] ?? 0) <= limit, 413, 'The request is too large.');
  const chunks = [];
  let size = 0;
  for await (const chunk of request.iterator({ destroyOnReturn: false })) {
    size += chunk.length;
    ensure(size <= limit, 413, 'The request is too large.');
    chunks.push(chunk);
  }
  try {
    const value = JSON.parse(Buffer.concat(chunks).toString('utf8'));
    ensure(value && typeof value === 'object', 400, 'Check the information entered.');
    return value;
  } catch {
    throw new HttpError(400, 'Check the information entered.');
  }
}
export function makeServer(domain, secure, route) {
  return createServer({ requestTimeout: 20_000, headersTimeout: 10_000, maxHeaderSize: 10_240 }, async (request, response) => {
    responseHeaders(response, secure);
    try {
      ensure(request.headers.host === domain.host, 421, 'Use the configured portal address.');
      ensure(!request.headers.origin || request.headers.origin === domain.origin, 403, 'Open this page from the portal address.');
      ensure(request.headers['sec-fetch-site'] !== 'cross-site' || request.method === 'GET', 403, 'Open this page from the portal address.');
      const path = new URL(domain.origin + request.url);
      return await route(request, response, path);
    } catch (error) {
      if (response.headersSent || response.destroyed) return;
      if (!(error instanceof HttpError)) console.error('A portal operation failed.', error.code ?? error.name);
      return send(response, { error: error instanceof HttpError ? error.message : 'The service could not complete that action.' },
        undefined, error instanceof HttpError ? error.status : 500);
    }
  });
}
export function staticPage(request, response, route) {
  const asset = request.method === 'GET' && assets.get(route);
  ensure(asset, 404, 'This page does not exist.');
  try { return send(response, asset.bytes ??= readFileSync(asset.file), asset.type); }
  catch (error) {
    if (error.code === 'ENOENT') throw new HttpError(404, 'This file is unavailable.');
    throw error;
  }
}
export function report(response, kind, title, items, demo, privateEdition = false) {
  ensure(['xlsx', 'pdf'].includes(kind), 400, 'Choose Excel or PDF.');
  response.setHeader('Content-Disposition', `attachment; filename="udin-verification.${kind}"`);
  return kind === 'xlsx'
    ? send(response, excel(title, items, demo, privateEdition), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    : send(response, pdf(title, items, demo, privateEdition), 'application/pdf');
}
export function evidence(response, record, id, demo, privateEdition) {
  const header = demo ? 'DEMONSTRATION — SYNTHETIC RESULT' : privateEdition ? 'Sulabham' : 'AAI Centralized UDIN Verification Portal';
  const value = Buffer.from([
    header, `Request ${id}`, record.udin, LABELS[record.status], record.source,
    `Result basis: ${record.basis}`, `Original verification or attempt time: ${new Date(record.checked).toISOString()}`,
    '', 'Recorded verification evidence', record.evidence,
  ].join('\n'));
  response.setHeader('Content-Disposition', 'attachment; filename="udin-verification-evidence.txt"');
  return send(response, value, 'text/plain; charset=utf-8');
}
export class Workstation {
  constructor(engine, { localRelay }) {
    this.engine = engine;
    this.localRelay = localRelay;
    this.cursor = 0;
    this.currentOperation = null;
  }
  async exclusive(action, wait = false) {
    if (wait && this.currentOperation) await this.currentOperation.catch(() => {});
    ensure(!this.currentOperation, 409, 'Another operation is in progress. Try again in a moment.');
    const current = Promise.resolve().then(action);
    this.currentOperation = current;
    try { return await current; } finally { this.currentOperation = null; }
  }
  async background() {
    if (this.currentOperation) return;
    await this.exclusive(async () => {
      const items = this.localRelay.jobs(this.cursor);
      this.engine.ingest(items);
      this.cursor = items.length < 100 ? 0 : items.at(-1).seq;
      if (this.engine.configured()) {
        this.engine.tick(this.engine.demo);
        if (this.engine.demo) this.engine.demoBatch();
        await this.engine.dailyBackup();
        const last = this.engine.setting('lastMaintenance', 0);
        if (Date.now() - last >= DAY) {
          this.engine.maintenance();
          this.engine.set('lastMaintenance', Date.now());
        }
      }
      const updates = this.engine.outbox();
      this.localRelay.updates(updates);
      this.engine.delivered(updates);
      this.localRelay.maintenance(30);
      this.engine.relay = { online: true, lastContact: Date.now(), summary: this.localRelay.summary() };
    });
  }
}

export function adminServer(workstation, domain, publicAddress, accounts) {
  const { engine } = workstation;
  const assistant = createIcaiAssistant(engine);
  let session;
  let attempts = 0;
  let lastFailure = 0;
  const cookie = request => /(?:^|;\s*)aai_admin=([A-Za-z0-9_-]{43})(?:;|$)/.exec(request.headers.cookie ?? '')?.[1];
  function signIn(response) {
    session = { key: randomToken(), expires: Date.now() + sessionLife };
    response.setHeader('Set-Cookie', 'aai_admin=' + session.key + '; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800');
  }
  function signedIn(request) {
    return Boolean(session?.expires > Date.now() && same(cookie(request), session.key));
  }
  const server = makeServer(domain, false, async (request, response, url) => {
    const path = url.pathname;
    const method = request.method;
    if (path === '/health' && method === 'GET') return send(response, { ok: true });
    if (!path.startsWith('/api/admin/')) {
      ensure(['/', '/admin', '/style.css', '/ui.js', '/admin.js', '/admin-workflow.js', '/pdf-engine.mjs', '/pdf-worker.mjs'].includes(path),
        404, 'This page does not exist.');
      return staticPage(request, response, path === '/' ? '/admin' : path);
    }
    if (path === '/api/admin/session' && method === 'GET') {
      return send(response, {
        configured: engine.configured(), signedIn: signedIn(request), recoveryEnabled: engine.hasRecoveryPin(), demo: engine.demo, portal: publicAddress,
      });
    }
    if (method === 'POST') {
      ensure(request.headers.origin === domain.origin, 403, 'Open this page from the administrator console.');
      if (path === '/api/admin/setup') {
        engine.setup(await json(request));
        signIn(response);
        return send(response, { ok: true });
      }
      if (path === '/api/admin/login') {
        if (Date.now() - lastFailure > 60_000) attempts = 0;
        ensure(attempts < 5, 429, 'Wait one minute before trying again.');
        const data = await json(request);
        if (!engine.authenticate(data.password, data.username)) {
          attempts++;
          lastFailure = Date.now();
          throw new HttpError(401, 'The administrator username or password was not accepted.');
        }
        attempts = 0;
        signIn(response);
        engine.audit('Administrator signed in');
        return send(response, { ok: true });
      }
      if (path === '/api/admin/reset-password') {
        ensure(!workstation.restoring, 409, 'A backup is being restored. Try again in a moment.');
        engine.resetAdminPassword(await json(request));
        assistant.stopQueue();
        session = null;
        attempts = 0;
        response.setHeader('Set-Cookie', 'aai_admin=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0');
        return send(response, { ok: true });
      }
    }
    ensure(signedIn(request), 401, 'Sign in to the administrator console.');
    ensure(!workstation.restoring, 409, 'A backup is being restored. Try again in a moment.');
    if (method === 'GET') {
      if (path === '/api/admin/dashboard') return send(response, {
        ...engine.dashboard((url.searchParams.get('q') ?? '').slice(0, 120)),
        backups: await engine.backupList(),
        portal: publicAddress,
      });
      if (path === '/api/admin/report') {
        const days = Number(url.searchParams.get('days'));
        return report(response, url.searchParams.get('format'), `Verification activity for the past ${days} day(s)`,
          engine.report(days), engine.demo, Boolean(accounts));
      }
      if (path === '/api/admin/members') return send(response, accounts.list());
      if (path === '/api/admin/batch-current') return send(response, currentBatch(engine));
      if (path === '/api/admin/icai-assist') return send(response, assistant.status());
      if (path === '/api/admin/batch-workbook') {
        const batch = currentBatch(engine);
        ensure(batch.id === url.searchParams.get('id') && batch.udins.length >= 2 && batch.udins.length <= 10,
          409, 'Select the current bulk batch first.');
        response.setHeader('Content-Disposition', `attachment; filename="udin-batch-${batch.id}.xlsx"`);
        return send(response, batchWorkbook(batch.udins), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
      }
    }
    if (method === 'POST') {
      const data = await json(request, path.startsWith('/api/admin/batch-') ? 120_000 : 32_768);
      switch (path) {
        case '/api/admin/logout':
          assistant.stopQueue();
          session = null;
          response.setHeader('Set-Cookie', 'aai_admin=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0');
          break;
        case '/api/admin/settings': engine.configure(data); break;
        case '/api/admin/recovery-pin': engine.setRecoveryPin(data); break;
        case '/api/admin/member-approve':
          accounts.approve(data.id, data.pin);
          engine.audit('Member approved or request PIN replaced', data.id);
          break;
        case '/api/admin/member-disable':
          accounts.disable(data.id);
          engine.audit('Member disabled', data.id);
          break;
        case '/api/admin/batch-review': return send(response, reviewExtract(engine, data.batchId, data.text));
        case '/api/admin/batch-publish': publishReview(engine, data); break;
        case '/api/admin/icai-assist': return send(response, data.stop === true ? assistant.stopQueue() : assistant.start(data.continuous === true));
        case '/api/admin/batch':
          engine.tick(true);
          if (engine.demo) engine.demoBatch();
          return send(response, currentBatch(engine));
        case '/api/admin/finish':
          ensure(!engine.demo, 403, 'Demonstration outcomes are generated from sample data.');
          engine.finish(String(data.udin), data);
          break;
        case '/api/admin/retry': engine.retry(String(data.udin), data.force === true); break;
        case '/api/admin/maintenance': engine.maintenance(); break;
        case '/api/admin/backup': await workstation.exclusive(() => engine.makeBackup(), true); break;
        case '/api/admin/restore':
          assistant.stopQueue();
          await workstation.exclusive(async () => {
            workstation.restoring = true;
            try {
              await engine.makeBackup({ trim: false });
              await engine.restore(String(data.name));
              session = null;
            } finally {
              workstation.restoring = false;
            }
          }, true);
          break;
        default: throw new HttpError(404, 'This action does not exist.');
      }
      return send(response, { ok: true });
    }
    throw new HttpError(404, 'This action does not exist.');
  });
  server.once('close', assistant.stopQueue);
  return server;
}
