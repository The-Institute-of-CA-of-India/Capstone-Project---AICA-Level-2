import { api, query } from '../api.js';
import { h, header, card, table, badge, empty, toast, fmtDate, fmtTime } from '../ui.js';
import { render } from '../app.js';

const LAW = { GST: 'gst', 'Income Tax': 'incometax', FEMA: 'tds', RBI: 'pf', SEBI: 'esi', 'Customs & Excise': 'tcs' };
const PLURAL = { Notification: 'Notifications', Circular: 'Circulars', 'GST Council meeting': 'GST Council meetings', 'Press release': 'Press releases' };
const topicTag = (t) => h('span', { class: `law law-${LAW[t] ?? ''}` }, t);
const link = (url, text) => h('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, text);

export const latestCard = (d) => card('Latest tax updates', d.rows.length
  ? h('ul', { class: 'list' }, d.rows.map((r) => h('li', null, topicTag(r.topic), ' ', link(r.url, r.title.length > 160 ? r.title.slice(0, 157) + '…' : r.title), h('div', { class: 'muted small' }, [fmtDate(r.date), r.number].filter(Boolean).join(' · ')))))
  : empty('No updates yet', 'They appear once this computer has been online.'),
h('p', null, h('a', { href: '#/updates' }, d.fresh ? `See all updates (${d.fresh} new)` : 'See all updates')));

export async function updatesView({ params }) {
  const d = await api.get('updates', params);
  const go = (change) => { location.hash = '#/updates' + query({ ...params, ...change }); };
  const search = h('input', { type: 'search', value: params.q ?? '', placeholder: 'Word or notification number', onchange: (e) => go({ q: e.target.value }) });
  const from = h('input', { type: 'date', value: params.from ?? '', onchange: (e) => go({ from: e.target.value }) });
  const to = h('input', { type: 'date', value: params.to ?? '', onchange: (e) => go({ to: e.target.value }) });
  // An old link with only a topic still opens the right subject.
  const group = params.group ?? Object.keys(d.groups).find((g) => d.groups[g].includes(params.topic)), total = (topics) => topics.reduce((n, t) => n + (d.counts[t] ?? 0), 0);
  const chip = (text, change, on) => h('a', { href: '#/updates' + query({ ...params, ...change }), 'aria-current': on ? 'page' : null }, text);
  const check = h('button', { onclick: async () => {
    check.disabled = true; check.textContent = 'Checking…';
    try { const r = await api.post('updates/check'); toast(`${r.added} new.` + (r.failed ? ` ${r.failed} source(s) could not be read.` : ''), r.failed > 0); render(); }
    catch (e) { toast(e.message, true); check.disabled = false; check.textContent = 'Check now'; }
  } }, 'Check now');
  return [
    header('Tax Updates', d.checked ? `From official websites. Last checked ${fmtTime(d.checked)}; checked every 6 hours while the app is open.` : 'From official websites. Not checked yet.',
      d.unread > 0 && h('button', { onclick: async () => { await api.post('updates/seen'); render(); } }, 'Mark all as read'), check),
    h('nav', { class: 'tabs', 'aria-label': 'Subject' }, [[null, 'All'], ['GST', 'GST'], ['Income Tax', 'Income Tax'], ['Other', 'Other updates']].map(([key, label]) =>
      chip(`${label} (${total(key ? d.groups[key] : d.topics)})`, { group: key, topic: null, kind: null }, (group ?? null) === key))),
    group === 'Other' && h('nav', { class: 'tabs small-tabs', 'aria-label': 'Law' }, h('span', { class: 'muted small' }, 'Law'), chip('All', { group, topic: null, kind: null }, !params.topic), d.groups.Other.map((t) => chip(`${t} (${d.counts[t] ?? 0})`, { group, topic: t, kind: null }, params.topic === t))),
    h('nav', { class: 'tabs small-tabs', 'aria-label': 'Type' }, h('span', { class: 'muted small' }, 'Type'), chip('All types', { kind: null }, !params.kind), d.kindNames.filter((k) => d.kinds[k] || params.kind === k).map((k) => chip(`${PLURAL[k] ?? k} (${d.kinds[k] ?? 0})`, { kind: k }, params.kind === k))),
    card([params.topic ?? (group === 'Other' ? 'Other updates' : group) ?? 'All updates', PLURAL[params.kind] ?? params.kind].filter(Boolean).join(': ').replace('GST: GST', 'GST'), h('div', { class: 'filters' }, h('label', null, 'Search', search), h('label', null, 'From', from), h('label', null, 'To', to), (params.q || params.from || params.to) && h('a', { class: 'button', href: '#/updates' + query({ ...params, q: null, from: null, to: null }) }, 'Clear')),
      table([
        { label: 'Date', class: 'nowrap', cell: (r) => h('div', null, fmtDate(r.date), r.fresh && h('div', null, badge('New'))) },
        { label: 'Topic', cell: (r) => h('div', null, topicTag(r.topic), h('div', { class: 'muted small' }, r.kind)) },
        { label: 'Update', cell: (r) => h('div', { class: 'update' }, r.number && h('b', null, r.number), h('div', null, r.title)) },
        { label: 'Original', class: 'nowrap', cell: (r) => link(r.url, 'Open') },
      ], d.rows, { emptyTitle: 'No updates found', emptyHint: 'Choose another type, change the search, or press Check now.' }),
      group === 'GST' && h('p', { class: 'small' }, h('b', null, 'GST list is not complete. '), 'The GST Council site is behind on circulars (none after June 2025 when this version was made), and CBIC openly shares only its latest few. For every circular and notification, open the GST menu on the ', link('https://taxinformation.cbic.gov.in/', 'CBIC tax portal'), '.'),
      h('p', { class: 'muted small' }, 'These are headlines for information. Read the original notification before advising a client or acting on it. Some sites publish late, so this may not be every update.')),
    h('div', { class: 'cols' },
      card('Sources', h('ul', { class: 'list' }, d.sources.map((s) => h('li', null, link(s.site, s.name), h('div', { class: s.error ? 'overdue small' : 'muted small' }, s.error ? `Not read: ${s.error}.` + (s.ok ? ` Last read ${fmtTime(s.ok)}.` : '') : s.ok ? `Read ${fmtTime(s.ok)}` : 'Not read yet'))))),
      card('Check these yourself', h('p', { class: 'muted small' }, 'These sites are not read automatically.'), h('ul', { class: 'list' }, d.links.map((l) => h('li', null, link(l.url, l.name)))))),
  ].filter(Boolean);
}
