import { $, api, download, el, LABELS, message } from '/ui.js';

const get = async route => (await api('/api/admin/' + route)).json();
const post = async (route, data) => (await api('/api/admin/' + route, data)).json();

async function readPdf(file) {
  if (file.size > 10 * 1024 * 1024) throw new Error('Choose a PDF no larger than 10 MB.');
  const pdf = await import('/pdf-engine.mjs');
  pdf.GlobalWorkerOptions.workerSrc = '/pdf-worker.mjs';
  const task = pdf.getDocument({
    data: new Uint8Array(await file.arrayBuffer()), isEvalSupported: false, useWasm: false,
  });
  try {
    const document = await task.promise;
    if (document.numPages > 25) throw new Error('Use an ICAI result PDF of at most 25 pages.');
    const pages = [];
    for (let pageNumber = 1; pageNumber <= document.numPages; pageNumber++) {
      const page = await document.getPage(pageNumber);
      const content = await page.getTextContent();
      pages.push(content.items.map(part => part.str + (part.hasEOL ? '\n' : ' ')).join(''));
      page.cleanup();
    }
    const result = pages.join('\n\f\n').trim();
    if (!result || result.length > 50_000) throw new Error('The PDF has no usable text or exceeds the import limit. Paste the result text or enter outcomes manually.');
    return result;
  } finally { await task.destroy(); }
}

export function setupWorkflow(showError, success, refresh) {
  let active;
  let reviewed;
  function resetReview() {
    reviewed = undefined;
    $('#publish-result').reset();
    $('#publish-result').hidden = true;
    $('#review-rows').replaceChildren();
    $('#result-pdf').value = '';
    $('#result-text').value = '';
    $('#import-note').textContent = '';
  }
  async function members() {
    $('#refresh-members').disabled = true;
    try {
      const people = await get('members');
      $('#members-note').textContent = people.length ? '' : 'No account requests yet.';
      $('#members').replaceChildren(...people.map(person => {
        const card = el('article', '', 'result');
        const title = el('div', '', 'section-top');
        const badge = el('span', { pending: 'Pending approval', active: 'Approved', disabled: 'Disabled' }[person.status], 'badge ' + (person.status === 'active' ? 'verified' : 'pending'));
        title.append(el('h3', person.name + ' · ' + person.username), badge);
        card.append(title);
        if (person.email || person.mobile) card.append(el('p', [person.email, person.mobile].filter(Boolean).join(' · '), 'muted'));
        const form = el('form');
        const label = el('label', 'Assign a four-digit request PIN');
        const input = el('input');
        Object.assign(input, { type: 'password', inputMode: 'numeric', pattern: '[0-9]{4}', maxLength: 4, required: true });
        input.autocomplete = 'off';
        label.append(input);
        const actions = el('div', '', 'actions');
        const allow = el('button', person.status === 'active' ? 'Replace request PIN' : 'Approve user', 'primary compact');
        form.onsubmit = async event => {
          event.preventDefault();
          allow.disabled = true;
          try {
            await post('member-approve', { id: person.id, pin: input.value });
            success('Account approved and request PIN saved. Share the code privately with this user.');
            await members();
          } catch (error) { showError(error); }
          finally { allow.disabled = false; }
        };
        actions.append(allow);
        if (person.status !== 'disabled') {
          const disable = el('button', 'Disable user', 'secondary compact');
          disable.type = 'button';
          disable.onclick = async () => {
            if (!confirm('Disable access for ' + person.username + '?')) return;
            disable.disabled = true;
            try { await post('member-disable', { id: person.id }); success('Account disabled.'); await members(); }
            catch (error) { showError(error); }
            finally { disable.disabled = false; }
          };
          actions.append(disable);
        }
        form.append(label, actions);
        card.append(form);
        return card;
      }));
    } catch (error) { showError(error); }
    finally { $('#refresh-members').disabled = false; }
  }
  async function batch(demo) {
    if (demo) return;
    try {
      const next = await get('batch-current');
      if (active?.id !== next.id) resetReview();
      active = next;
      $('#batch-workflow').hidden = !active.udins.length;
      $('#download-batch').hidden = active.udins.length < 2;
      if (!active.udins.length) return;
      $('#batch-summary').textContent =
        `${active.mode} · ${active.udins.length} UDIN(s) · Administrator: ${active.administrator}`;
      const { category, name, countryCode, mobile, email } = active.verifier;
      const fields = [
        ['Verifier category', category],
        ['Name of verifier', name],
        [`Mobile (enter after ${countryCode})`, mobile],
        ['Email address', email],
      ];
      if (active.udins.length === 1) fields.push(['UDIN', active.udins[0]]);
      $('#verifier-fields').replaceChildren(...fields.map(([label, value]) => {
        const row = el('div', '', 'result section-top');
        const text = el('div');
        text.append(el('strong', label), el('p', value, 'muted'));
        const copy = el('button', 'Copy', 'secondary compact');
        copy.type = 'button';
        copy.setAttribute('aria-label', 'Copy ' + label);
        copy.onclick = async () => {
          try { await navigator.clipboard.writeText(value); success(label + ' copied.'); }
          catch { showError(new Error('Select and copy the visible verifier detail.')); }
        };
        row.append(text, copy);
        return row;
      }));
    } catch (error) { showError(error); }
  }
  $('#refresh-members').onclick = members;
  $('#download-batch').onclick = () => download('/api/admin/batch-workbook?id=' + active.id, 'udin-batch-' + active.id + '.xlsx').catch(showError);
  $('#result-pdf').onchange = async event => {
    const file = event.target.files[0];
    if (!file) return;
    $('#review-result').disabled = true;
    $('#import-note').textContent = 'Reading PDF on this laptop…';
    try {
      $('#result-text').value = await readPdf(file);
      await review();
    } catch (error) { $('#import-note').textContent = error.message || 'Could not read this PDF. Paste the result text to continue.'; }
    finally { $('#review-result').disabled = false; }
  };
  async function review() {
    $('#publish-result').hidden = true;
    $('#publish-result').reset();
    const result = await post('batch-review', { batchId: active.id, text: $('#result-text').value });
    reviewed = result;
    const matched = result.rows.filter(row => row.matched).length;
    $('#import-note').textContent = `${matched} of ${result.rows.length} outcomes matched. ` +
      (result.unexpected.length ? 'This file contains UDINs outside the batch. Use the correct ICAI result file.' : 'Compare each selected row with ICAI before publishing.');
    $('#review-rows').replaceChildren(...result.rows.map(row => {
      const card = el('div', '', 'result');
      const label = el('label', '', 'inline-check');
      const input = el('input');
      Object.assign(input, { type: 'checkbox', name: 'result', value: row.udin, disabled: !row.matched });
      label.append(input, el('span', row.udin + ' · ' + (LABELS[row.outcome] ?? row.reason)));
      card.append(label);
      if (row.excerpt) card.append(el('p', row.excerpt, 'muted small pre'));
      if (row.matched) {
        const fields = [row.auditor, row.membership, row.document, row.financial].filter(Boolean);
        if (fields.length) card.append(el('p', 'Extracted report fields: ' + fields.join(' · '), 'small'));
      }
      return card;
    }));
    $('#publish-result').hidden = !matched || Boolean(result.unexpected.length);
  }
  $('#review-result').onclick = () => review().catch(error => { $('#import-note').textContent = error.message; });
  $('#publish-result').onsubmit = async event => {
    event.preventDefault();
    const selected = new Set(new FormData(event.currentTarget).getAll('result'));
    const rows = reviewed.rows.filter(row => selected.has(row.udin)).map(({ udin, outcome, auditor, membership, document, financial }) => ({
      udin, outcome, auditor, membership, document, financial,
      evidence: 'ICAI result PDF or extracted text matched to the UDIN and confirmed by the administrator.',
    }));
    event.submitter.disabled = true;
    try {
      await post('batch-publish', { batchId: reviewed.batchId, rows, attested: true });
      resetReview();
      success('Reviewed outcomes published.');
      await refresh();
    } catch (error) { showError(error); }
    finally { event.submitter.disabled = false; }
  };
  return { members, batch };
}
