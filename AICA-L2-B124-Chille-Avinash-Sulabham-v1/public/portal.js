import { $, api, date, download, el, LABELS, message } from '/ui.js';

const tracking = location.pathname === '/track';
const account = location.pathname === '/account';
const requests = location.pathname === '/requests';
const requestId = new URLSearchParams(location.search).get('id') ?? '';
const requestQuery = 'id=' + encodeURIComponent(requestId);
let lastResult = '';
let completeShown = false;
let connected = false;
let storage;
try { storage = sessionStorage; } catch {}
$('#submit-view').hidden = tracking || account || requests;
$('#track-view').hidden = !tracking;
$('#account-view').hidden = !account;
$('#requests-view').hidden = !requests;

function showService(data) {
  $('#demo-banner').hidden = !data.demo;
  $('#samples').hidden = !data.demo;
  const availability = $('#availability');
  availability.textContent = data.online ? 'Engine online' : 'Engine offline';
  availability.dataset.state = data.online ? 'online' : 'offline';
  $('#service-detail').textContent = data.online
    ? 'The verification engine is connected.'
    : 'Requests are saved here and sent when the verification engine reconnects.';
}
async function refreshService() {
  try { showService(await (await api('/api/service')).json()); }
  catch {
    $('#availability').textContent = 'Status unavailable';
    $('#service-detail').textContent = 'If submission fails, try again shortly.';
  }
  if (!tracking) setTimeout(refreshService, 15_000);
}

function renderItem(row) {
  const item = el('article', '', 'result');
  const title = el('div', '', 'section-top');
  title.append(el('h3', row.udin), el('span', LABELS[row.status], 'badge ' + row.status));
  item.append(title);
  if (!row.result) return item;
  const record = row.result;
  const detail = el('dl', '', 'result-details');
  const fields = [
    ['Original verification or attempt', date(record.checked)],
    ['Result basis', { historical: 'Historical database result', fresh: 'New lookup', attempt: 'Unsuccessful attempt' }[record.basis]],
    ['Source', record.source], ['Auditor', record.auditor], ['Membership number', record.membership],
    ['Document particulars', record.document],
    ['Financial particulars', record.financial || (row.status === 'cached' ? 'No turnover or net worth figures were saved for this check.' : '')],
  ];
  for (const [label, value] of fields) {
    if (!value) continue;
    const pair = el('div');
    pair.append(el('dt', label), el('dd', value, label === 'Financial particulars' ? 'pre' : ''));
    detail.append(pair);
  }
  item.append(detail);
  if (['not_verified', 'not_found'].includes(row.status)) {
    item.append(el('p', 'You can submit this UDIN in a new request for another check.', 'muted small'));
  }
  if (record.evidence) {
    const evidence = el('button', 'Download recorded evidence', 'link-button');
    evidence.type = 'button';
    evidence.onclick = () => download('/api/evidence?' + requestQuery + '&udin=' + encodeURIComponent(row.udin), row.udin + '-evidence.txt')
      .catch(error => message($('#tracking-error'), error.message));
    item.append(evidence);
  }
  return item;
}
async function refreshTracking() {
  let again = true;
  try {
    const result = await (await api('/api/status?' + requestQuery)).json();
    showService(result);
    message($('#tracking-error'), '');
    const fingerprint = JSON.stringify(result.items);
    if (fingerprint !== lastResult) $('#results').replaceChildren(...result.items.map(renderItem));
    lastResult = fingerprint;
    $('#request-id').textContent = 'Request ID ' + result.id;
    const done = result.items.filter(row => !['pending','processing'].includes(row.status)).length;
    const reused = result.items.filter(row => row.result?.basis === 'historical').length;
    message($('#historical-info'), reused ? `${reused} saved ${reused === 1 ? 'result was' : 'results were'} reused. See the original verification dates below.` : '');
    $('#progress').max = result.items.length;
    $('#progress').value = done;
    $('#progress-label').textContent = `${done} of ${result.items.length} complete` +
      (!result.online && !result.complete ? ' · Engine offline. Your request is saved.' : '');
    $('#downloads').hidden = !result.complete;
    if (result.complete && !completeShown && (connected || storage?.getItem('aai-new') === result.id)) {
      completeShown = true;
      storage?.removeItem('aai-new');
      $('#complete-dialog').showModal();
    }
    connected = true;
    again = !result.complete;
  } catch (error) {
    if (error.status === 401) return location.reload();
    message($('#tracking-error'), error.message);
    $('#progress-label').textContent = error.status === 404 ? 'Tracking link unavailable' : 'Waiting to reconnect';
    again = error.status !== 404;
  }
  if (again) setTimeout(refreshTracking, 4000);
}

function countInputs() {
  const count = $('#udins').value.trim().split(/[\s,;]+/u).filter(Boolean).length;
  $('#input-count').textContent = count + (count === 1 ? ' entry' : ' entries');
}
$('#udins').addEventListener('input', countInputs);
$('#samples').onclick = () => {
  $('#udins').value = '99000000SAMPLE0001\n99000000SAMPLE0002\n99000000SAMPLE0003\n99000000SAMPLE0004';
  countInputs();
};
$('#submit-form').onsubmit = async event => {
  event.preventDefault();
  const button = $('#submit-button');
  button.disabled = true;
  message($('#submit-error'), '');
  try {
    const result = await (await api('/api/submit', { udins: $('#udins').value, requestPin: $('#request-pin').value })).json();
    storage?.setItem('aai-new', result.id);
    if (result.duplicates) storage?.setItem('aai-duplicates', String(result.duplicates));
    location.assign('/track?id=' + encodeURIComponent(result.id));
  } catch (error) {
    message($('#submit-error'), error.message);
  } finally { button.disabled = false; }
};

if (tracking) {
  const duplicates = storage?.getItem('aai-duplicates');
  if (duplicates) {
    $('#tracking-info').append(' ' + duplicates + (duplicates === '1' ? ' duplicate entry was removed.' : ' duplicate entries were removed.'));
    storage?.removeItem('aai-duplicates');
  }
  $('#copy-link').onclick = async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      $('#copy-link').textContent = 'Link copied';
    } catch { message($('#tracking-error'), 'Select and copy the address from your browser.'); }
  };
  $('#downloads').onclick = event => {
    const format = event.target.dataset.format;
    if (format) void download('/api/report?' + requestQuery + '&format=' + format, 'udin-verification.' + format)
      .catch(error => message($('#tracking-error'), error.message));
  };
  void refreshTracking();
} else if (requests) {
  let before = 0;
  async function loadRequests() {
    $('#more-requests').disabled = true;
    try {
      const list = await (await api('/api/requests?before=' + before)).json();
      for (const row of list) {
        const item = el('article', '', 'result');
        const link = el('a', 'Request from ' + date(row.created));
        link.href = '/track?id=' + encodeURIComponent(row.id);
        item.append(link, el('p', `${row.complete} of ${row.total} complete`, 'muted'));
        $('#request-list').append(item);
      }
      if (!list.length && !before) $('#request-list').append(el('p', 'No requests yet.', 'muted'));
      $('#more-requests').hidden = list.length < 50;
      if (list.length) before = list.at(-1).cursor;
    } catch (error) { message($('#requests-error'), error.message); }
    finally { $('#more-requests').disabled = false; }
  }
  $('#more-requests').onclick = loadRequests;
  void loadRequests();
} else if (account) {
  void api('/api/account').then(response => response.json())
    .then(person => { $('#account-name').textContent = person.name + ' · ' + person.username; })
    .catch(error => message($('#account-error'), error.message));
  $('#credentials').onsubmit = async event => {
    event.preventDefault();
    event.submitter.disabled = true;
    try {
      await api('/api/account', Object.fromEntries(new FormData(event.currentTarget)));
      location.assign('/');
    } catch (error) {
      message($('#account-error'), error.message);
    } finally {
      event.submitter.disabled = false;
    }
  };
} else void refreshService();

$('#member-sign-out').onclick = async () => {
  try { await api('/api/sign-out', {}); location.assign('/'); }
  catch (error) {
    if (error.status === 401) location.assign('/');
    else alert(error.message);
  }
};
