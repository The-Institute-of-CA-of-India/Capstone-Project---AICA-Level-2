// Automatic birthday and welcome emails.
// Every message is logged first under a unique reference, so none can go out twice.
import { can } from './access.js';
import { addDays, fail, now, today } from './util.js';
import { compose } from './messages.js';
import { sendSmtp } from './smtp.js';
import { makePdf } from './pdf.js';
import { documentMail, queueReminders } from './billing.js';
import { rupees } from './gst.js';

const GREETINGS = ['birthday', 'staff', 'client'], KINDS = [...GREETINGS, 'invoice', 'receipt', 'credit', 'reminder'];
const dmy = (d) => d.split('-').reverse().join('-');
const MAX_TRIES = 5, WELCOME_DAYS = 7;
const EMAIL = /^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$/;

const isDemo = (db) => db.meta('demo') === '1';
const setting = (db, key, fallback) => db.meta('mail_' + key) ?? fallback;
const isOn = (db, kind) => setting(db, 'on_' + kind, '1') === '1';
const firmOf = (db) => db.get('SELECT * FROM firm') ?? { name: 'Our Office' };
const hourFormat = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', hour: '2-digit', hourCycle: 'h23' });
const istHour = () => Number(hourFormat.format(new Date()));

function queue(db, kind, ref, personId, name, email, day = today(), checked = false) {
  if (isDemo(db) || !email || (!checked && !isOn(db, kind))) return false;
  return db.run('INSERT OR IGNORE INTO mail_log(ref,kind,person_id,name,email,status,created_on) VALUES(?,?,?,?,?,?,?)',
    ref, kind, personId, name, email, 'Queued', day).changes > 0;
}

/** Called when an employee is added or a client becomes Active. Returns a note for the screen, or null. */
export function queueWelcome(db, kind, id) {
  let name, email;
  if (kind === 'staff') ({ name, email } = db.get('SELECT name,email FROM users WHERE id=?', id));
  else {
    const c = db.get('SELECT * FROM clients WHERE id=?', id);
    name = c.contact_name || c.trade_name || c.legal_name;
    email = c.contact_email;
  }
  return queue(db, kind, `${kind}:${id}`, id, name, email) ? `Welcome email queued for ${email}.` : null;
}

/** Queues a quotation, invoice, receipt or reminder. Someone pressing Send overrides the automatic setting. */
export function queueDocument(db, kind, id, name, email, asked = kind === 'quote') {
  if (isDemo(db) || !email || (!asked && !isOn(db, kind))) return null;
  const n = db.get('SELECT COUNT(*) AS n FROM mail_log WHERE kind=? AND person_id=?', kind, id).n + 1;
  // "asked" rows carry a marker so they still go when the automatic setting is off.
  return queue(db, kind, `${kind}:${id}:${n}${asked ? ':asked' : ''}`, id, name, email, today(), true) ? `Email queued for ${email}.` : null;
}

const isLeap = (y) => (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;
/** The birthday's date in a given year; 29 February is wished on the 28th in other years. */
export const birthdayIn = (birth, year) => `${year}-${birth.slice(5) === '02-29' && !isLeap(year) ? '02-28' : birth.slice(5)}`;
const birthdayStaff = (db, day) => db.all('SELECT id,name,email,birth_date FROM users WHERE active=1 AND birth_date IS NOT NULL AND (exit_date IS NULL OR exit_date>=?) ORDER BY name', day);

function queueBirthdays(db, day) {
  const year = Number(day.slice(0, 4));
  for (const p of birthdayStaff(db, day)) if (birthdayIn(p.birth_date, year) === day) queue(db, 'birthday', `birthday:${p.id}:${year}`, p.id, p.name, p.email, day);
}

export function createMailer(db, { secrets, send = sendSmtp, pdf = makePdf }) {
  let busy = false, password = null;
  const ready = () => !!setting(db, 'user', '') && secrets.exists();
  const admin = (u) => { if (!can.administer(u)) fail(403, 'Only the Firm Owner can manage automatic emails.'); };

  async function deliver(kind, name, email, doc) {
    password ??= await secrets.read();
    const user = setting(db, 'user', ''), firm = doc?.firm ?? firmOf(db);
    const shown = doc && { number: doc.number, total: `₹ ${rupees(doc.total)}`, due: doc.due && dmy(doc.due), date: dmy(doc.date) };
    const attachment = doc && { name: `${doc.number.replaceAll('/', '-')}.pdf`, data: await pdf(doc.html) };
    await send({ from: user, fromName: firm.name, to: email, toName: name, ...compose(kind, name, firm, shown), attachment }, { user, pass: password });
  }

  async function sendQueued() {
    for (const m of db.all("SELECT * FROM mail_log WHERE status='Queued' AND (next_try IS NULL OR next_try<=?) ORDER BY id LIMIT 20", now())) {
      const greeting = GREETINGS.includes(m.kind);
      if (!m.ref.endsWith(':asked') && !isOn(db, m.kind)) continue;
      const doc = greeting ? undefined : documentMail(db, m.kind, m.person_id);
      if (doc === null) { db.update('mail_log', m.id, { status: 'Not sent', error: 'No longer needed: paid or cancelled.' }); continue; }
      const attempts = m.attempts + 1;
      db.update('mail_log', m.id, { status: 'Sending', attempts });
      try {
        await deliver(m.kind, m.name, m.email, doc);
        db.update('mail_log', m.id, { status: 'Sent', sent_at: now(), error: null });
      } catch (e) {
        db.update('mail_log', m.id, e.uncertain
          ? { status: 'Failed', error: `${e.message} It may have been sent: check the Gmail Sent folder before trying again.` }
          : { status: attempts >= MAX_TRIES ? 'Failed' : 'Queued', error: e.message, next_try: new Date(Date.now() + 2 ** attempts * 3 * 6e4).toISOString() });
        if (e.smtp === 535 || e.smtp === 534) return;
      }
    }
  }

  async function run({ day = today(), hour = istHour() } = {}) {
    if (busy || isDemo(db)) return;
    busy = true;
    try {
      if (hour >= Number(setting(db, 'hour', '9'))) { queueBirthdays(db, day); if (ready()) queueReminders(db, day); }
      // Birthday wishes lapse at the end of the day, welcomes after a week.
      db.run(`UPDATE mail_log SET status='Not sent', error=COALESCE(error,'Email was not set up in time.')
        WHERE status='Queued' AND ((kind='birthday' AND created_on<?) OR created_on<?)`, day, addDays(day, -WELCOME_DAYS));
      if (ready()) await sendQueued();
    } finally { busy = false; }
  }

  return {
    run,
    start() {
      // A message caught mid-send by a shutdown may already have gone, so it is not repeated automatically.
      db.run("UPDATE mail_log SET status='Failed', error='The app closed while sending. Check the Gmail Sent folder before trying again.' WHERE status='Sending'");
      const go = () => run().catch((e) => console.error('EMAIL: ' + e.message));
      setTimeout(go, 5000).unref();
      setInterval(go, 60000).unref();
    },
    preview(u, kind) {
      admin(u);
      if (!GREETINGS.includes(kind)) fail(404, 'Not found.');
      return compose(kind, kind === 'client' ? 'Client Name' : 'Staff Name', firmOf(db)).html;
    },
    overview(u) {
      admin(u);
      const day = today(), year = Number(day.slice(0, 4));
      const next = (birth) => { const d = birthdayIn(birth, year); return d >= day ? d : birthdayIn(birth, year + 1); };
      return {
        demo: isDemo(db), firm: firmOf(db).name, user: setting(db, 'user', ''), hasPassword: secrets.exists(), hour: Number(setting(db, 'hour', '9')),
        on: Object.fromEntries(KINDS.map((k) => [k, isOn(db, k)])),
        missing: db.all('SELECT name FROM users WHERE active=1 AND birth_date IS NULL ORDER BY name').map((x) => x.name),
        upcoming: birthdayStaff(db, day).map((p) => ({ name: p.name, date: next(p.birth_date) })).sort((a, b) => a.date.localeCompare(b.date)).slice(0, 10),
        log: db.all('SELECT id,kind,name,email,status,error,created_on,sent_at FROM mail_log ORDER BY id DESC LIMIT 50'),
      };
    },
    async save(u, body) {
      admin(u);
      const user = String(body.user ?? '').trim(), hour = Number(body.hour), given = String(body.password ?? '').replace(/\s+/g, '');
      if (!EMAIL.test(user)) fail(422, 'Enter a valid Gmail address.', { user: 'Not valid' });
      if (!Number.isInteger(hour) || hour < 0 || hour > 23) fail(422, 'Choose a sending time.', { hour: 'Not valid' });
      if (given && !/^[a-z]{16}$/i.test(given)) fail(422, 'A Gmail App Password has 16 letters. Do not use your normal Gmail password.', { password: '16 letters expected' });
      if (given) { await secrets.save(given); password = given; }
      else if (user !== setting(db, 'user', '')) { secrets.clear(); password = null; }
      db.setMeta('mail_user', user);
      db.setMeta('mail_hour', String(hour));
      for (const k of KINDS) db.setMeta('mail_on_' + k, body['on_' + k] ? '1' : '0');
      db.audit(u.id, 'email settings', null, 'updated', { address: user, ...(given && { password: 'replaced' }) });
      return { ok: true };
    },
    async test(u) {
      admin(u);
      if (isDemo(db)) fail(409, 'Emails are switched off in the demo copy.');
      if (!ready()) fail(422, 'Save the Gmail address and App Password first.');
      try { for (const kind of GREETINGS) await deliver(kind, 'Test Name', setting(db, 'user', '')); } catch (e) { fail(502, e.message); }
      db.audit(u.id, 'email settings', null, 'test emails sent');
      return { ok: true };
    },
    retry(u, id) {
      admin(u);
      const m = db.get("SELECT * FROM mail_log WHERE id=? AND status IN ('Failed','Not sent')", id) ?? fail(404, 'This email cannot be sent again.');
      if (m.kind === 'birthday' && m.created_on !== today()) fail(409, 'That birthday has passed.');
      db.update('mail_log', id, { status: 'Queued', attempts: 0, next_try: null, error: null, created_on: today() });
      db.audit(u.id, 'email', id, 'queued again');
      return { ok: true };
    },
  };
}
