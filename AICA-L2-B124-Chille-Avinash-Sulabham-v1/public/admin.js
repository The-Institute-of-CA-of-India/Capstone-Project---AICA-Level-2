import { $, api, date, download, el, LABELS, message } from '/ui.js';
import { setupWorkflow } from '/admin-workflow.js';

let setup = false;
let demo = false;
let editingProfile = false;
let activeKey = '';
let search = '';
let dashboardBusy = false;
let refreshTimer;
let launchingAssist = false;
const runQueue = $('#run-queue');
const stopQueue = $('#stop-queue');
const assistStatus = {
  starting: 'Opening an ICAI verification window in Microsoft Edge.',
  ready: 'Review the populated ICAI form in Edge. Complete the CAPTCHA, declaration and both OTP checks there. Selenium will submit the verification when ICAI enables it.',
  manual: 'Selenium could not confirm all fields. Check the ICAI window and complete any remaining fields manually.',
  submitting: 'ICAI enabled verification. Waiting for its response to the submitted batch.',
  'opening-results': 'ICAI confirmed verification. Opening the results.',
  'submission-review': 'Automatic verification paused. Check the ICAI window before continuing this batch.',
  exporting: 'Exporting the ICAI PDF for the matching results.',
  downloaded: 'The ICAI PDF was saved. Checking its UDINs and statuses before publishing.',
  published: 'ICAI results were published. UDINs omitted by ICAI were marked Not verified and can be submitted again.',
  'review-required': 'The ICAI PDF was saved in Downloads → ICAI UDIN Reports. Open Import ICAI results to review it.',
  'export-manual': 'Automatic PDF export could not be confirmed. Use the PDF export in the ICAI results window.',
  'waiting-next': 'Waiting for the configured batch interval. The next ICAI window will open automatically.',
  'queue-finished': 'All pending batches have been processed.',
  'queue-paused': 'Automatic batches are paused. Use Run pending batches to resume.',
  closed: 'The assisted ICAI window is closed. You can import or record your results below.',
  failed: 'Selenium could not open the ICAI workflow. Use Prepare manual batch to continue.',
};
const formData = form => Object.fromEntries(new FormData(form));
const errorBox = $('#global-error');
const successBox = $('#global-message');
const openPortal = $('#open-portal');
const workflow = setupWorkflow(showError, text => message(successBox, text), () => refresh());
function portal(address) {
  openPortal.hidden = !address;
  if (address) openPortal.href = address;
}
function showError(error) {
  message(errorBox, error.message);
  if (error.status === 401 && !$('#dashboard').hidden) void session();
}
async function action(path, data, success, button) {
  if (button) button.disabled = true;
  message(errorBox, '');
  message(successBox, '');
  try {
    await api('/api/admin/' + path, data);
    message(successBox, success);
    if (['logout','restore','setup','login','reset-password','recovery-pin'].includes(path)) await session();
    else await refresh();
    return true;
  } catch (error) { showError(error); return false; }
  finally { if (button) button.disabled = false; }
}
async function session() {
  try {
    const data = await (await api('/api/admin/session')).json();
    demo = data.demo;
    setup = !data.configured;
    portal(data.portal);
    $('#demo-banner').hidden = !demo;
    $('#icai-link').hidden = demo;
    $('#start-batch').textContent = demo ? 'Process sample batch' : 'Prepare manual batch';
    runQueue.hidden = demo;
    stopQueue.hidden = true;
    message($('#assist-status'), '');
    $('#auth').hidden = data.signedIn;
    $('#password-recovery').hidden = !data.recoveryEnabled;
    $('#password-recovery').open = false;
    $('#recovery-pin-status').textContent = data.recoveryEnabled ? 'A recovery PIN is set. Save a new PIN here to replace it.' : 'Set a four-digit PIN to enable password recovery on this computer.';
    $('#dashboard').hidden = !data.signedIn;
    $('#sign-out').hidden = !data.signedIn;
    $('#page-title').textContent = data.signedIn ? 'Verification dashboard' : setup ? 'Administrator setup' : 'Administrator sign-in';
    $('#setup-fields').hidden = !setup;
    if (demo && setup) {
      $('#name').value ||= 'Sample Administrator';
      $('#mobile').value ||= '9000000000';
      $('#email').value ||= 'sample@example.com';
    }
    $('#password').autocomplete = setup ? 'new-password' : 'current-password';
    $('#password').minLength = setup ? 14 : 0;
    $('#sign-in-button').textContent = setup ? 'Create administrator account' : 'Sign in';
    activeKey = '';
    search = '';
    editingProfile = false;
    clearTimeout(refreshTimer);
    if (data.signedIn) {
      await refresh(true);
      void workflow.members();
    }
  } catch (error) { showError(error); }
}
async function refresh(periodic = false) {
  if (periodic) clearTimeout(refreshTimer);
  if ($('#dashboard').hidden || dashboardBusy) {
    if (periodic && !$('#dashboard').hidden) refreshTimer = setTimeout(() => refresh(true), 5000);
    return;
  }
  dashboardBusy = true;
  try {
    const data = await (await api('/api/admin/dashboard?q=' + encodeURIComponent(search))).json();
    if (!demo) renderAssist(await (await api('/api/admin/icai-assist')).json());
    portal(data.portal);
    const counts = data.counts;
    const finished = ['verified','cached','revoked','not_found','not_verified','failed'].reduce((sum, key) => sum + (counts[key] || 0), 0);
    const metrics = [
      ['Requests received', data.relay.summary?.received ?? data.requests], ['Pending items', counts.pending || 0],
      ['Completed items', finished], ['Previously verified', counts.cached || 0],
      ['Invalid submissions', data.relay.summary?.invalid ?? '—'], ['Not found', counts.not_found || 0],
      ['Revoked', counts.revoked || 0], ['Not verified', counts.not_verified || 0], ['Failed', counts.failed || 0],
    ];
    $('#metrics').replaceChildren(...metrics.map(([label,count]) => {
      const item = el('div', '', 'metric'); item.append(el('strong', count), el('span', label)); return item;
    }));
    $('#schedule').textContent = `${data.pendingJobs} unique UDINs waiting · ` + (data.active.length
      ? 'Next batch opens after the current batch finishes and its interval is reached.' : 'Next batch ' + (data.nextAt ? date(data.nextAt) : 'when work arrives'));
    $('#connection-status').dataset.state = data.relay.online ? 'online' : 'offline';
    $('#connection-status').textContent = data.relay.online ? 'Portal connected' : 'Portal disconnected';
    $('#health').textContent = 'Local database available. ' +
      (data.relay.lastContact ? 'Last connection ' + date(data.relay.lastContact) + '.' : 'No successful portal connection yet.');
    $('#verification-status').textContent = demo
      ? 'Sample results are generated in this console.'
      : data.active.length ? 'Administrator action required. Open ICAI, submit this batch and enter the CAPTCHA there.'
        : 'Waiting for a verification batch.';
    $('#otp-status').textContent = demo ? '' : 'Mobile and email codes must be entered directly on ICAI.';
    $('#profile-summary').textContent = demo ? '' :
      `Signed-in administrator: ${data.profile.username}\nICAI verifier: ${data.profile.name}\n+91 ${data.profile.mobile} · ${data.profile.email}`;
    $('#backup-time').textContent = data.latestBack ? 'Last encrypted backup ' + date(data.latestBack) : 'No encrypted backup recorded yet.';
    const selected = $('#backup-select').value;
    $('#backup-select').replaceChildren(...data.backups.map(name => {
      const option = el('option', name.replace('.aai-backup', ' UTC'));
      option.value = name;
      return option;
    }));
    if (data.backups.includes(selected)) $('#backup-select').value = selected;
    if (!editingProfile) for (const [name, value] of Object.entries({ ...data.profile, interval: data.interval, days: data.days })) {
      $('#settings').elements.namedItem(name).value = value;
    }
    $('#audit-rows').replaceChildren(...data.audit.map(row => {
      const tr = el('tr'); tr.append(el('td', date(row.time)), el('td', row.event), el('td', row.subject)); return tr;
    }));
    const key = JSON.stringify([data.active, data.profile]);
    if (key !== activeKey || !$('#batch').children.length) renderBatch(data.active);
    if (key !== activeKey) void workflow.batch(demo);
    activeKey = key;
  } catch (error) { showError(error); }
  finally {
    dashboardBusy = false;
    if (periodic && !$('#dashboard').hidden) refreshTimer = setTimeout(() => refresh(true), 5000);
  }
}
function renderBatch(jobs) {
  if (!jobs.length) return $('#batch').replaceChildren(el('p', 'No active batch.', 'muted'));
  const existing = new Map([...$('#batch').querySelectorAll('[data-udin]')].map(node => [node.dataset.udin, node]));
  const forms = jobs.map(({ udin }) => {
    if (existing.has(udin)) return existing.get(udin);
    const details = el('details');
    details.dataset.udin = udin;
    details.append(el('summary', udin + ' · Record lookup outcome'));
    const form = el('form');
    const outcome = el('select');
    outcome.name = 'outcome';
    for (const status of ['verified','revoked','not_found','not_verified','failed']) {
      const option = el('option', LABELS[status]); option.value = status; outcome.append(option);
    }
    function field(title, name, max, area = false) {
      const label = el('label', title);
      const input = el(area ? 'textarea' : 'input');
      input.name = name; input.maxLength = max;
      if (area) input.rows = 2;
      label.append(input);
      return label;
    }
    const outcomeLabel = el('label', 'ICAI outcome'); outcomeLabel.append(outcome);
    const attestation = el('label', '', 'inline-check');
    const check = el('input'); check.type = 'checkbox'; check.name = 'attested';
    attestation.append(check, el('span', 'I checked this UDIN on the official ICAI portal and confirm this outcome.'));
    const buttons = el('div', '', 'actions');
    const save = el('button', 'Save outcome', 'primary');
    const retry = el('button', 'Return to queue', 'secondary');
    retry.type = 'button';
    retry.onclick = () => action('retry', { udin }, 'UDIN returned to the queue.', retry);
    buttons.append(save,retry);
    const note = el('p', 'Enter only particulars visible on ICAI. Exclude passwords, verification codes and unrelated personal information.', 'muted small');
    form.append(outcomeLabel, field('Auditor name','auditor',120), field('Membership number','membership',6),
      field('Document particulars','document',500,true), field('Financial particulars shown','financial',1500,true),
      field('Visible evidence or ICAI reference','evidence',2400,true), note, attestation, buttons);
    form.onsubmit = event => {
      event.preventDefault();
      void action('finish', { ...formData(form), udin, attested: check.checked }, 'Verification outcome saved.', save);
    };
    details.append(form);
    return details;
  });
  const copy = el('button', 'Copy batch UDINs', 'secondary compact');
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(jobs.map(job => job.udin).join('\n'));
      message(successBox, 'Batch UDINs copied.');
    } catch { message(errorBox, 'Select and copy the UDINs shown below.'); }
  };
  $('#batch').replaceChildren(copy, ...forms);
}

$('#sign-in').onsubmit = event => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = formData(form);
  void action(setup ? 'setup' : 'login', { ...data, interval: 10, days: 90 }, '', $('#sign-in-button'))
    .then(ok => { if (ok) form.reset(); });
};
for (const [selector, path, success] of [
  ['#set-recovery-pin', 'recovery-pin', 'Administrator recovery PIN saved.'],
  ['#reset-admin-password', 'reset-password', 'Administrator password reset. Sign in with your new password.'],
]) {
  $(selector).onsubmit = async event => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = formData(form);
    if (await action(path, data, success, event.submitter)) {
      form.reset();
      if (path === 'reset-password') {
        $('#username').value = data.username;
        $('#password').value = '';
        $('#password').focus();
      }
    }
  };
}
$('#sign-out').onclick = () => action('logout', {}, '', $('#sign-out'));
function renderAssist({ stage, running, continuous }) {
  runQueue.disabled = launchingAssist || running || continuous;
  stopQueue.hidden = !continuous;
  stopQueue.disabled = launchingAssist;
  stopQueue.textContent = running ? 'Stop after this batch' : 'Stop automatic batches';
  const box = $('#assist-status');
  const status = assistStatus[stage] ?? '';
  if (box.textContent !== status) message(box, status);
}
async function updateAssist(data) {
  const runWasDisabled = runQueue.disabled;
  launchingAssist = true;
  runQueue.disabled = true;
  stopQueue.disabled = true;
  message(errorBox, '');
  message(successBox, '');
  let state;
  try {
    state = await (await api('/api/admin/icai-assist', data)).json();
  } catch (error) {
    showError(error);
  } finally {
    launchingAssist = false;
    if (state) renderAssist(state);
    else {
      runQueue.disabled = runWasDisabled;
      stopQueue.disabled = false;
    }
  }
  void refresh();
}
runQueue.onclick = () => updateAssist({ continuous: true });
stopQueue.onclick = () => updateAssist({ stop: true });
$('#start-batch').onclick = async () => {
  const button = $('#start-batch');
  const tab = demo ? null : window.open('about:blank', '_blank');
  if (tab) tab.opener = null;
  let navigated = false;
  button.disabled = true;
  try {
    message(errorBox, '');
    message(successBox, '');
    const batch = await (await api('/api/admin/batch', {})).json();
    await refresh();
    if (demo) {
      message(successBox, 'Sample batch processed.');
      return;
    }
    if (!batch.udins.length) {
      message(successBox, 'There are no pending UDINs to verify.');
      return;
    }
    if (tab && !tab.closed) {
      tab.location.replace($('#icai-link').href);
      navigated = true;
    }
    message(successBox, navigated
      ? 'Batch prepared and ICAI opened. Use the administrator details shown below.'
      : 'Batch prepared. Click Open Verify UDIN on ICAI if your browser blocked the new tab.');
    if (batch.udins.length > 1) {
      await download('/api/admin/batch-workbook?id=' + encodeURIComponent(batch.id), 'udin-batch-' + batch.id + '.xlsx');
    }
  } catch (error) {
    showError(error);
  } finally {
    if (tab && !navigated && !tab.closed) tab.close();
    button.disabled = false;
  }
};
$('#backup').onclick = () => action('backup', {}, 'Encrypted backup created.', $('#backup'));
$('#maintain').onclick = () => action('maintenance', {}, 'Database check completed.', $('#maintain'));
$('#settings').oninput = () => { editingProfile = true; };
for (const [selector,path,success] of [
  ['#settings','settings','Settings saved.'],
  ['#force-form','retry','Re-verification queued.'],
  ['#restore-form','restore','Backup restored. Sign in again.'],
]) {
  $(selector).onsubmit = async event => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = formData(form);
    if (selector === '#force-form') { data.force = true; data.udin = data.udin.trim().toUpperCase(); }
    if (await action(path, data, success, event.submitter)) {
      if (selector !== '#settings') form.reset();
      editingProfile = false;
    }
  };
}
$('#audit-form').onsubmit = event => {
  event.preventDefault();
  search = $('#audit-query').value.trim();
  void refresh();
};
$('#activity-report').onsubmit = event => {
  event.preventDefault();
  const format = event.submitter.value;
  void download('/api/admin/report?days=' + $('#period').value + '&format=' + format, 'verification-activity.' + format).catch(showError);
};
void session();
