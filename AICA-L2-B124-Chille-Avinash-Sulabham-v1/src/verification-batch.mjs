import { ensure, hash, OUTCOMES, transaction, UDIN } from './common.mjs';

const statuses = new Map([
  ['valid', 'verified'], ['verified', 'verified'], ['active', 'verified'],
  ['revoked', 'revoked'], ['cancelled', 'revoked'],
  ['not found', 'not_found'], ['no record found', 'not_found'],
  ['failed', 'failed'], ['verification failed', 'failed'],
]);
const officialPortal = 'https://udin.icai.org/ICAI/verifyUDIN';
const detail = (block, label, limit) => {
  const match = block.match(new RegExp(`(?:^|\\n)[ \\t]*(?:${label})[ \\t]*:[ \\t]*([^\\n]+)`, 'i'));
  return match?.[1].trim().slice(0, limit) ?? '';
};
const tableHeader = /(?:^|\n)[ \t]*Particulars[ \t]+Figures[ \t]*\/[ \t]*Values[ \t]+Denomination[ \t]+Converted[ \t]+Value[ \t]*\n/i;
const tableEnd = /\n[ \t]*(?:Verification Date\/Time|Created Date\/Time|Document Description|Status|MRN\/Name)\s*:/i;

function precedingFinancialTable(pagePrefix) {
  const header = tableHeader.exec(pagePrefix);
  if (!header) return '';
  return pagePrefix.slice(header.index + header[0].length).split(tableEnd, 1)[0].trim().slice(0, 1500);
}

export function currentBatch(engine) {
  const jobs = engine.active();
  const udins = jobs.map(job => job.udin);
  const { username, name, mobile, email } = engine.profile();
  // This profile belongs to the verifier at the owner console, independently of who submitted the UDIN.
  const verifier = { category: 'Others', name, countryCode: '+91', mobile, email };
  return {
    id: hash(JSON.stringify([jobs, username, verifier])).slice(0, 16),
    udins, mode: udins.length === 1 ? 'Single Verify' : 'Bulk Verify',
    administrator: username, verifier, url: officialPortal,
  };
}

function checkedBatch(engine, id) {
  const batch = currentBatch(engine);
  ensure(batch.udins.length && batch.id === id, 409, 'The active batch or verifier details changed. Prepare it again.');
  return batch;
}

export function reviewExtract(engine, id, text) {
  ensure(!engine.demo, 403, 'Official result import is available only in live mode.');
  ensure(typeof text === 'string' && text.length > 0 && text.length <= 50_000, 400, 'Enter up to 50,000 characters of extracted result text.');
  const batch = checkedBatch(engine, id);
  const flat = text.replace(/\r\n?/g, '\n');
  const byUdin = new Map();
  const unexpected = new Set();
  for (const page of flat.split('\f')) {
    const identifiers = [...page.matchAll(/\b[0-9]{8}[A-Z]{6}[0-9]{4}\b/gi)];
    for (const [index, match] of identifiers.entries()) {
      const udin = match[0].toUpperCase();
      if (!batch.udins.includes(udin)) unexpected.add(udin);
      const block = page.slice(match.index + match[0].length, identifiers[index + 1]?.index ?? page.length);
      // A leading table is attributable only when this page contains exactly one UDIN.
      const preceding = identifiers.length === 1 ? precedingFinancialTable(page.slice(0, match.index)) : '';
      const candidates = byUdin.get(udin) ?? [];
      candidates.push({ block: block.slice(0, 2400), preceding });
      byUdin.set(udin, candidates);
    }
  }
  const rows = batch.udins.map(udin => {
    const blocks = byUdin.get(udin);
    if (blocks?.length !== 1) return { udin, outcome: '', matched: false, reason: blocks ? 'Repeated identifier in the file' : 'UDIN missing from the text' };
    const { block, preceding } = blocks[0];
    const explicit = [...block.matchAll(/(?:^|\n)\s*(?:Verification\s+Status|UDIN\s+Status|Status)(?:\s*[:\-]\s*|\s+)(valid|verified|active|revoked|cancelled|not found|no record found|failed|verification failed)(?=\s*(?:\n|$))/gi)];
    const outcome = explicit.length === 1 ? statuses.get(explicit[0][1].toLowerCase()) : '';
    const member = detail(block, 'MRN/Name', 140).match(/^([0-9]{6})\s*\/\s*(.+)$/);
    const membership = member?.[1] ?? detail(block, 'Membership number|Membership no\\.?', 20);
    const figures = block.match(/(?:^|\n)[ \t]*Particulars[ \t]*:[ \t\n]*Figures[ \t]*\/[ \t]*Values[ \t]*:?[ \t]*([\s\S]*?)(?=\n[ \t]*(?:Document Description|Status)\s*:|$)/i);
    return { udin, outcome, matched: Boolean(outcome), reason: outcome ? '' : 'No single explicit result in the text',
      excerpt: block.trim().slice(0, 600), auditor: member?.[2].slice(0, 120) ?? detail(block, 'Name of Member|Auditor name', 120),
      membership: /^[0-9]{6}$/.test(membership) ? membership : '',
      document: detail(block, 'Document type|Document description', 500),
      financial: preceding || figures?.[1].trim().slice(0, 1500) || detail(block, 'Financial particulars|Financial figures', 1500) };
  });
  return { batchId: batch.id, rows, unexpected: [...unexpected] };
}

export function publishOfficialReport(engine, batchId, text, returnedUdins) {
  const review = reviewExtract(engine, batchId, text);
  const expected = returnedUdins ?? review.rows.map(row => row.udin);
  ensure(Array.isArray(expected) && expected.length > 0 &&
    expected.every(udin => review.rows.some(row => row.udin === udin)) && new Set(expected).size === expected.length,
  409, 'The ICAI result list does not match the active batch.');
  const returned = new Set(expected);
  const identifiers = [...text.matchAll(/^\s*UDIN:\s*([0-9]{8}[A-Z]{6}[0-9]{4})\s*$/gim)].map(match => match[1].toUpperCase());
  const statusLines = [...text.matchAll(/^\s*Status:/gim)];
  ensure(review.unexpected.length === 0 &&
    identifiers.length === returned.size && new Set(identifiers).size === returned.size &&
    statusLines.length === returned.size &&
    review.rows.every(row => returned.has(row.udin) ? row.matched && identifiers.includes(row.udin) : !row.matched),
  409, 'The ICAI report needs review before it can be published.');
  const single = review.rows.length === 1;
  const source = single ? 'ICAI Document Details, automatically matched' : 'ICAI bulk verification PDF, automatically matched';
  const evidence = single
    ? 'Status matched to the UDIN on ICAI Document Details. A PDF copy was saved.'
    : 'Status matched to the UDIN in the ICAI bulk verification PDF.';
  transaction(engine.db, () => {
    for (const row of review.rows) {
      if (!returned.has(row.udin) || row.outcome === 'failed') {
        engine.finish(row.udin, {
          outcome: 'not_verified', attested: true,
          evidence: returned.has(row.udin) ? 'ICAI reported an unsuccessful verification.' : 'ICAI returned no result for this UDIN in the batch.',
        }, action => action(), 'ICAI verification attempt');
      } else {
        engine.finish(row.udin, { ...row, attested: true, evidence }, action => action(), source);
      }
    }
  });
  return returned.size;
}

export function publishReview(engine, input) {
  ensure(!engine.demo && input.attested === true, 400, 'Confirm that you checked the reviewed outcomes against ICAI.');
  const batch = checkedBatch(engine, input.batchId);
  const rows = input.rows;
  ensure(Array.isArray(rows) && rows.length >= 1 && rows.length <= batch.udins.length, 400, 'Select at least one reviewed result.');
  const chosen = new Set();
  transaction(engine.db, () => {
    for (const row of rows) {
      ensure(UDIN.test(row?.udin) && batch.udins.includes(row.udin) && !chosen.has(row.udin) && OUTCOMES.includes(row.outcome),
        400, 'Every selected result must match a distinct UDIN in this batch.');
      chosen.add(row.udin);
      engine.finish(row.udin, { ...row, attested: true }, action => action(), 'ICAI result import, confirmed by administrator');
    }
  });
}
