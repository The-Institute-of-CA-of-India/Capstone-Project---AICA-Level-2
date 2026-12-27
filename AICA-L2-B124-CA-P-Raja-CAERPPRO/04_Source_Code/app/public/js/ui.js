// Small reusable building blocks. Text is always inserted as text, never as HTML.
export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props ?? {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k in el && typeof v !== 'string') el[k] = v;
    else el.setAttribute(k, v);
  }
  el.append(...children.flat(Infinity).filter((c) => c != null && c !== false).map((c) => (c instanceof Node ? c : String(c))));
  return el;
}

export function toast(message, bad) {
  const note = h('div', { class: bad ? 'bad' : '' }, message);
  document.getElementById('toast').append(note);
  setTimeout(() => note.remove(), 4500);
}

export const fmtDate = (d) => (d ? new Date(d.slice(0, 10) + 'T00:00:00Z').toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' }) : '—');
export const fmtTime = (iso) => new Date(iso).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' });

const TONES = { Completed: 'green', Approved: 'green', Active: 'green', 'In Progress': 'blue', 'Ready for Review': 'blue', 'Waiting for Client': 'amber', 'Rework Required': 'amber',
  'At office': 'green', Away: 'red', 'Rough location': 'amber', 'Filled in': 'amber', 'Location not allowed': 'red', 'Location not available': 'amber', 'Location took too long': 'amber', 'Location not supported': 'amber',
  Blocked: 'red', Won: 'green', Lost: 'red', Inward: 'blue', Outward: 'amber', Cancelled: 'red', Received: 'blue', 'Under Process': 'amber', Dispatched: 'blue', Acknowledged: 'green', Closed: 'green', Sent: 'green', Failed: 'red', Pending: 'amber', 'Draft bill': 'blue', 'Bill made': 'blue', Draft: 'amber', Accepted: 'green', Declined: 'red', Expired: 'red', Paid: 'green', Credited: 'blue', Running: 'green', Stopped: 'red', 'Part paid': 'blue', Overdue: 'red', Unpaid: 'amber', New: 'blue', Contacted: 'blue', 'Proposal Sent': 'amber', Negotiation: 'amber', Urgent: 'red', High: 'amber', 'On Hold': 'amber', 'Renewal Due': 'amber' };
export const badge = (text) => h('span', { class: 'badge ' + (TONES[text] ?? '') }, text);

export const empty = (title, hint, action) => h('div', { class: 'empty' }, h('b', null, title), h('p', null, hint), action);
export const header = (title, subtitle, ...actions) =>
  h('div', { class: 'head' }, h('div', null, h('h1', null, title), subtitle && h('p', { class: 'muted' }, subtitle)), h('div', { class: 'actions' }, actions));
export const card = (title, ...body) => h('section', { class: 'card' }, title && h('h2', null, title), body);
export const stat = (label, value, href, alert) =>
  h(href ? 'a' : 'div', { class: 'stat' + (alert && value ? ' alert' : ''), href }, h('b', null, value), h('span', null, label));

/** columns: [{label, cell(row), class}] */
export function table(columns, rows, { emptyTitle = 'Nothing to show', emptyHint = 'Try changing the filters.' } = {}) {
  if (!rows.length) return empty(emptyTitle, emptyHint);
  return h('div', { class: 'scroll' }, h('table', { class: 'stack' },
    h('thead', null, h('tr', null, columns.map((c) => h('th', { class: c.class }, c.label)))),
    h('tbody', null, rows.map((row) => h('tr', null, columns.map((c) => h('td', { class: c.class, 'data-label': c.label }, c.cell(row))))))));
}

export const bars = (items, href) => {
  const max = Math.max(1, ...items.map((i) => i.count));
  return items.length ? items.map((i) => h(href ? 'a' : 'div', { class: 'bar', href: href?.(i) }, h('span', null, i.name), h('span', null, h('i', { style: null })), h('b', null, i.count)))
    .map((el, n) => { el.children[1].firstChild.style.width = (100 * items[n].count) / max + '%'; return el; })
    : empty('No work yet', 'Figures appear once assignments exist.');
};

/** Keeps the common filters in view and folds the rest away; opens itself if a folded one is in use. */
export function filterPanel(main, more, params, moreNames) {
  return h('div', { class: 'filter-panel' }, h('div', { class: 'filters' }, main),
    h('details', { open: moreNames.some((n) => params[n]) }, h('summary', null, 'More filters'), h('div', { class: 'filters' }, more)));
}

export const option = (value, label, selected) => h('option', { value: String(value), selected: String(value) === String(selected ?? '') }, label);
export const select = (name, options, value, blank = '—') =>
  h('select', { name }, blank !== null && option('', blank, value), options.map((o) => option(o.v ?? o.id ?? o, o.l ?? o.name ?? o, value)));

/** Builds a labelled form control from a field definition. */
export function field(def, value) {
  const { n, t = 'text', opts } = def;
  let input;
  if (t === 'select' || t === 'ref') input = select(n, opts ?? [], value);
  else if (t === 'textarea' || t === 'lines') input = h('textarea', { name: n }, Array.isArray(value) ? value.join('\n') : value ?? '');
  else if (t === 'checkbox') input = h('input', { type: 'checkbox', name: n, checked: !!value });
  else if (t === 'multiref') {
    const chosen = new Set((value ?? []).map(Number));
    input = h('div', { class: 'checks', role: 'group', 'aria-label': def.l, 'data-multi': n },
      opts?.length ? opts.map((o) => h('label', null, h('input', { type: 'checkbox', value: String(o.id), checked: chosen.has(o.id) }), o.name)) : h('span', { class: 'muted' }, 'None available'));
  } else input = h('input', { name: n, type: t === 'password' ? 'password' : t === 'number' ? 'number' : t === 'date' ? 'date' : t === 'email' ? 'email' : 'text',
    step: t === 'number' ? 'any' : null, value: value ?? '', autocomplete: t === 'password' ? 'new-password' : 'off', placeholder: def.hint, list: null });
  if (def.people || def.suggest) input.setAttribute('list', def.suggest ?? 'people');
  return h(t === 'multiref' ? 'div' : 'label', { class: 'field' + (['textarea', 'lines', 'multiref'].includes(t) ? ' wide' : ''), 'data-field': n },
    h('span', null, def.l, def.req && ' *'), input, def.help && h('small', null, def.help), h('small', { class: 'err' }));
}

export function readForm(form) {
  const data = {};
  for (const el of form.querySelectorAll('[name]')) data[el.name] = el.type === 'checkbox' ? el.checked : el.value;
  for (const group of form.querySelectorAll('[data-multi]')) data[group.dataset.multi] = [...group.querySelectorAll('input:checked')].map((i) => Number(i.value));
  return data;
}

/** Modal form. submit(data) may throw an ApiError; its field messages are shown inline. */
export function dialog(title, body, submit, { action = 'Save', intro } = {}) {
  const error = h('div', { class: 'error', role: 'alert', hidden: true });
  const button = h('button', { type: 'submit', class: 'primary' }, action);
  const form = h('form', { novalidate: true }, h('h2', null, title), intro && h('p', { class: 'muted' }, intro), body, error,
    h('div', { class: 'actions' }, button, h('button', { type: 'button', onclick: () => { box.close(); box.remove(); } }, 'Cancel')));
  const box = h('dialog', { 'aria-label': title, onclose: () => box.remove() }, form);
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    button.disabled = true; error.hidden = true;
    form.querySelectorAll('.err').forEach((x) => (x.textContent = ''));
    try { await submit(readForm(form)); box.close(); box.remove(); }
    catch (err) {
      error.textContent = err.message; error.hidden = false;
      for (const [name, message] of Object.entries(err.fields ?? {})) {
        const slot = form.querySelector(`[data-field="${name}"] .err`);
        if (slot) slot.textContent = message;
      }
      error.scrollIntoView({ block: 'nearest' });
    } finally { button.disabled = false; }
  });
  document.body.append(box);
  box.showModal();
  return box;
}
