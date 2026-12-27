import { api, query } from '../api.js';
import { h, header, card, table, select, empty, fmtDate } from '../ui.js';
import { session } from '../app.js';
import { recordDialog } from './forms.js';

export const lawTag = (law) => h('span', { class: 'law law-' + law.replace(/\W+/g, '').toLowerCase() }, law);
export const CAUTION = 'Statutory dates were compiled from secondary websites on 22 Dec 2026, not from official notifications. Confirm on the department portal before relying on them.';

export async function calendarView({ params }) {
  const [d, defs] = await Promise.all([api.get('calendar', params), api.get('masters')]);
  const def = defs.compliance;
  const [y, m] = d.month.split('-').map(Number);
  const go = (changes) => { location.hash = '#/calendar' + query({ ...params, ...changes }); };
  const shift = (n) => go({ month: new Date(Date.UTC(y, m - 1 + n, 1)).toISOString().slice(0, 7) });
  const title = new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString('en-IN', { month: 'long', year: 'numeric', timeZone: 'UTC' });
  const law = select('law', session.lookups.laws, params.law, 'All laws');
  law.addEventListener('change', () => go({ law: law.value }));
  const month = h('input', { type: 'month', value: d.month, onchange: (e) => e.target.value && go({ month: e.target.value }) });

  const blanks = (new Date(d.first + 'T00:00:00Z').getUTCDay() + 6) % 7;
  const days = Array.from({ length: Number(d.last.slice(8)) }, (_, i) => {
    const date = `${d.month}-${String(i + 1).padStart(2, '0')}`;
    const items = d.items.filter((x) => x.date === date), tasks = d.tasks.filter((t) => t.due_date === date);
    return h('div', { class: 'day' + (date === d.today ? ' today' : '') }, h('b', null, i + 1),
      items.map((x) => h('div', { class: 'chip law-' + x.law.replace(/\W+/g, '').toLowerCase(), title: `${x.name} – ${x.applies_to ?? ''}` }, x.name.split(' – ')[0])),
      tasks.length > 0 && h('a', { class: 'chip firm', href: '#/assignments' + query({ view: 'open', from: date, to: date }) }, `${tasks.length} firm task${tasks.length > 1 ? 's' : ''}`));
  });

  const columns = [
    { label: 'Due', class: 'nowrap', cell: (x) => h('b', null, fmtDate(x.date)) },
    { label: 'Law', cell: (x) => lawTag(x.law) },
    { label: 'Compliance', cell: (x) => h('div', null, x.name, x.note && h('div', { class: 'muted small' }, x.note)) },
    { label: 'Applies to', cell: (x) => x.applies_to },
    { label: 'Verification', cell: (x) => h('div', null, h('span', { class: 'badge ' + (x.checked === 'Firm confirmed' ? 'green' : x.checked === 'Not verified' ? 'red' : 'amber') }, x.checked),
      x.source?.startsWith('https://') && h('div', { class: 'small' }, h('a', { href: x.source, target: '_blank', rel: 'noopener noreferrer' }, 'Source'))) },
  ];
  if (def.canWrite) columns.push({ label: 'Action', cell: (x) => h('button', { onclick: () => recordDialog('compliance', def, { ...x, active: !!x.active }), 'aria-label': `Edit ${x.name}` }, 'Edit') });

  return [
    header('Calendar & Deadlines', 'Income Tax, TDS, TCS, GST, PF, ESI and ROC dates, with your firm’s open task deadlines.',
      def.canWrite && h('button', { class: 'primary', onclick: () => recordDialog('compliance', def) }, 'New due date')),
    h('p', { class: 'notice' }, CAUTION),
    h('div', { class: 'filters' }, h('button', { onclick: () => shift(-1) }, '‹ Previous'), h('label', null, 'Month', month), h('button', { onclick: () => shift(1) }, 'Next ›'), h('label', null, 'Law', law),
      h('button', { onclick: () => go({ month: '' }) }, 'This month')),
    card(title, h('div', { class: 'month' }, ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((w) => h('div', { class: 'weekday' }, w)),
      Array.from({ length: blanks }, () => h('div', { class: 'day blank' })), days),
      h('p', { class: 'muted small' }, 'Dates are not moved for weekends or holidays.')),
    card(`Statutory due dates in ${title}`, d.items.length ? table(columns, d.items) : empty('No dates recorded', def.canWrite ? 'Add them with “New due date”.' : 'Ask a partner to add them.')),
  ];
}
