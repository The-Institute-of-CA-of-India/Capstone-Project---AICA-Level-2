// Fictional demonstration data. No real person, firm, client or identifier.
import { existsSync, rmSync, writeFileSync } from 'node:fs';
import { randomBytes } from 'node:crypto';
import { pathToFileURL } from 'node:url';
import { openDb } from './db.js';
import { hashPassword } from './auth.js';
import { seedCatalogue } from './catalogue.js';
import { gstinCheckDigit } from './validate.js';
import { addDays, today } from './util.js';
import { DEMO_DB, root } from './config.js';

export function seedDemo(db, password) {
  let seed = 7;
  const rand = (n) => (seed = (seed * 48271) % 2147483647) % n;
  const pick = (a) => a[rand(a.length)];
  const hash = hashPassword(password);
  const stamp = (date, hour = 10) => `${date}T${String(hour - 5).padStart(2, '0')}:30:00.000Z`;

  db.tx(() => {
    db.setMeta('demo', '1');
    seedCatalogue(db);
    db.insert('firm', { name: 'Demo & Associates (fictional)', registration_no: '000000D', address: 'Demo Street, Chennai', email: 'office@demo.example', phone: '00000 00000', state: 'Tamil Nadu',
      gstin: '33AAAFD0000D1Z' + gstinCheckDigit('33AAAFD0000D1Z'), bank_account_name: 'Demo & Associates (fictional)', bank_name: 'Demo Bank (fictional)', bank_branch: 'Chennai', bank_account_no: '000000000000', bank_ifsc: 'DEMO0000000', signatory: 'Demo Owner', signatory_title: 'Partner' });
    const branches = [['CHN', 'Chennai', 'Tamil Nadu', '33'], ['CBE', 'Coimbatore', 'Tamil Nadu', '33'], ['BLR', 'Bengaluru', 'Karnataka', '29']]
      .map(([code, name, state, gst]) => ({ id: db.insert('branches', { code, name, state, address: `Demo Road, ${name}`, email: `${code.toLowerCase()}@demo.example` }), name, state, gst }));
    const [chn, cbe, blr] = branches.map((b) => b.id);

    const person = (code, name, login, branch, role, designation, reviewer, extra = {}) => db.insert('users', {
      code, name, email: `${login}@demo.example`, branch_id: branch, role, designation, reviewer_id: reviewer, join_date: '2022-06-01', password_hash: hash, ...extra });
    const anand = person('D001', 'Anand Krishnan', 'owner', chn, 'owner', 'Managing Partner', null);
    const meera = person('D002', 'Meera Raghavan', 'partner', chn, 'partner', 'Partner – HO In-charge', anand);
    const suresh = person('D003', 'Suresh Babu', 'branch', cbe, 'branch_manager', 'Branch Manager', anand);
    const kavitha = person('D004', 'Kavitha Sundaram', 'manager', chn, 'manager', 'Audit Manager', meera);
    const imran = person('D005', 'Imran Sheikh', 'manager2', blr, 'branch_manager', 'Branch In-charge', meera);
    const raja = person('D006', 'Raja Kumar', 'raja', chn, 'staff', 'Senior Associate', kavitha);
    const priya = person('D007', 'Priya Natarajan', 'priya', chn, 'staff', 'Associate', kavitha);
    const arjun = person('D008', 'Arjun Menon', 'arjun', blr, 'staff', 'Associate', imran);
    const divya = person('D009', 'Divya Ramesh', 'divya', cbe, 'staff', 'Senior Associate', suresh);
    const vikram = person('D010', 'Vikram Iyer', 'vikram', cbe, 'staff', 'Article Assistant', suresh);
    person('D011', 'Lakshmi Narayan', 'auditor', chn, 'auditor', 'Quality Auditor', anand, { branch_access: JSON.stringify([cbe, blr]) });
    db.update('branches', chn, { manager_id: meera });
    db.update('branches', cbe, { manager_id: suresh });
    db.update('branches', blr, { manager_id: imran });

    const team = { [chn]: { manager: kavitha, partner: meera, staff: [raja, priya] }, [cbe]: { manager: suresh, partner: anand, staff: [divya, vikram] }, [blr]: { manager: imran, partner: meera, staff: [arjun, arjun, raja] } };
    db.update('users', raja, { branch_access: JSON.stringify([blr]) });

    const TYPES = { 'Private Limited': 'C', LLP: 'F', 'Partnership Firm': 'F', Proprietorship: 'P', 'Trust / Society': 'T', Individual: 'P' };
    const clientRows = [
      ['Kaveri Textiles Private Limited', 'Kaveri Textiles', 'Private Limited', cbe], ['Nilgiri Foods LLP', 'Nilgiri Foods', 'LLP', cbe],
      ['Marina Logistics Private Limited', 'Marina Logistics', 'Private Limited', chn], ['Sri Venba Traders', 'Venba Traders', 'Proprietorship', chn],
      ['Adyar Health Foundation', 'Adyar Health', 'Trust / Society', chn], ['Coromandel Components Private Limited', 'Coromandel Components', 'Private Limited', chn],
      ['Silicon Lake Software Private Limited', 'Silicon Lake', 'Private Limited', blr], ['Hampi Craft Exports', 'Hampi Crafts', 'Partnership Firm', blr],
      ['Malleswaram Retail LLP', 'Malleswaram Retail', 'LLP', blr], ['Siruvani Pumps Private Limited', 'Siruvani Pumps', 'Private Limited', cbe],
      ['Thiru S. Demo Murugan', 'S. Murugan', 'Individual', chn], ['Vaigai Agro Private Limited', 'Vaigai Agro', 'Private Limited', chn],
    ];
    const clients = clientRows.map(([legal, trade, type, branch], i) => {
      const b = branches.find((x) => x.id === branch), t = team[branch];
      const pan = `ZZZ${TYPES[type]}D${String(i + 1).padStart(4, '0')}Z`;
      const first = `${b.gst}${pan}1Z`;
      return { branch, trade, id: db.insert('clients', {
        legal_name: legal, trade_name: trade, entity_type: type, pan, tan: `ZZZD${String(i + 1).padStart(5, '0')}Z`,
        gstins: JSON.stringify(type === 'Individual' ? [] : [first + gstinCheckDigit(first)]), address: `Demo Industrial Estate, ${b.name}`, state: b.state,
        contact_name: 'Demo Contact', contact_email: `accounts${i + 1}@client.example`, contact_phone: '00000 00000', branch_id: branch,
        partner_id: t.partner, manager_id: t.manager, staff: JSON.stringify([...new Set(t.staff)]), risk: pick(['Low', 'Low', 'Medium', 'High']),
        status: 'Active', engagement: i % 5 === 4 ? 'Renewal Due' : 'Signed', onboarded_on: '2023-04-01', billing_type: pick(['Fixed fee', 'Retainer']), agreed_fee: 25000 + rand(20) * 5000 }) };
    });

    const gens = [['Meera Raghavan', 'Partner / Employee', chn], ['Existing client referral', 'Existing client', null], ['Firm website', 'Website', null], ['Trade association seminar', 'Event / Seminar', cbe], ['Walk-in enquiry', 'Walk-in', blr]]
      .map(([name, type, branch]) => db.insert('lead_generators', { name, type, branch_id: branch }));
    const groups = db.all('SELECT id FROM service_groups');
    ['Pothigai Mills', 'Thamirabarani Dairy', 'Palani Constructions', 'Indiranagar Cafe Works', 'Kovai Precision Tools', 'Mylapore Clinic', 'Whitefield Design Studio', 'Noyyal Garments', 'Besant Nagar Bakers', 'Hosur Castings', 'Tambaram Steels', 'Jayanagar Books', 'Pollachi Coir', 'Velachery Motors']
      .forEach((name, i) => {
        const branch = [chn, cbe, blr][i % 3], stage = ['New', 'Contacted', 'Proposal Sent', 'Negotiation', 'Won', 'Lost', 'Won'][i % 7], date = addDays(today(), -rand(120));
        const incharge = db.get('SELECT manager_id FROM branches WHERE id=?', branch).manager_id;
        const closed = ['Won', 'Lost'].includes(stage);
        db.insert('leads', { lead_date: date, name: `${name} (demo)`, contact_name: 'Demo Contact', phone: '00000 00000', branch_id: branch, generator_id: gens[rand(gens.length)], group_id: pick(groups).id,
          stage, expected_fee: 15000 + rand(30) * 5000, next_follow_up: closed ? null : addDays(today(), rand(14) - 3), assigned_id: incharge, created_by: incharge, closed_on: closed ? today() : null });
      });

    const fy = db.get('SELECT * FROM financial_years WHERE ? BETWEEN start_date AND end_date', today());
    const periodFor = (date) => db.get("SELECT id FROM periods WHERE fy_id=? AND ? BETWEEN start_date AND end_date AND name NOT LIKE 'Q%' AND name<>'Full year'", fy.id, date)?.id ?? null;
    const services = ['GSTR-3B preparation', 'GSTR-1 preparation', 'TDS quarterly statement', 'Income tax return', 'Monthly bookkeeping', 'Statutory audit', 'Annual filing', 'Notice response', 'Payroll processing', 'MIS reporting', 'SOP creation']
      .map((n) => db.get('SELECT id, name FROM services WHERE name=?', n));
    const openStatuses = ['Not Started', 'Not Started', 'In Progress', 'In Progress', 'In Progress', 'Waiting for Client', 'Blocked', 'Ready for Review', 'Ready for Review', 'Rework Required', 'Approved'];

    for (let i = 0; i < 96; i++) {
      const client = clients[i % clients.length], t = team[client.branch], service = pick(services);
      const done = i < 56;
      const due = addDays(today(), done ? -(4 + rand(150)) : rand(50) - 12);
      const status = done ? (i === 5 ? 'Cancelled' : 'Completed') : pick(openStatuses);
      const completedOn = status === 'Completed' ? addDays(due, pick([-4, -3, -2, -1, -1, 0, 0, 2, 5])) : null;
      const created = addDays(completedOn ?? due, -(12 + rand(10)));
      const started = addDays(created, 2) > today() ? today() : addDays(created, 2);
      const submitted = completedOn ? addDays(completedOn, -1) : addDays(today(), -rand(4));
      const responsible = pick(t.staff), reviewer = t.manager;
      const est = 3 + rand(10);
      const rework = status === 'Rework Required' || rand(7) === 0 ? 1 : 0;
      const createdDay = created > today() ? today() : created;
      const id = db.insert('tasks', {
        client_id: client.id, branch_id: client.branch, service_id: service.id, fy_id: fy.id, period_id: periodFor(due < fy.end_date ? due : today()),
        title: `${service.name} – ${client.trade}`, responsible_id: responsible, reviewer_id: reviewer, planned_start: createdDay, due_date: due,
        priority: pick(['Low', 'Normal', 'Normal', 'Normal', 'High', 'Urgent']), est_hours: est, status, template_id: null,
        blocker: status === 'Waiting for Client' ? 'Bank statement awaited from the client' : status === 'Blocked' ? 'Portal access not yet available' : null,
        created_by: reviewer, created_at: stamp(createdDay), updated_at: stamp(completedOn ?? (createdDay)), rework_count: rework,
        started_at: status === 'Not Started' ? null : stamp(started), submitted_at: ['Ready for Review', 'Approved', 'Completed', 'Rework Required'].includes(status) ? stamp(submitted) : null,
        approved_at: ['Approved', 'Completed'].includes(status) ? stamp(submitted, 15) : null, completed_at: completedOn ? stamp(completedOn, 17) : null, completed_on: completedOn });
      const finished = ['Ready for Review', 'Approved', 'Completed'].includes(status);
      ['Collect information', 'Prepare working', 'Self-check and attach evidence'].forEach((text, n) => {
        const isDone = finished || (status !== 'Not Started' && n === 0);
        db.insert('checklist', { task_id: id, text, done: isDone ? 1 : 0, done_by: isDone ? responsible : null, done_at: isDone ? stamp(started) : null });
      });
      if (status !== 'Not Started' && status !== 'Cancelled')
        for (let n = 0; n <= rand(3); n++) {
          const date = addDays(started, n);
          db.insert('time_entries', { task_id: id, user_id: responsible, work_date: date > today() ? today() : date, hours: 1 + rand(7) / 2, note: 'Working on deliverable', created_at: stamp(started) });
        }
      db.insert('audit', { at: stamp(createdDay), actor_id: reviewer, entity: 'task', entity_id: id, action: 'created', detail: null });
      if (finished) db.insert('reviews', { task_id: id, submitted_by: responsible, submitted_at: stamp(submitted),
        ...(status === 'Ready for Review' ? {} : { reviewer_id: reviewer, decided_at: stamp(submitted, 15), decision: 'Approved', comment: 'Reviewed. Working agrees.' }) });
      if (status === 'Rework Required') db.insert('reviews', { task_id: id, submitted_by: responsible, submitted_at: stamp(submitted), reviewer_id: reviewer, decided_at: stamp(submitted, 15), decision: 'Rework Required', comment: 'Reconciliation difference to be explained.' });
      if (status !== 'Not Started') db.insert('audit', { at: stamp(completedOn ?? started, 17), actor_id: responsible, entity: 'task', entity_id: id, action: 'status changed', detail: JSON.stringify({ status: ['In Progress', status] }) });
    }
  });
}

/** Builds a fresh demo database and writes the sign-in details beside it. */
export function createDemo() {
  for (const suffix of ['', '-wal', '-shm']) rmSync(DEMO_DB + suffix, { force: true });
  const password = `Demo-${randomBytes(6).toString('hex')}-7`;
  const db = openDb(DEMO_DB);
  seedDemo(db, password);
  db.close();
  const logins = [['owner', 'Firm Owner'], ['partner', 'Partner, head office in-charge'], ['branch', 'Coimbatore in-charge'], ['manager2', 'Bengaluru in-charge'], ['manager', 'Manager / Reviewer'],
    ['raja', 'Staff'], ['priya', 'Staff'], ['arjun', 'Staff'], ['divya', 'Staff'], ['vikram', 'Staff'], ['auditor', 'Read-only']].map(([l, role]) => `${l}@demo.example  (${role})`);
  writeFileSync(root('data/demo-logins.txt'), `Demo sign-ins (fictional accounts, this computer only)\n\nPassword for all: ${password}\n\n${logins.join('\n')}\n`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  if (existsSync(DEMO_DB) && !process.argv.includes('--reset')) console.log('Demo data already present (use --reset to start over).');
  else {
    createDemo();
    console.log('Demo data created. Sign-in details are in data/demo-logins.txt');
  }
}
