// Every read and write of client or task data goes through these rules.
import { json } from './util.js';

export const ROLES = {
  owner: 'Firm Owner / Super Admin', partner: 'Partner', branch_manager: 'Branch Manager',
  manager: 'Manager / Reviewer', staff: 'Staff', auditor: 'Read-only / Auditor',
};
export const REVIEWER_ROLES = ['owner', 'partner', 'branch_manager', 'manager'];

export const can = {
  write: (u) => u.role !== 'auditor',
  assignWork: (u) => REVIEWER_ROLES.includes(u.role),
  editClients: (u) => ['owner', 'partner', 'branch_manager'].includes(u.role),
  bill: (u) => ['owner', 'partner'].includes(u.role),
  editCatalogue: (u) => ['owner', 'partner'].includes(u.role),
  administer: (u) => u.role === 'owner',
};

export const branchIds = (u) => [...new Set([u.branch_id, ...json(u.branch_access)])].map(Number);
const list = (ids) => ids.map(Number).join(',') || '0';

// Work is routed to whoever is in charge of the branch (Masters > Branches), head office included.
const inCharge = (column, me) => `${column} IN (SELECT id FROM branches WHERE manager_id=${me})`;
export const inchargeIds = (db, u) => db.all('SELECT id FROM branches WHERE manager_id=?', u.id).map((b) => b.id);

/** SQL condition limiting clients (alias c) to what the user may see. Ids are numbers, so inlining is safe. */
export function clientScope(u) {
  const me = Number(u.id), branches = list(branchIds(u));
  const mine = `(EXISTS(SELECT 1 FROM json_each(c.staff) j WHERE j.value=${me})
    OR EXISTS(SELECT 1 FROM tasks x WHERE x.client_id=c.id AND (x.responsible_id=${me} OR x.reviewer_id=${me})))`;
  switch (u.role) {
    case 'owner': return '1=1';
    case 'partner':
    case 'branch_manager': return `(${inCharge('c.branch_id', me)} OR ${mine})`;
    case 'auditor': return `c.branch_id IN (${branches})`;
    case 'manager': return `(c.manager_id=${me} OR ${mine})`;
    default: return mine;
  }
}

/** SQL condition limiting tasks (alias t, joined to clients c). */
export function taskScope(u) {
  const me = Number(u.id), branches = list(branchIds(u));
  const own = `t.responsible_id=${me} OR t.reviewer_id=${me}`;
  switch (u.role) {
    case 'owner': return '1=1';
    case 'partner':
    case 'branch_manager': return `(${inCharge('t.branch_id', me)} OR ${own})`;
    case 'auditor': return `(t.branch_id IN (${branches}) OR ${own})`;
    case 'manager': return `(${own} OR c.manager_id=${me} OR EXISTS(SELECT 1 FROM json_each(c.staff) j WHERE j.value=${me}))`;
    default: return `(${own})`;
  }
}

/** Leads (alias l): the branch in-charge, whoever follows it up and whoever entered it. */
export function leadScope(u) {
  const me = Number(u.id);
  const own = `l.assigned_id=${me} OR l.created_by=${me}`;
  if (u.role === 'owner') return '1=1';
  if (u.role === 'auditor') return `l.branch_id IN (${list(branchIds(u))})`;
  if (['partner', 'branch_manager'].includes(u.role)) return `(${inCharge('l.branch_id', me)} OR ${own})`;
  return `(${own})`;
}

/** Employees whose performance report the user may open. */
export function reportableUsers(db, u) {
  const all = db.all('SELECT id,name,role,branch_id,reviewer_id,active FROM users ORDER BY name');
  if (u.role === 'owner') return all;
  if (['partner', 'branch_manager', 'auditor'].includes(u.role)) {
    const mine = u.role === 'auditor' ? branchIds(u) : inchargeIds(db, u);
    return all.filter((e) => e.id === u.id || (mine.includes(e.branch_id) && e.role !== 'owner'));
  }
  if (u.role === 'manager') return all.filter((e) => e.id === u.id || e.reviewer_id === u.id);
  return all.filter((e) => e.id === u.id);
}
