import { ensure, hash } from './common.mjs';
import { evidence, json, makeServer, report, send, staticPage } from './http.mjs';
import { tenderFinancials } from './tender-financials.mjs';

const guestAssets = new Set(['/style.css', '/ui.js', '/member.js', '/portal.js']);
const guestPages = new Set(['/', '/track', '/account', '/requests']);
const cookiePattern = /(?:^|;\s*)udin_member=([A-Za-z0-9_-]{43})(?:;|$)/;

function visible(record, engine) {
  if (record?.status === 'verified' && !tenderFinancials(record.financial)) {
    const recovered = tenderFinancials(engine.verifiedFinancialsAt(record.udin, record.checked));
    if (recovered) return { ...record, financial: recovered };
  }
  if (record?.basis !== 'historical') return record;
  const financial = record.status === 'cached'
    ? tenderFinancials(record.financial) || tenderFinancials(engine.verifiedFinancialsAt(record.udin, record.checked))
    : '';
  return { udin: record.udin, status: record.status, basis: 'historical', checked: record.checked,
    ...(financial ? { financial } : {}) };
}

export function memberServer(relay, engine, accounts, origin) {
  const secure = origin.protocol === 'https:';
  function cookie(response, token, age) {
    response.setHeader('Set-Cookie', `udin_member=${token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${age}${secure ? '; Secure' : ''}`);
  }
  return makeServer(origin, secure, async (request, response, url) => {
    const { pathname: path } = url;
    const session = cookiePattern.exec(request.headers.cookie ?? '')?.[1];
    const member = session ? accounts.member(session) : null;
    if (guestAssets.has(path)) return staticPage(request, response, path);
    if (guestPages.has(path)) return staticPage(request, response, member ? '/' : '/member');
    ensure(path.startsWith('/api/') && !path.startsWith('/api/admin/'), 404, 'This page does not exist.');
    if (request.method === 'POST') ensure(request.headers.origin === origin.origin, 403, 'Open the portal to complete this action.');
    if (path === '/api/register' && request.method === 'POST') {
      accounts.limit('register:' + hash(request.socket.remoteAddress ?? ''), 12);
      accounts.register(await json(request, 4096));
      return send(response, { pending: true }, undefined, 201);
    }
    if (path === '/api/sign-in' && request.method === 'POST') {
      cookie(response, accounts.login(await json(request, 4096)), 28800);
      return send(response, { ok: true });
    }
    ensure(member, 401, 'Sign in again to continue.');
    if (path === '/api/sign-out' && request.method === 'POST') {
      accounts.end(session);
      cookie(response, '', 0);
      return send(response, { ok: true });
    }
    if (path === '/api/account' && request.method === 'POST') {
      accounts.changeCredentials(member.id, await json(request, 4096));
      cookie(response, '', 0);
      return send(response, { ok: true });
    }
    if (path === '/api/submit' && request.method === 'POST') {
      relay.quota('submit:' + member.id, 20);
      const body = await json(request, 16_000);
      accounts.checkRequestPin(member.id, body.requestPin);
      const { id, duplicates } = relay.submit(body.udins, member.id);
      engine.ingest(relay.jobsForRequest(id));
      const updates = engine.outbox(id);
      relay.updates(updates);
      engine.delivered(updates);
      const saved = relay.readOwned(member.id, id);
      const reused = saved.items.filter(item => item.result?.basis === 'historical').length;
      return send(response, { id, duplicates, reused }, undefined, 201);
    }
    if (request.method === 'GET') {
      if (path === '/api/service') return send(response, { demo: relay.demo, online: relay.online() });
      if (path === '/api/account') return send(response, member);
      if (path === '/api/requests') {
        const before = Number(url.searchParams.get('before') ?? 0);
        ensure(Number.isSafeInteger(before) && before >= 0, 400, 'Invalid request page.');
        return send(response, relay.listOwned(member.id, before));
      }
      if (['/api/status','/api/report','/api/evidence'].includes(path)) {
        const saved = relay.readOwned(member.id, url.searchParams.get('id'));
        const items = saved.items.map(item => ({ ...item, result: visible(item.result, engine) }));
        if (path === '/api/status') return send(response, { ...saved, items });
        if (path === '/api/report') {
          ensure(saved.complete, 409, 'Reports are available after verification finishes.');
          return report(response, url.searchParams.get('format'), 'Request ' + saved.id, items.map(item => item.result), relay.demo, true);
        }
        const record = items.find(item => item.udin === url.searchParams.get('udin'))?.result;
        ensure(record?.evidence, 404, 'No shareable evidence was recorded for this result.');
        return evidence(response, record, saved.id, relay.demo, true);
      }
    }
    ensure(false, 404, 'This page does not exist.');
  });
}
