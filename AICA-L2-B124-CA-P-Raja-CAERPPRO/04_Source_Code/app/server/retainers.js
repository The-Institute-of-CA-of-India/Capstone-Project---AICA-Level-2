// Monthly retainers. Each month a draft invoice is prepared; a partner still checks and finalises it.
import { allow, branchFilter, draftInvoice, text } from './billing.js';
import { RATES, toPaise } from './gst.js';
import { fail, today } from './util.js';

const MONTH = /^20\d{2}-(0[1-9]|1[0-2])$/;
const after = (month) => { const [y, m] = month.split('-').map(Number); return m === 12 ? `${y + 1}-01` : `${y}-${String(m + 1).padStart(2, '0')}`; };
const label = (month) => new Date(month + '-01T00:00:00Z').toLocaleDateString('en-IN', { month: 'short', year: 'numeric', timeZone: 'UTC' });

export function listRetainers(db, u) {
  allow(u);
  return db.all(`SELECT r.*, COALESCE(NULLIF(c.trade_name,''),c.legal_name) AS client, g.name AS category, (SELECT MAX(month) FROM retainer_runs x WHERE x.retainer_id=r.id) AS last_month
    FROM retainers r JOIN clients c ON c.id=r.client_id JOIN service_groups g ON g.id=r.group_id WHERE ${branchFilter(db, u, 'r.branch_id')} ORDER BY r.active DESC, client`);
}

export function saveRetainer(db, u, id, body) {
  allow(u);
  const old = id ? db.get(`SELECT * FROM retainers WHERE id=? AND ${branchFilter(db, u, 'branch_id')}`, id) ?? fail(404, 'Retainer not found.') : null;
  const client = db.get(`SELECT * FROM clients WHERE id=? AND ${branchFilter(db, u, 'branch_id')}`, old?.client_id ?? Number(body.client_id)) ?? fail(422, 'Choose a client.', { client_id: 'Required' });
  const group = db.get('SELECT id FROM service_groups WHERE id=?', Number(body.group_id)) ?? fail(422, 'Choose a service category.', { group_id: 'Required' });
  const amount = toPaise(body.amount, 'Monthly fee', 'amount'), onDay = Number(body.day), rate = Number(body.rate), description = text(body.description, 300), start = String(body.start_month ?? ''), end = String(body.end_month ?? '') || null;
  if (!amount) fail(422, 'Enter the monthly fee.', { amount: 'Required' });
  if (!description) fail(422, 'Enter a description.', { description: 'Required' });
  if (!Number.isInteger(onDay) || onDay < 1 || onDay > 28) fail(422, 'Choose a day from 1 to 28.', { day: 'Not valid' });
  if (!RATES.includes(rate)) fail(422, 'Choose a GST rate.', { rate: 'Not valid' });
  if (!MONTH.test(start)) fail(422, 'Choose the first month.', { start_month: 'Required' });
  if (start !== old?.start_month && start < today().slice(0, 7)) fail(422, 'The first month cannot be in the past.', { start_month: 'In the past' });
  if (end && (!MONTH.test(end) || end < start)) fail(422, 'The last month is before the first.', { end_month: 'Not valid' });
  const row = { group_id: group.id, description, amount, day: onDay, rate, start_month: start, end_month: end, active: body.active === false ? 0 : 1 };
  return db.tx(() => {
    // Months that passed while a retainer was switched off are not billed when it is switched on again.
    if (old && !old.active && row.active) for (let m = old.start_month; m < today().slice(0, 7); m = after(m)) db.run('INSERT OR IGNORE INTO retainer_runs(retainer_id,month) VALUES(?,?)', id, m);
    if (old) db.update('retainers', id, row); else id = db.insert('retainers', { ...row, client_id: client.id, branch_id: client.branch_id, created_by: u.id });
    db.audit(u.id, 'retainers', id, old ? 'updated' : 'created');
    return { id, made: runRetainers(db, today(), id) };
  });
}

/** Prepares any draft that has fallen due, once per retainer and month. Runs inside the caller's transaction. */
export function runRetainers(db, date, only = null) {
  let made = 0;
  for (const r of db.all("SELECT r.* FROM retainers r JOIN clients c ON c.id=r.client_id WHERE r.active=1 AND c.active=1 AND c.status='Active'")) {
    if (only && r.id !== only) continue;
    for (let m = r.start_month; m <= date.slice(0, 7) && (!r.end_month || m <= r.end_month); m = after(m)) {
      if (`${m}-${String(r.day).padStart(2, '0')}` > date || !db.run('INSERT OR IGNORE INTO retainer_runs(retainer_id,month) VALUES(?,?)', r.id, m).changes) continue;
      const sac = db.get('SELECT sac FROM service_groups WHERE id=?', r.group_id).sac || '9982';
      const invoice = draftInvoice(db, r.client_id, r.branch_id, [{ kind: 'fee', task_id: null, service_id: null, group_id: r.group_id, sac, rate: r.rate, amount: r.amount, description: `${r.description} – ${label(m)}` }], r.created_by, date);
      db.run('UPDATE retainer_runs SET invoice_id=? WHERE retainer_id=? AND month=?', invoice, r.id, m);
      made += 1;
    }
  }
  return made;
}
