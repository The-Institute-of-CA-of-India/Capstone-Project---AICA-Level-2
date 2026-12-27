// Starting compliance calendar, April 2026 to May 2027, compiled on 22 December 2026 from secondary
// websites (not official notifications). The firm maintains it under Masters > Compliance calendar.
const SRC = {
  tds: 'https://skagandassociates.com/resources/tds-guide-rates-due-dates/',
  adv: 'https://www.caclubindia.com/articles/advance-tax-payment-dates-for-fy-202627-3rd-instalment-deadline-and-interest-rules-56909.asp',
  itr: 'https://taxguru.in/income-tax/itr-filing-due-dates-fy-2025-26-ay-2026-27.html',
  audit: 'https://taxupdate.in/income-tax/981/tax-audit-due-date-extended-21-october-2026-cbdt-circular-07-2026/',
  gst: 'https://onefinops.com/blog/gst-due-dates-2026-27',
  pf: 'https://hrengage.ai/blog/statutory-compliance-calendar-2026-27',
  roc: 'https://compdesk.in/blogs/roc-filing-due-date-extension-fy-2025-26',
};
const WEB = 'Website source', UNSURE = 'Not verified';

export function seedCompliance(db) {
  const add = (date, law, name, applies_to, source, note = null, checked = source ? WEB : UNSURE) =>
    db.insert('compliance', { date, law, name, applies_to, checked, note, source: source || null });
  const ym = (i) => { const y = 2026 + Math.floor((3 + i) / 12), m = ((3 + i) % 12) + 1; return { y, m, p: `${y}-${String(m).padStart(2, '0')}` }; };
  const label = (i) => new Date(Date.UTC(ym(i).y, ym(i).m - 1, 1)).toLocaleDateString('en-IN', { month: 'short', year: 'numeric', timeZone: 'UTC' });

  // Monthly items: the date falls in the month after the period (i - 1).
  for (let i = 0; i < 14; i++) {
    const { p } = ym(i), of = label(i - 1);
    add(i === 0 || i === 12 ? `${p}-30` : `${p}-07`, 'TDS', `TDS deposit – ${of}`, 'All deductors', SRC.tds, i === 0 || i === 12 ? 'March deductions have until 30 April.' : null);
    add(`${p}-07`, 'TCS', `TCS deposit – ${of}`, 'All collectors', SRC.tds);
    add(`${p}-10`, 'GST', `GSTR-7 and GSTR-8 – ${of}`, 'GST TDS deductors and e-commerce operators', null);
    add(`${p}-11`, 'GST', `GSTR-1 – ${of}`, 'Monthly filers', SRC.gst);
    add(`${p}-15`, 'PF', `PF contribution and ECR – ${of}`, 'Covered employers', SRC.pf);
    add(`${p}-15`, 'ESI', `ESI contribution – ${of}`, 'Covered employers', SRC.pf);
    add(`${p}-20`, 'GST', `GSTR-3B – ${of}`, 'Monthly filers', SRC.gst);
    const month = ym(i).m;
    if ([4, 7, 10, 1].includes(month)) {
      add(`${p}-13`, 'GST', 'GSTR-1 (QRMP) – last quarter', 'Quarterly filers', SRC.gst);
      add(`${p}-18`, 'GST', 'CMP-08 – last quarter', 'Composition taxpayers', SRC.gst);
      add(`${p}-22`, 'GST', 'GSTR-3B (QRMP) – last quarter', 'Quarterly filers in TN, Karnataka and other group A states', SRC.gst);
      add(`${p}-24`, 'GST', 'GSTR-3B (QRMP) – last quarter', 'Quarterly filers in group B states', SRC.gst);
    } else add(`${p}-25`, 'GST', `PMT-06 monthly tax – ${of}`, 'QRMP taxpayers', SRC.gst);
  }

  const statements = [['2026-07-31', 'Q1'], ['2026-10-31', 'Q2'], ['2027-01-31', 'Q3'], ['2027-05-31', 'Q4']];
  for (const [date, q] of statements) {
    add(date, 'TDS', `TDS statement ${q} FY 2026-27 (Forms 138 / 140 / 144)`, 'All deductors', SRC.tds);
    add(date, 'TCS', `TCS statement ${q} FY 2026-27 (Form 143)`, 'All collectors', SRC.tds, 'One source gave the 15th instead. Confirm.');
  }
  for (const date of ['2026-08-15', '2026-11-15', '2027-02-15', '2027-06-15']) {
    add(date, 'TDS', 'TDS certificate, non-salary (Form 131)', 'All deductors', SRC.tds);
    add(date, 'TCS', 'TCS certificate (Form 133)', 'All collectors', SRC.tds);
  }
  add('2026-05-31', 'TDS', 'TDS statement Q4 FY 2025-26', 'All deductors', SRC.tds);
  add('2027-06-15', 'TDS', 'Salary TDS certificate (Form 130)', 'Employers', SRC.tds);

  for (const [date, share] of [['2026-06-15', '15%'], ['2026-09-15', '45%'], ['2026-12-15', '75%'], ['2027-03-15', '100%']])
    add(date, 'Income Tax', `Advance tax – ${share} cumulative`, 'Liability above ₹10,000', SRC.adv);
  add('2026-07-31', 'Income Tax', 'ITR for AY 2026-27 (ITR-1 / ITR-2)', 'Individuals without business income', SRC.itr);
  add('2026-08-31', 'Income Tax', 'ITR for AY 2026-27 (business, no audit)', 'Non-audit business and profession', SRC.itr);
  add('2026-10-21', 'Income Tax', 'Tax audit report AY 2026-27', 'Audit cases', SRC.audit, 'Reported as extended from 30 September by CBDT Circular 07/2026. Check it covers the assessee.');
  add('2026-11-21', 'Income Tax', 'ITR for AY 2026-27 (audit cases)', 'Audit cases', SRC.audit, 'Reported as extended from 31 October by CBDT Circular 07/2026. Check it covers the assessee.');
  add('2026-11-30', 'Income Tax', 'ITR for AY 2026-27 (transfer pricing cases)', 'Transfer pricing cases', SRC.itr);
  add('2026-12-31', 'Income Tax', 'Belated return AY 2026-27', 'Returns not filed in time', SRC.itr);

  add('2026-06-30', 'GST', 'GSTR-4 annual return FY 2025-26', 'Composition taxpayers', null);
  add('2026-12-31', 'GST', 'GSTR-9 / 9C for FY 2025-26', 'Registered persons above the threshold', SRC.gst);

  add('2026-04-30', 'ROC / MCA', 'MSME-1 half-yearly return', 'Companies with MSME dues', null);
  add('2026-05-30', 'ROC / MCA', 'LLP Form 11', 'LLPs', null);
  add('2026-06-30', 'ROC / MCA', 'DPT-3 return of deposits', 'Companies', null);
  add('2026-06-30', 'ROC / MCA', 'DIR-3 KYC (where due this year)', 'Directors', null, 'The frequency of this filing has changed. Confirm before relying on it.');
  add('2026-10-30', 'ROC / MCA', 'LLP Form 8', 'LLPs', null);
  add('2026-10-31', 'ROC / MCA', 'MSME-1 half-yearly return', 'Companies with MSME dues', null);
  add('2026-12-31', 'ROC / MCA', 'AOC-4 for FY 2025-26 without additional fee', 'Companies', SRC.roc, 'Reported relaxation under MCA General Circular 05/2026; statutory date was 30 October. Sources disagree, confirm on the MCA portal.');
  add('2027-01-31', 'ROC / MCA', 'MGT-7 / 7A for FY 2025-26 without additional fee', 'Companies', SRC.roc, 'Reported relaxation under MCA General Circular 05/2026; statutory date was 29 November. Sources disagree, confirm on the MCA portal.');
}
