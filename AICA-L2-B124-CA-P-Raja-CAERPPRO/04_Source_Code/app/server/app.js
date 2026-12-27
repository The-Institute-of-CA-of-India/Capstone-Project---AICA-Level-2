import { createServer } from 'node:http';
import { createServer as createSecureServer } from 'node:https';
import { createServer as createPort } from 'node:net';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import * as auth from './auth.js';
import { ROLES, can } from './access.js';
import { lookups, visibleDefinitions, listRecords, saveRecord, PRIORITIES } from './masters.js';
import * as tasks from './tasks.js';
import { dashboard, employeeReport, leadReport, calendar, tasksCsv, leadsCsv } from './reports.js';
import { listRegister, exportRegister, importTemplate, importRegister } from './register.js';
import * as billing from './billing.js';
import * as credits from './credits.js';
import * as retainers from './retainers.js';
import * as expenses from './expenses.js';
import * as updates from './updates.js';
import * as attendance from './attendance.js';
import { makePdf, printable } from './pdf.js';
import { HttpError, fail } from './util.js';
import { APP_ID, VERSION } from './config.js';

const PUBLIC = fileURLToPath(new URL('../public/', import.meta.url));
const TYPES = { html: 'text/html', css: 'text/css', js: 'text/javascript', svg: 'image/svg+xml', png: 'image/png' };
const HEADERS = {
  'content-security-policy': "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
  'x-content-type-options': 'nosniff', 'referrer-policy': 'no-referrer',
};
// Browsers share cookies between ports, so this name must differ from the first release or each would sign the other out.
const COOKIE = 'caerppro_v1_session';
const XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

const me = (db, u) => ({
  id: u.id, name: u.name, email: u.email, role: u.role, roleLabel: ROLES[u.role], mustChange: !!u.must_change,
  can: Object.fromEntries(Object.entries(can).map(([k, f]) => [k, f(u)])),
});

// [method, path pattern, handler]
const owner = (u) => { if (!can.administer(u)) fail(403, 'Only the Firm Owner can do this.'); };
const ROUTES = [
  ['GET', 'lookups', ({ db, u }) => ({ ...lookups(db, u), statuses: tasks.STATUSES, priorities: PRIORITIES, roles: ROLES })],
  ['GET', 'masters', ({ db, u }) => visibleDefinitions(db, u)],
  ['GET', 'm/:key', ({ db, u, p }) => listRecords(db, u, p.key)],
  ['POST', 'm/:key', ({ db, u, p, body }) => saveRecord(db, u, p.key, null, body)],
  ['PUT', 'm/:key/:id', ({ db, u, p, body }) => saveRecord(db, u, p.key, Number(p.id), body)],
  ['GET', 'register', ({ db, u, q }) => listRegister(db, u, q)],
  ['GET', 'export/register', ({ db, u, q }) => exportRegister(db, u, q)],
  ['GET', 'export/register-template', ({ db }) => importTemplate(db)],
  ['POST', 'import/register', ({ db, u, q, body }) => importRegister(db, u, body, q.save === '1')],
  ['GET', 'billing', ({ db, u }) => billing.summary(db, u)],
  ['GET', 'billing/work', ({ db, u }) => billing.billableWork(db, u)],
  ['PUT', 'billing/work/:id', ({ db, u, p, body }) => billing.setBillable(db, u, Number(p.id), body)],
  ['GET', 'billing/quotes', ({ db, u }) => billing.listQuotes(db, u)],
  ['PUT', 'billing/quotes/:id', ({ db, u, p, body }) => billing.updateQuote(db, u, Number(p.id), body)],
  ['POST', 'billing/quotes/:id/approve', ({ db, u, p }) => billing.approveQuote(db, u, Number(p.id))],
  ['POST', 'billing/quotes/:id/decide', ({ db, u, p, body }) => billing.decideQuote(db, u, Number(p.id), body)],
  ['POST', 'billing/quotes/:id/revise', ({ db, u, p }) => billing.reviseQuote(db, u, Number(p.id))],
  ['GET', 'billing/invoices', ({ db, u, q }) => billing.listInvoices(db, u, q)],
  ['POST', 'billing/invoices', ({ db, u, body }) => billing.createInvoice(db, u, body)],
  ['PUT', 'billing/invoices/:id', ({ db, u, p, body }) => billing.updateInvoice(db, u, Number(p.id), body)],
  ['POST', 'billing/invoices/:id/finalise', ({ db, u, p }) => billing.finaliseInvoice(db, u, Number(p.id))],
  ['POST', 'billing/invoices/:id/delete', ({ db, u, p }) => billing.deleteDraft(db, u, Number(p.id))],
  ['POST', 'billing/invoices/:id/cancel', ({ db, u, p, body }) => billing.cancelInvoice(db, u, Number(p.id), body)],
  ['PUT', 'billing/invoices/:id/reminders', ({ db, u, p, body }) => billing.setReminders(db, u, Number(p.id), body)],
  ['GET', 'billing/receipts', ({ db, u, q }) => billing.listReceipts(db, u, q)],
  ['POST', 'billing/receipts', ({ db, u, body }) => billing.createReceipt(db, u, body)],
  ['POST', 'billing/receipts/:id/cancel', ({ db, u, p, body }) => billing.cancelReceipt(db, u, Number(p.id), body)],
  ['GET', 'billing/creditable/:id', ({ db, u, p }) => credits.creditable(db, u, Number(p.id))],
  ['GET', 'billing/credits', ({ db, u, q }) => credits.listCredits(db, u, q)],
  ['POST', 'billing/invoices/:id/credit', ({ db, u, p, body }) => credits.createCredit(db, u, Number(p.id), body)],
  ['POST', 'billing/credits/:id/cancel', ({ db, u, p, body }) => credits.cancelCredit(db, u, Number(p.id), body)],
  ['POST', 'billing/advances', ({ db, u, body }) => credits.createAdvance(db, u, body)],
  ['POST', 'billing/invoices/:id/advance', ({ db, u, p }) => credits.useAdvance(db, u, Number(p.id))],
  ['GET', 'billing/retainers', ({ db, u }) => retainers.listRetainers(db, u)],
  ['POST', 'billing/retainers', ({ db, u, body }) => retainers.saveRetainer(db, u, null, body)],
  ['PUT', 'billing/retainers/:id', ({ db, u, p, body }) => retainers.saveRetainer(db, u, Number(p.id), body)],
  ['GET', 'billing/expenses', ({ db, u, q }) => expenses.listExpenses(db, u, q)],
  ['POST', 'billing/expenses', ({ db, u, body }) => expenses.createExpense(db, u, body)],
  ['POST', 'billing/expenses/:id/cancel', ({ db, u, p, body }) => expenses.cancelExpense(db, u, Number(p.id), body)],
  ['GET', 'billing/salaries', ({ db, u, q }) => expenses.salarySheet(db, u, q.month)],
  ['PUT', 'billing/salaries', ({ db, u, body }) => expenses.saveSalaries(db, u, body)],
  ['PUT', 'billing/payroll', ({ db, u, body }) => expenses.savePayroll(db, u, body)],
  ['POST', 'billing/salaries/work-out', ({ db, u, body }) => expenses.workOut(db, u, body)],
  ['POST', 'billing/salaries/pay', ({ db, u, body }) => expenses.paySalaries(db, u, body)],
  ['POST', 'billing/salaries/:id/reopen', ({ db, u, p }) => expenses.reopenSalary(db, u, Number(p.id))],
  ['POST', 'billing/whatsapp/:kind/:id', ({ db, u, p }) => billing.whatsapp(db, u, p.kind, Number(p.id))],
  ['PUT', 'billing/series/:kind', ({ db, u, p, body }) => billing.saveSeries(db, u, p.kind, body)],
  ['GET', 'billing/tally', ({ db, u }) => billing.tallyWaiting(db, u)],
  ['GET', 'billing/pdf/:kind/:id', async ({ db, u, p }) => { const d = p.kind === 'payslip' ? expenses.payslip(db, u, Number(p.id)) : billing.documentFor(db, u, p.kind, Number(p.id)); const pdf = await makePdf(d.html).catch(() => null); return pdf ? { pdf, name: d.name } : { html: printable(d.html) }; }],
  ['POST', 'billing/send/:kind/:id', ({ db, u, p }) => billing.resend(db, u, p.kind, Number(p.id))],
  ['POST', 'billing/tally', ({ db, u, body }) => billing.exportTally(db, u, body)],
  ['PUT', 'billing/tally', ({ db, u, body }) => billing.saveTallySettings(db, u, body)],
  ['PUT', 'billing/logo', ({ db, u, body }) => billing.saveLogo(db, u, body)],
  ['GET', 'export/billing', ({ db, u, q }) => billing.exportBills(db, u, q)],
  ['GET', 'attendance', ({ db, u, q }) => attendance.attendance(db, u, q)],
  ['GET', 'attendance/me', ({ db, u }) => attendance.myStatus(db, u)],
  ['POST', 'attendance/check-in', ({ db, u, body }) => attendance.checkIn(db, u, body)],
  ['POST', 'attendance/check-out', ({ db, u, body }) => attendance.checkOut(db, u, body)],
  ['POST', 'attendance/:id/fix', ({ db, u, p, body }) => attendance.fixCheckOut(db, u, Number(p.id), body)],
  ['PUT', 'attendance/office/:id', ({ db, u, p, body }) => attendance.saveOffice(db, u, Number(p.id), body)],
  ['GET', 'export/attendance', ({ db, u, q }) => attendance.exportAttendance(db, u, q)],
  ['GET', 'updates', ({ db, u, q }) => updates.listUpdates(db, u, q)],
  ['GET', 'updates/latest', ({ db, u }) => updates.latest(db, u)],
  ['POST', 'updates/check', ({ db, u }) => updates.checkNow(db, u)],
  ['POST', 'updates/seen', ({ db, u }) => updates.markSeen(db, u)],
  ['GET', 'system', ({ u, control, here }) => { owner(u); return { ...control.info(), here }; }],
  ['POST', 'system/network', ({ db, u, control, body }) => { owner(u); return control.setNetwork(body.network, () => db.audit(u.id, 'session', u.id, 'network choice changed', { network: body.network })); }],
  ['POST', 'system/finish-testing', ({ u, control }) => { owner(u); return control.finishTesting(); }],
  ['POST', 'system/stop', ({ db, u, control, here }) => {
    owner(u);
    if (!here) fail(403, 'CAERPPRO can only be closed on the computer it runs on.');
    db.audit(u.id, 'session', u.id, 'application closed');
    return control.stop();
  }],
  ['GET', 'emails', ({ u, mailer }) => mailer.overview(u)],
  ['PUT', 'emails', ({ u, mailer, body }) => mailer.save(u, body)],
  ['POST', 'emails/test', ({ u, mailer }) => mailer.test(u)],
  ['POST', 'emails/:id/retry', ({ u, mailer, p }) => mailer.retry(u, Number(p.id))],
  ['GET', 'emails/preview/:kind', ({ u, mailer, p }) => ({ html: mailer.preview(u, p.kind) })],
  ['GET', 'dashboard', ({ db, u, q }) => dashboard(db, u, q)],
  ['GET', 'tasks', ({ db, u, q }) => tasks.listTasks(db, u, q)],
  ['POST', 'tasks', ({ db, u, body }) => tasks.createTasks(db, u, body)],
  ['POST', 'tasks/reassign', ({ db, u, body }) => tasks.reassignTasks(db, u, body)],
  ['GET', 'tasks/:id', ({ db, u, p }) => tasks.getTask(db, u, Number(p.id))],
  ['PUT', 'tasks/:id', ({ db, u, p, body }) => tasks.updateTask(db, u, Number(p.id), body)],
  ['POST', 'tasks/:id/status', ({ db, u, p, body }) => tasks.changeStatus(db, u, Number(p.id), body)],
  ['POST', 'tasks/:id/review', ({ db, u, p, body }) => tasks.reviewTask(db, u, Number(p.id), body)],
  ['POST', 'tasks/:id/time', ({ db, u, p, body }) => tasks.addTime(db, u, Number(p.id), body)],
  ['POST', 'tasks/:id/checklist', ({ db, u, p, body }) => tasks.addChecklist(db, u, Number(p.id), body)],
  ['PUT', 'checklist/:id', ({ db, u, p, body }) => tasks.toggleChecklist(db, u, Number(p.id), body)],
  ['PUT', 'reviews/own', ({ db, u, body }) => tasks.setOwnReview(db, u, body)],
  ['GET', 'reviews', ({ db, u }) => tasks.reviewCentre(db, u)],
  ['GET', 'reports/employee', ({ db, u, q }) => employeeReport(db, u, q)],
  ['GET', 'reports/leads', ({ db, u, q }) => leadReport(db, u, q)],
  ['GET', 'calendar', ({ db, u, q }) => calendar(db, u, q)],
  ['GET', 'export/leads', ({ db, u, q }) => ({ csv: leadsCsv(leadReport(db, u, q).leads), name: 'leads' })],
  ['GET', 'export/tasks', ({ db, u, q }) => ({ csv: tasksCsv(tasks.listTasks(db, u, q)), name: 'assignments' })],
  ['GET', 'export/employee', ({ db, u, q }) => ({ csv: tasksCsv(employeeReport(db, u, q).tasks), name: 'employee-report' })],
].map(([method, path, handler]) => ({ method, handler, re: new RegExp('^' + path.replace(/:(\w+)/g, '(?<$1>[\\w-]+)') + '$') }));


async function readBody(req, file) {
  const chunks = []; let size = 0;
  for await (const chunk of req) {
    if ((size += chunk.length) > (file ? 5 * 1024 * 1024 : 256 * 1024)) fail(413, file ? 'The file is larger than 5 MB.' : 'Request is too large.');
    chunks.push(chunk);
  }
  if (file) return size ? Buffer.concat(chunks) : fail(422, 'The file is empty.');
  if (!size) return {};
  try {
    const body = JSON.parse(Buffer.concat(chunks));
    return body && typeof body === 'object' && !Array.isArray(body) ? body : fail(400, 'Invalid request.');
  } catch { return fail(400, 'Invalid request.'); }
}

/** One port for both: https is served, and an address typed as http is sent on to https instead of failing. */
function httpsWithRedirect(tls, handle) { // X-App lets a second start of the program recognise a running one.
  const secure = createSecureServer(tls, handle);
  const plain = createServer((req, res) => {
    const host = /^[\w.-]+(:\d+)?$/.test(req.headers.host ?? '') && req.headers.host;
    res.writeHead(host && ['GET', 'HEAD'].includes(req.method) ? 307 : 400, { ...HEADERS, 'x-app': APP_ID, 'cache-control': 'no-store', connection: 'close', ...(host && { location: `https://${host}/` }) }).end();
  });
  return createPort((socket) => {
    socket.on('error', () => socket.destroy());
    socket.setTimeout(15000, () => socket.destroy());
    socket.once('data', (first) => {
      socket.pause(); socket.setTimeout(0); socket.removeAllListeners('timeout'); socket.unshift(first);
      (first[0] === 22 ? secure : plain).emit('connection', socket); // 22 opens every TLS conversation
      if (first[0] !== 22) socket.resume();
    });
  });
}

const isHere = (req) => /^(::1$|127\.|::ffff:127\.)/.test(req.socket.remoteAddress ?? '');
const NO_CONTROL = { info: () => ({ network: 'local' }), setNetwork: () => fail(409, 'Not available here.'), stop: () => fail(409, 'Not available here.'), finishTesting: () => fail(409, 'Not available here.') };

/** `setup` replaces the whole application until the first account exists. */
export function createApp(db, { tls, mailer, setup, control = NO_CONTROL } = {}) {
  const demo = db?.meta('demo') === '1';
  const handle = async (req, res) => {
    const url = new URL(req.url, 'http://local');
    const send = (status, data, type = 'application/json', extra = {}) => {
      res.writeHead(status, { ...HEADERS, 'content-type': ['image/png', 'application/pdf', XLSX].includes(type) ? type : `${type}; charset=utf-8`, ...extra });
      res.end(type === 'application/json' ? JSON.stringify(data) : data);
    };
    try {
      if (!url.pathname.startsWith('/api/')) {
        const file = url.pathname === '/' ? 'index.html' : url.pathname.slice(1);
        const ext = file.split('.').pop();
        if (req.method !== 'GET' || !/^(js\/)?(views\/)?[\w-]+\.\w+$/.test(file) || !TYPES[ext]) return send(404, 'Not found', 'text/plain');
        const data = await readFile(PUBLIC + file).catch(() => null);
        return data ? send(200, data, TYPES[ext], { 'cache-control': 'no-cache' }) : send(404, 'Not found', 'text/plain');
      }
      res.setHeader('cache-control', 'no-store');
      const route = url.pathname.slice(5);
      if (req.method !== 'GET') {
        // Cross-site request protection: a custom header cannot be sent by a foreign form.
        const origin = req.headers.origin;
        if (req.headers['x-requested-with'] !== 'ca-office' || (origin && new URL(origin).host !== req.headers.host))
          fail(403, 'Request blocked.');
      }
      const token = req.headers.cookie?.split(/;\s*/).find((c) => c.startsWith(COOKIE + '='))?.slice(COOKIE.length + 1);
      const cookie = (value, age) => `${COOKIE}=${value}; HttpOnly; SameSite=Strict; Path=/; Max-Age=${age}${tls ? '; Secure' : ''}`;

      // During setup only this computer, under its own name, may ask anything.
      if (setup && !(isHere(req) && /^(localhost|127\.0\.0\.1)(:\d+)?$/i.test(req.headers.host ?? ''))) fail(403, 'Finish the setup on the computer where CAERPPRO runs.');
      if (route === 'config') return send(200, { demo, version: VERSION, setup: setup?.state() }, 'application/json', { 'x-app': APP_ID });
      if (setup) {
        const work = req.method === 'POST' && { setup: setup.create, 'setup/check': setup.check, 'setup/bring': setup.bring }[route];
        if (!work) fail(404, 'Finish the setup first.');
        const result = work(await readBody(req));
        send(200, result);
        return result.network && setup.finish(result);
      }
      if (route === 'login' && req.method === 'POST') {
        const body = await readBody(req);
        const session = auth.login(db, body.email, body.password);
        return send(200, { ok: true }, 'application/json', { 'set-cookie': cookie(session.token, session.maxAge) });
      }
      const u = auth.userFromToken(db, token) ?? fail(401, 'Please sign in.');
      if (route === 'me') return send(200, me(db, u));
      if (route === 'logout' && req.method === 'POST') {
        auth.logout(db, token);
        return send(200, { ok: true }, 'application/json', { 'set-cookie': cookie('', 0) });
      }
      if (route === 'password' && req.method === 'POST') {
        const body = await readBody(req);
        if (!auth.verifyPassword(String(body.current ?? ''), u.password_hash)) fail(422, 'Current password is incorrect.', { current: 'Incorrect' });
        auth.checkStrength(body.next);
        if (body.next === body.current) fail(422, 'Choose a different password.', { next: 'Same as current' });
        db.update('users', u.id, { password_hash: auth.hashPassword(body.next), must_change: 0 });
        auth.endSessions(db, u.id, token);
        db.audit(u.id, 'session', u.id, 'password changed');
        return send(200, { ok: true });
      }
      if (u.must_change) fail(403, 'Change your temporary password first.');

      for (const r of ROUTES) {
        const match = r.method === req.method && route.match(r.re);
        if (!match) continue;
        const body = req.method === 'GET' ? {} : await readBody(req, route.startsWith('import/'));
        const out = await r.handler({ db, u, mailer, control, here: isHere(req), p: { ...match.groups }, q: Object.fromEntries(url.searchParams), body });
        if (out?.csv !== undefined) {
          db.audit(u.id, 'export', null, `exported ${out.name}`, Object.fromEntries(url.searchParams));
          return send(200, out.csv, 'text/csv', { 'content-disposition': `attachment; filename="${out.name}.csv"` });
        }
        if (out?.xlsx) {
          db.audit(u.id, 'export', null, `exported ${out.name}`, Object.fromEntries(url.searchParams));
          return send(200, out.xlsx, XLSX, { 'content-disposition': `attachment; filename="${out.name}.xlsx"` });
        }
        if (out?.pdf) return send(200, out.pdf, 'application/pdf', { 'content-disposition': `inline; filename="${out.name}.pdf"` });
        // Previews carry inline styling, so they get their own policy: no scripts, shown only inside this app.
        if (out?.html) return send(200, out.html, 'text/html', { 'content-security-policy': "default-src 'none'; img-src data:; style-src 'unsafe-inline'; frame-ancestors 'self'; sandbox" });
        return send(200, out);
      }
      fail(404, 'Not found.');
    } catch (e) {
      if (e instanceof HttpError) return send(e.status, { error: e.message, fields: e.fields });
      console.error(e);
      return send(500, { error: 'Something went wrong on the server.' });
    }
  };
  return tls ? httpsWithRedirect(tls, handle) : createServer(handle);
}
