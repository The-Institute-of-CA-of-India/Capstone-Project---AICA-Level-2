// Editable starting catalogue. No statutory due dates are built in: the firm maintains its own.
import { today } from './util.js';
import { seedCompliance } from './compliance.js';

const SERVICES = {
  GST: ['GSTR-1 preparation', 'GSTR-3B preparation', 'GSTR-9 / 9C', 'GST registration and amendment', 'ITC reconciliation'],
  'Income Tax': ['Income tax return', 'Tax audit', 'Advance tax computation'],
  'TDS / TCS': ['TDS quarterly statement', 'TCS quarterly statement', 'Form 16 / 16A'],
  'Audit & Assurance': ['Statutory audit', 'Internal audit', 'Stock audit'],
  'ROC / MCA / Company Law': ['Annual filing', 'Director KYC', 'Incorporation'],
  'Accounting & Bookkeeping': ['Monthly bookkeeping', 'Bank reconciliation'],
  'Payroll & Labour Compliance': ['Payroll processing', 'PF / ESI returns'],
  'Financial Statements': ['Financial statement preparation', 'MIS reporting'],
  Advisory: ['Business advisory', 'Tax advisory'],
  'Systems & Process': ['ERP implementation', 'Data migration', 'Process setup', 'Internal controls', 'SOP creation', 'Process documentation', 'Office automation'],
  'Notices & Litigation': ['Notice response', 'Assessment proceedings', 'Appeals', 'Litigation support'],
};

export function seedCatalogue(db) {
  seedCompliance(db);
  for (const [group, names] of Object.entries(SERVICES)) {
    const groupId = db.insert('service_groups', { name: group });
    for (const name of names) db.insert('services', { group_id: groupId, name });
  }
  const start = Number(today().slice(0, 4)) - (today().slice(5) < '04-01' ? 1 : 0);
  const months = ['Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec', 'Jan', 'Feb', 'Mar'];
  for (const y of [start - 1, start]) {
    const fy = db.insert('financial_years', { name: `FY ${y}-${String(y + 1).slice(2)}`, start_date: `${y}-04-01`, end_date: `${y + 1}-03-31` });
    const add = (name, a, b) => db.insert('periods', { fy_id: fy, name, start_date: a, end_date: b });
    const day = (month, last) => {
      const year = month >= 9 ? y + 1 : y, m = ((month + 3) % 12) + 1;
      return `${year}-${String(m).padStart(2, '0')}-${String(last ? new Date(Date.UTC(year, m, 0)).getUTCDate() : 1).padStart(2, '0')}`;
    };
    months.forEach((m, i) => add(`${m} ${i >= 9 ? y + 1 : y}`, day(i), day(i, true)));
    for (let q = 0; q < 4; q++) add(`Q${q + 1}`, day(q * 3), day(q * 3 + 2, true));
    add('Full year', `${y}-04-01`, `${y + 1}-03-31`);
  }
  for (const name of ['Engagement letter', 'KYC', 'Working paper', 'Acknowledgement', 'Financial statement', 'Notice / Order']) db.insert('document_types', { name, category: 'General' });
  for (const name of ['Client request', 'Recurring compliance', 'Department notice', 'Internal']) db.insert('work_sources', { name });
  for (const name of ['Priority client', 'Year end', 'Notice']) db.insert('tags', { name });
  for (const name of ['GST', 'Direct tax', 'Audit', 'Company law', 'Accounting', 'ERP']) db.insert('skills', { name });
  const service = (n) => db.get('SELECT id FROM services WHERE name=?', n).id;
  const template = (name, s, recurrence, est, items) =>
    db.insert('templates', { name, service_id: service(s), recurrence, priority: 'Normal', est_hours: est, checklist: JSON.stringify(items) });
  template('GSTR-3B monthly', 'GSTR-3B preparation', 'Monthly', 4, ['Obtain sales and purchase data', 'Reconcile input tax credit', 'Prepare computation', 'Share summary with client']);
  template('TDS quarterly statement', 'TDS quarterly statement', 'Quarterly', 6, ['Collect deduction details', 'Verify challans', 'Validate statement file']);
  template('Income tax return', 'Income tax return', 'Annual', 8, ['Collect documents', 'Reconcile tax credit statements', 'Prepare computation', 'Obtain client confirmation']);
}
