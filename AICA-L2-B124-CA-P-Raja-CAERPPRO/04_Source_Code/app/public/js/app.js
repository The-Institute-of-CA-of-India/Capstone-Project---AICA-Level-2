import { api, whenSignedOut } from './api.js';
import { h, empty, header, card, toast } from './ui.js';
import { dashboardView } from './views/dashboard.js';
import { queueView, assignmentsView, taskView } from './views/tasks.js';
import { reviewView } from './views/review.js';
import { clientsView, clientView } from './views/clients.js';
import { mastersView } from './views/masters.js';
import { reportsView } from './views/reports.js';
import { calendarView } from './views/calendar.js';
import { leadsView } from './views/leads.js';
import { registerView } from './views/register.js';
import { billingView } from './views/billing.js';
import { attendanceView } from './views/attendance.js';
import { updatesView } from './views/updates.js';
import { emailsView } from './views/emails.js';
import { setupView } from './views/setup.js';
import { settingsView, laterView, passwordForm } from './views/other.js';

const NAV = [
  ['dashboard', 'Dashboard', dashboardView, '▦', '#ffb454'], ['queue', 'Work Queue', queueView, '☰', '#5ee6c5'], ['clients', 'Clients', clientsView, '◉', '#7cc4ff'],
  ['attendance', 'Attendance', attendanceView, '◷', '#9be7a0'], ['register', 'Inward / Outward', registerView, '⇄', '#8be0b0'], ['leads', 'Leads', leadsView, '✦', '#ff8fab'], ['assignments', 'Assignments', assignmentsView, '✔', '#b4e36b'], ['calendar', 'Calendar & Deadlines', calendarView, '▤', '#ffd85e'],
  ['updates', 'Tax Updates', updatesView, '⚑', '#ffb3a7'], ['billing', 'Billing', billingView, '₹', '#ffe08a'], ['review', 'Review Centre', reviewView, '✎', '#d3a6ff'], ['reports', 'Reports', reportsView, '▮', '#6ee7ff'], ['sop', 'SOP & Knowledge Base', laterView('sop'), '❖', '#ffa57a', true],
  ['documents', 'Documents', laterView('documents'), '▣', '#a9b8ff', true], ['emails', 'Automatic Emails', emailsView, '✉', '#ffc2d4'], ['settings', 'Settings', settingsView, '⚙', '#c9d6e2'], ['masters', 'Masters', mastersView, '◆', '#f6c177'],
];
const DETAIL = { task: taskView, client: clientView };
const root = document.getElementById('root');
const APP = 'CA ERP PRO';
// The official CA India logo, shown unaltered on white as the ICAI guidelines require.
const brand = () => h('div', { class: 'brand' }, h('img', { src: 'ca-india-logo.png', alt: 'CA India', width: 1081, height: 804 }), h('span', null, APP, h('small', null, 'ver 2.2')));

const clockFormat = new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', weekday: 'short', day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' });
const clock = h('div', { class: 'clock' });
const tick = () => { clock.textContent = clockFormat.format(new Date()) + ' IST'; };
tick();
setInterval(tick, 1000);
export const session = { me: null, demo: false, lookups: null };
export const refreshLookups = async () => {
  session.lookups = await api.get('lookups');
  // Suggestions offered by the State boxes on any form.
  if (!document.getElementById('states')) document.body.append(h('datalist', { id: 'states' }, session.lookups.states.map((s) => h('option', { value: s.name }))));
  return session.lookups;
};

function loginScreen(email = '', message = '') {
  const error = h('div', { class: 'error', role: 'alert', hidden: true });
  const form = h('form', { class: 'card' },
    brand(),
    h('h1', null, 'Sign in'),
    message && h('p', { class: 'good-note', role: 'status' }, message),
    h('label', null, 'User ID (your email)', h('input', { name: 'email', type: 'email', required: true, autocomplete: 'username', value: email })),
    h('label', null, 'Password', h('input', { name: 'password', type: 'password', required: true, autocomplete: 'current-password' })),
    error, h('button', { class: 'primary' }, 'Sign in'),
    session.demo && h('p', { class: 'muted small' }, 'Test data is loaded. Sign-ins for the test staff are in Test_Data\\1_Staff.xlsx.'));
  form.addEventListener('submit', async (e) => {
    e.preventDefault(); error.hidden = true;
    try { await api.post('login', Object.fromEntries(new FormData(form))); await start(); }
    catch (err) { error.textContent = err.message; error.hidden = false; }
  });
  root.replaceChildren(h('div', { class: 'login' }, form));
  form.elements[email ? 'password' : 'email'].focus();
}

async function signOut() {
  await api.post('logout').catch(() => {});
  session.me = null; location.hash = ''; loginScreen();
}

let page, links, shell, renderToken = 0;
function buildShell() {
  const hasMasters = session.me.can.editClients;
  links = new Map(NAV.filter(([k]) => (k !== 'masters' || hasMasters) && (k !== 'emails' || session.me.can.administer) && (k !== 'billing' || session.me.can.bill)).map(([key, label, , icon, colour, later]) => {
    const mark = h('i', { 'aria-hidden': 'true' }, icon);
    mark.style.color = colour;
    return [key, h('a', { href: '#/' + key }, mark, h('span', null, label), later && h('small', null, 'Later'))];
  }));
  page = h('main', { class: 'page', id: 'main', tabindex: '-1' });
  shell = h('div', { class: 'shell' },
    h('nav', { class: 'side', 'aria-label': 'Main' }, brand(), [...links.values()]),
    h('div', { class: 'main' },
      h('header', { class: 'top' },
        h('button', { class: 'menu', 'aria-label': 'Open menu', onclick: (e) => { e.stopPropagation(); shell.classList.toggle('open'); } }, '☰ Menu'),
        clock,
        h('div', { class: 'who' }, h('b', null, session.me.name), h('div', { class: 'muted small' }, session.me.roleLabel)),
        h('button', { onclick: signOut }, 'Sign out')),
      session.demo && h('div', { class: 'banner' }, 'TEST DATA – everything here is fictional. Do not enter real client information. When done: Settings > This computer > Finish testing.'),
      page));
  shell.addEventListener('click', () => shell.classList.remove('open'));
  root.replaceChildren(shell);
}

export async function render() {
  if (!session.me || session.me.mustChange) return;
  const token = ++renderToken;
  document.querySelectorAll('dialog').forEach((d) => d.remove());
  const [path, search] = location.hash.slice(2).split('?');
  const [name, id] = path.split('/');
  const entry = NAV.find(([k]) => k === name);
  const view = DETAIL[name] ?? (entry && links.has(name) ? entry[2] : dashboardView);
  const active = name === 'task' ? 'assignments' : name === 'client' ? 'clients' : links.has(name) ? name : 'dashboard';
  for (const [key, a] of links) key === active ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current');
  try {
    await refreshLookups();
    const content = await view({ id: Number(id), params: Object.fromEntries(new URLSearchParams(search)) });
    if (token === renderToken) page.replaceChildren(...[content].flat());
  } catch (err) {
    if (token === renderToken && session.me) page.replaceChildren(header('Could not open this page'), card(null, empty(err.message, 'Go back or try again.', h('button', { onclick: render }, 'Try again'))));
  }
}

async function start() {
  const config = await api.get('config');
  if (config.setup) return setupView({ brand, testData: config.setup.testData, states: config.setup.states ?? [], show: (page) => root.replaceChildren(h('div', { class: 'login' }, page)), opened: async (account, message) => {
    session.demo = (await api.get('config')).demo;
    if (!account) return loginScreen('', message);
    try { await api.post('login', account); } catch { return loginScreen(account.email, 'Your account is ready. Please sign in.'); }
    location.hash = '#/dashboard';
    return start();
  } });
  session.demo = config.demo;
  try { session.me = await api.get('me'); } catch { return loginScreen(); }
  if (session.me.mustChange) {
    return root.replaceChildren(h('div', { class: 'login' }, h('div', { class: 'card' }, h('h1', null, 'Set your own password'),
      h('p', { class: 'muted' }, 'Replace the temporary password before continuing.'), passwordForm(async () => { toast('Password changed.'); await start(); }))));
  }
  buildShell();
  await render();
}

whenSignedOut(() => { if (session.me) { session.me = null; loginScreen(); } });
addEventListener('hashchange', () => { render(); scrollTo(0, 0); });
start().catch((e) => root.replaceChildren(h('div', { class: 'login' }, card(null, empty('Cannot reach the server', e.message)))));
