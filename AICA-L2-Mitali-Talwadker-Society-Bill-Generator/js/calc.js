/* Society Bill Generator - billing rules, formatting and sample data.
   All amounts are in Indian Rupees and rounded to whole rupees, like the society's bills. */
(function () {
  const SBG = (window.SBG = window.SBG || {});

  /* ---------- Formatting helpers ---------- */
  SBG.round = (n) => Math.round(Number(n) || 0);
  SBG.num = (n) => Number(n) || 0;
  SBG.fmt = (n) =>
    (Number(n) || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  SBG.rs = (n) => '₹ ' + SBG.fmt(n);

  // Dates are kept as "yyyy-mm-dd" strings (what <input type="date"> gives).
  SBG.utc = (s) => {
    if (!s) return null;
    const [y, m, d] = s.split('-').map(Number);
    return Date.UTC(y, m - 1, d);
  };
  SBG.dmy = (s) => {
    if (!s) return '';
    const [y, m, d] = s.split('-');
    return `${d}/${m}/${y}`;
  };
  // Reads a date from a CSV file. Excel may save 2025-09-15 as 15-09-2025 or 15/09/2025 (day first).
  // Returns yyyy-mm-dd, '' for blank, or null if it is not a valid date.
  SBG.csvDate = (v) => {
    const s = String(v == null ? '' : v).trim();
    if (!s) return '';
    let y, m, d;
    let x = /^(\d{4})[-\/.](\d{1,2})[-\/.](\d{1,2})$/.exec(s);
    if (x) [, y, m, d] = x;
    else {
      x = /^(\d{1,2})[-\/. ](\d{1,2}|[A-Za-z]{3,9})[-\/. ](\d{4}|\d{2})$/.exec(s);
      if (!x) return null;
      [, d, m, y] = x;
      if (/[A-Za-z]/.test(m)) m = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'].indexOf(m.slice(0, 3).toLowerCase()) + 1;
      if (y.length === 2) y = '20' + y;
    }
    [y, m, d] = [y, m, d].map(Number);
    const t = new Date(Date.UTC(y, m - 1, d));
    if (t.getUTCFullYear() !== y || t.getUTCMonth() !== m - 1 || t.getUTCDate() !== d) return null;
    return `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
  };
  // Reads an amount such as 12,000 or Rs 12,000. Blank means 0; null if it is not a number.
  SBG.csvNum = (v) => {
    const s = String(v == null ? '' : v).replace(/^\s*(rs\.?|₹)/i, '').replace(/[,\s]/g, '');
    if (s === '' || s === '-') return 0;
    return /^-?\d*\.?\d+$|^-?\d+\.$/.test(s) ? Number(s) : null;
  };
  SBG.daysBetween = (a, b) => Math.round((SBG.utc(b) - SBG.utc(a)) / 86400000);
  SBG.addYears = (s, n) => {
    if (!s) return s;
    const [y, m, d] = s.split('-');
    return `${Number(y) + n}-${m}-${d}`;
  };
  SBG.monthsInPeriod = (start, end) => {
    if (!start || !end) return 12;
    const [y1, m1] = start.split('-').map(Number);
    const [y2, m2] = end.split('-').map(Number);
    return Math.max(1, (y2 - y1) * 12 + (m2 - m1) + 1);
  };
  SBG.fyLabel = (start) => {
    const [y, m] = (start || '2025-04-01').split('-').map(Number);
    const fy = m >= 4 ? y : y - 1;
    return `${fy}-${String((fy + 1) % 100).padStart(2, '0')}`;
  };
  SBG.periodLabel = (months) =>
    months % 3 === 0 ? `${months / 3} Quarter${months === 3 ? '' : 's'}` : `${months} Months`;
  SBG.wing = (unit) => String(unit || '').split('/')[0].trim() || '-';

  /* ---------- Amount in words (Indian system: thousand, lakh, crore) ---------- */
  const ONES = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten',
    'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen'];
  const TENS = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety'];
  const two = (n) => (n < 20 ? ONES[n] : TENS[Math.floor(n / 10)] + (n % 10 ? ' ' + ONES[n % 10] : ''));
  const three = (n) => {
    const h = Math.floor(n / 100), r = n % 100;
    return [h ? ONES[h] + ' Hundred' : '', r ? two(r) : ''].filter(Boolean).join(' ');
  };
  function intWords(n) {
    if (n === 0) return '';
    const parts = [];
    const crore = Math.floor(n / 1e7); n %= 1e7;
    const lakh = Math.floor(n / 1e5); n %= 1e5;
    const thousand = Math.floor(n / 1000); n %= 1000;
    if (crore) parts.push(intWords(crore) + ' Crore');
    if (lakh) parts.push(two(lakh) + ' Lakh');
    if (thousand) parts.push(two(thousand) + ' Thousand');
    if (n) parts.push(three(n));
    return parts.join(' ');
  }
  SBG.inWords = (amount) => {
    const n = Math.round(Math.abs(Number(amount) || 0));
    return n === 0 ? 'Zero Rupees Only' : `${intWords(n)} Rupees Only`;
  };

  /* ---------- Default settings ---------- */
  SBG.defaultState = () => ({
    version: 1,
    society: {
      name: 'Sunrise Co-Operative Housing Society Ltd.',
      regNo: 'Regn. No HSG-(D)-000/Demo/2001',
      address: 'Demo Nagar, Panaji - Goa 403001',
      shortName: 'Sunrise Co-op Hsg. Society Ltd',
      chequeFavour: 'Sunrise Co-operative Housing Society Ltd.',
      bankDetails: 'DEMO BANK, Branch: DEMO NAGAR, AC# XXXXXXXX1234, IFSC Code: DEMO0001234',
      signatory: 'Chairperson / Secretary / Treasurer',
      discrepancyDays: 7,
    },
    period: {
      start: '2025-04-01',
      end: '2026-03-31',
      billDate: '2026-04-12',
      dueDate: '2026-07-11',
      prevDueDate: '2025-07-11',
    },
    rates: {
      service: 12000, // per flat per year
      maintRate: 0.5, // Maintenance Fund, per sq ft per year
      sinkRate: 0.5, // Sinking Fund, per sq ft per year
      garage: 2400, // per garage car slot per year
      openCar: 2400, // per open car slot per year
      twoWheeler: 1200, // per two-wheeler per year
      sublet: 6000, // per year when the flat is let out
      interest: 10, // % per annum, simple interest
    },
    ai: { model: 'gemini-flash-latest' },
    receiptSeq: {}, // last receipt number used in each financial year, so a number is never used twice
    flats: [],
  });

  SBG.newId = (prefix) => prefix + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);

  SBG.blankFlat = () => ({
    id: SBG.newId('f'),
    unit: '', member: '', email: '', mobile: '',
    area: 0, garage: 0, openCar: 0, twoWheeler: 0, sublet: false,
    balanceBF: 0,
    prevPayments: [], // instalments received against the PREVIOUS bill (used in this bill)
    receipts: [], // instalments received against THIS bill (move to prevPayments on carry forward)
    deposits: { overall: 0, maint: 0, parking: 0, other: 0 },
    useDeposit: { overall: false, maint: false, parking: false, other: false },
    otherItems: [], otherCredit: 0, otherCreditDesc: '', remarks: '',
  });

  // Fills in missing fields and converts the older single-payment format to instalments
  SBG.normalizeFlat = (o) => {
    const f = Object.assign(SBG.blankFlat(), o, {
      deposits: Object.assign({ overall: 0, maint: 0, parking: 0, other: 0 }, o.deposits),
      useDeposit: Object.assign({ overall: false, maint: false, parking: false, other: false }, o.useDeposit),
    });
    if (!Array.isArray(o.prevPayments)) {
      f.prevPayments = SBG.num(o.paymentAmount) ? [{ id: SBG.newId('p'), date: o.paymentDate || '', amount: SBG.num(o.paymentAmount) }] : [];
    }
    if (!Array.isArray(f.receipts)) f.receipts = [];
    delete f.paymentAmount;
    delete f.paymentDate;
    return f;
  };

  SBG.paymentModes = ['Cheque', 'NEFT / RTGS', 'UPI', 'Cash'];

  // Next receipt number for the financial year of the receipt date, e.g. R-004/2026-27
  SBG.nextReceiptNo = (st, date) => {
    const fy = SBG.fyLabel(date);
    let max = SBG.num((st.receiptSeq || {})[fy]);
    st.flats.forEach((f) => [...(f.receipts || []), ...(f.prevPayments || [])].forEach((r) => {
      const m = /^R-(\d+)\/(.+)$/.exec(r.no || '');
      if (m && m[2] === fy) max = Math.max(max, Number(m[1]));
    }));
    return `R-${String(max + 1).padStart(3, '0')}/${fy}`;
  };

  // Remembers the highest receipt number ever used in each year (called on every save)
  SBG.syncReceiptSeq = (st) => {
    st.receiptSeq = st.receiptSeq || {};
    st.flats.forEach((f) => [...(f.receipts || []), ...(f.prevPayments || [])].forEach((r) => {
      const m = /^R-(\d+)\/(.+)$/.exec(r.no || '');
      if (m) st.receiptSeq[m[2]] = Math.max(SBG.num(st.receiptSeq[m[2]]), Number(m[1]));
    }));
  };

  /* ---------- Dummy sample data (unit numbers only follow the society's style) ---------- */
  SBG.sampleFlats = () => {
    const pay = (date, amount, no, mode, ref) => ({ id: SBG.newId('p'), date, amount, no: no || '', mode: mode || '', ref: ref || '' });
    const f = (o) => SBG.normalizeFlat(o);
    return [
      f({ unit: 'AG/1', member: 'Mr Rohan Desai', email: 'rohan.desai@example.com', mobile: '90000 00001',
        area: 800, twoWheeler: 2, sublet: true, balanceBF: 30000,
        otherItems: [{ desc: 'Short-interest correction on earlier bills', amount: 750 }] }),
      f({ unit: 'AG/2', member: 'Mrs Anjali Kulkarni / Vikram', email: 'anjali.k@example.com', mobile: '90000 00002',
        area: 1500, garage: 1, openCar: 1, balanceBF: 9000, prevPayments: [pay('2025-09-15', 9000)],
        receipts: [pay('2026-05-20', 18463, 'R-001/2026-27', 'NEFT / RTGS', 'UTR 5512001')] }),
      f({ unit: 'AG/3', member: 'Ms Priya Nair', email: 'priya.nair@example.com', mobile: '90000 00003',
        area: 700, balanceBF: 12000, prevPayments: [pay('2025-10-01', 10000)] }),
      f({ unit: 'AF/1', member: 'Mr Suresh Kamat / Lata', email: 'suresh.kamat@example.com', mobile: '90000 00004',
        area: 960, twoWheeler: 1, balanceBF: 14000, prevPayments: [pay('2025-06-30', 15000)],
        receipts: [pay('2026-06-25', 8000, 'R-002/2026-27', 'Cheque', 'Chq 104455'), pay('2026-07-20', 5160, 'R-004/2026-27', 'UPI', 'UPI 8823')] }),
      f({ unit: 'AF/3', member: 'Mr Arjun Mehta', email: 'arjun.mehta@example.com', mobile: '90000 00005',
        area: 1280, garage: 1, twoWheeler: 1, sublet: true, balanceBF: 22000, prevPayments: [pay('2025-08-20', 22000)],
        deposits: { parking: 22000, maint: 5000 }, useDeposit: { parking: true, maint: true } }),
      f({ unit: 'B/1-2', member: 'Mrs Neha Joshi / Amit', email: 'neha.joshi@example.com', mobile: '90000 00006',
        area: 3000, garage: 1, openCar: 1, twoWheeler: 2, balanceBF: 9900, prevPayments: [pay('2025-07-01', 9900)],
        deposits: { parking: 9600 }, useDeposit: { parking: true },
        receipts: [pay('2026-07-02', 10000, 'R-003/2026-27', 'Cheque', 'Chq 220871')] }),
      f({ unit: 'CS/1', member: 'Mr Kiran Rao / Sneha', email: 'kiran.rao@example.com', mobile: '90000 00007',
        area: 2000, garage: 1, sublet: true, balanceBF: 8800, prevPayments: [pay('2025-12-01', 8800)],
        otherItems: [{ desc: 'Parking adjustment from previous bill', amount: 600 }] }),
      f({ unit: 'EF/3', member: 'Mr Deepak Shetty / Meera', email: '', mobile: '90000 00008',
        area: 1250, garage: 1, twoWheeler: 1, sublet: true, balanceBF: 22800, prevPayments: [pay('2025-07-05', 22800)],
        deposits: { maint: 28000 }, useDeposit: { maint: true } }),
      f({ unit: 'FS/1', member: 'Mr Ajay Verma / Pooja', email: 'ajay.verma@example.com', mobile: '90000 00009',
        area: 1700, garage: 1, twoWheeler: 1, balanceBF: 72000,
        prevPayments: [pay('2025-07-10', 30000), pay('2026-01-10', 20000)] }),
      f({ unit: 'ET/2', member: 'Demo Traders Pvt. Ltd.', email: 'accounts@demotraders.example.com', mobile: '90000 00010',
        area: 1450, twoWheeler: 1, sublet: true, balanceBF: 65000,
        otherCredit: 2500, otherCreditDesc: 'Sublet charges credit from previous year' }),
    ];
  };

  /* ---------- The bill calculation ---------- */
  SBG.computeBill = function (flat, st, index) {
    const r = st.rates, p = st.period, R = SBG.round, N = SBG.num;
    const months = SBG.monthsInPeriod(p.start, p.end);
    const f = months / 12; // rates are yearly; scale to the bill period
    const rate = N(r.interest);

    // Current period charges
    const service = R(N(r.service) * f);
    const maintFund = R(N(flat.area) * N(r.maintRate) * f);
    const sinkFund = R(N(flat.area) * N(r.sinkRate) * f);
    const bldg = maintFund + sinkFund;
    const garage = R(N(flat.garage) * N(r.garage) * f);
    const openCar = R(N(flat.openCar) * N(r.openCar) * f);
    const twoWheeler = R(N(flat.twoWheeler) * N(r.twoWheeler) * f);
    const parking = garage + openCar + twoWheeler;
    const sublet = flat.sublet ? R(N(r.sublet) * f) : 0;

    // Previous balance, instalments paid against it, and arrears.
    // Instalments are applied in date order; each late instalment attracts interest for its own days late.
    const bf = N(flat.balanceBF);
    const pays = (flat.prevPayments || []).filter((x) => N(x.amount) > 0)
      .slice().sort((a, b) => String(a.date || '').localeCompare(String(b.date || '')));
    let bfLeft = Math.max(bf, 0), paidRaw = 0, latePaid = 0, interestOnLate = 0, daysLate = 0;
    const lateBits = [];
    pays.forEach((x) => {
      const amt = N(x.amount);
      paidRaw += amt;
      const applied = Math.min(amt, bfLeft);
      bfLeft -= applied;
      const d = x.date && p.prevDueDate ? Math.max(0, SBG.daysBetween(p.prevDueDate, x.date)) : 0;
      if (d > 0 && applied > 0) {
        const i = R(applied * rate / 100 * d / 365);
        latePaid += applied;
        interestOnLate += i;
        daysLate = Math.max(daysLate, d);
        lateBits.push(`Rs ${SBG.fmt(i)} on Rs ${SBG.fmt(applied)} paid ${d} days after due date`);
      }
    });
    const paid = R(paidRaw);
    const paidAgainstBF = R(Math.max(bf, 0) - bfLeft);
    const advance = R(Math.max(0, paidRaw - Math.max(bf, 0)));
    const arrears = R(bfLeft);
    latePaid = R(latePaid);

    // Interest: simple interest on arrears for the whole period,
    // plus interest on instalments received after the previous due date, for the days each was late.
    const interestOnArrears = R(arrears * rate / 100 * f);
    const interest = interestOnArrears + interestOnLate;
    const interestBase = arrears + latePaid;

    // Other charges, each with its own description
    const otherItems = (flat.otherItems || []).filter((i) => N(i.amount) !== 0);
    const others = R(otherItems.reduce((s, i) => s + N(i.amount), 0));

    const currentTotal = service + bldg + parking + sublet + interest + others;
    const grandTotal = currentTotal + arrears;

    // Adjustments against deposits and credits
    const dep = Object.assign({ overall: 0, maint: 0, parking: 0, other: 0 }, flat.deposits);
    const use = flat.useDeposit || {};
    let remaining = grandTotal;
    const take = (amt) => { const t = R(Math.max(0, Math.min(remaining, amt))); remaining -= t; return t; };
    const creditAvailable = advance + R(N(flat.otherCredit));
    const adj = { overall: 0, parking: 0, maint: 0, other: 0, credit: 0 };
    adj.credit = take(creditAvailable);
    if (use.parking) adj.parking = take(Math.min(parking, N(dep.parking)));
    if (use.maint) adj.maint = take(N(dep.maint));
    if (use.overall) adj.overall = take(N(dep.overall));
    if (use.other) adj.other = take(N(dep.other));
    const totalAdj = adj.overall + adj.parking + adj.maint + adj.other + adj.credit;
    const netDue = grandTotal - totalAdj;
    const excessCredit = R(creditAvailable - adj.credit);

    const deposits = ['overall', 'maint', 'parking', 'other'].map((k) => ({
      key: k, bf: R(N(dep[k])), adjusted: adj[k], balance: R(N(dep[k])) - adj[k],
    }));

    // Line shown in the grey bar: what happened to the last bill
    let paymentStatus = 'Preceding Period: Payment not received';
    if (paid > 0) {
      const n = pays.length;
      let note = '';
      if (latePaid > 0 && latePaid >= paidAgainstBF) note = n > 1 ? ` (${n} instalments, after due date)` : ' (Received after due date)';
      else if (latePaid > 0) note = ` (${n} instalments, part after due date)`;
      else if (n > 1) note = ` (${n} instalments)`;
      paymentStatus = `Preceding Period: Payment received with thanks Rs. ${SBG.fmt(paid)}/-${note}`;
    }

    // Collection against THIS bill (receipts recorded on the Payments screen)
    // Cancelled receipts stay in the register but never count as money received.
    const allReceipts = (flat.receipts || []).filter((x) => N(x.amount) > 0);
    const receipts = allReceipts.filter((x) => !x.cancelled);
    const received = R(receipts.reduce((s, x) => s + N(x.amount), 0));
    const outstanding = Math.max(0, netDue - received);
    const lateReceipts = receipts.filter((x) => x.date && p.dueDate && SBG.daysBetween(p.dueDate, x.date) > 0).length;
    const collectionState = received <= 0 ? (netDue > 0 ? 'Not paid' : 'Nothing due')
      : outstanding > 0 ? 'Part paid' : 'Fully paid';

    // Remarks are generated from the figures, so they always match the amounts
    const remarks = [];
    otherItems.forEach((i) => remarks.push(`${i.desc || 'Other charge'}: Rs ${SBG.fmt(i.amount)}`));
    if (N(flat.otherCredit)) remarks.push(`${flat.otherCreditDesc || 'Credit'}: Rs ${SBG.fmt(flat.otherCredit)}`);
    if (advance) remarks.push(`Advance payment of Rs ${SBG.fmt(advance)} adjusted`);
    if (excessCredit > 0) remarks.push(`Unused credit of Rs ${SBG.fmt(excessCredit)} carried forward`);
    if (interest > 0) {
      const bits = [];
      if (interestOnArrears) bits.push(`Rs ${SBG.fmt(interestOnArrears)} on arrears of Rs ${SBG.fmt(arrears)} for ${months} months`);
      bits.push(...lateBits);
      remarks.push(`Interest @${rate}% p.a.: ` + bits.join(' + '));
    }
    if (flat.remarks) remarks.push(flat.remarks);

    return {
      flatId: flat.id, index, unit: flat.unit, member: flat.member, email: flat.email, mobile: flat.mobile,
      wing: SBG.wing(flat.unit), area: N(flat.area),
      billNo: `${String(index + 1).padStart(3, '0')}/${SBG.fyLabel(p.start)}`,
      months, periodLabel: SBG.periodLabel(months),
      service, maintFund, sinkFund, bldg, garage, openCar, twoWheeler, parking, sublet,
      bf, paid, instalments: pays.length, advance, arrears, daysLate, latePaid, interestOnArrears, interestOnLate, interest, interestBase,
      allReceipts, receipts, received, outstanding, lateReceipts, collectionState,
      otherItems, others, currentTotal, grandTotal, adj, totalAdj, netDue, excessCredit, deposits,
      paymentStatus, remarks: remarks.join('; '), words: SBG.inWords(netDue),
      paymentState: paid <= 0 ? 'Not paid' : daysLate > 0 ? 'Paid late' : 'Paid on time',
    };
  };

  /* ---------- Rule-based checks (work without AI) ---------- */
  SBG.localChecks = function (bills, st) {
    const out = [];
    const add = (severity, unit, issue) => out.push({ severity, unit, issue });
    const units = {};
    bills.forEach((b) => { units[b.unit] = (units[b.unit] || 0) + 1; });
    const dues = bills.map((b) => b.netDue).filter((x) => x > 0).sort((a, b) => a - b);
    const median = dues.length ? dues[Math.floor(dues.length / 2)] : 0;
    const flats = st.flats;

    bills.forEach((b, i) => {
      const f = flats[i];
      if (!b.unit) add('High', '(blank)', 'Flat number is missing');
      if (units[b.unit] > 1) add('High', b.unit, 'Same flat number is used more than once');
      if (!b.member) add('High', b.unit, 'Member name is missing');
      if (!b.area) add('High', b.unit, 'Area (sq ft) is zero, so Maintenance and Sinking Fund are not charged');
      if (median && b.netDue > median * 3) add('Medium', b.unit, `Net due of Rs ${SBG.fmt(b.netDue)} is more than 3 times the typical bill (Rs ${SBG.fmt(median)})`);
      if (b.arrears >= 50000) add('Medium', b.unit, `Arrears of Rs ${SBG.fmt(b.arrears)} - consider a formal notice`);
      if (b.paid <= 0 && b.bf > 0) add('Info', b.unit, 'No payment received against the previous bill');
      if (b.daysLate > 0) add('Info', b.unit, `Payment against previous bill was up to ${b.daysLate} days late - interest charged`);
      (f.prevPayments || []).forEach((x) => {
        if (SBG.num(x.amount) && !x.date) add('Medium', b.unit, `Instalment of Rs ${SBG.fmt(x.amount)} has no date, so late-payment interest cannot be worked out`);
      });
      if (b.received > b.netDue && b.netDue >= 0 && b.received) add('Info', b.unit, `Receipts of Rs ${SBG.fmt(b.received)} exceed this bill - the extra becomes an advance next year`);
      (f.otherItems || []).forEach((it) => {
        if (SBG.num(it.amount) && !String(it.desc || '').trim()) add('Medium', b.unit, `"Others" amount of Rs ${SBG.fmt(it.amount)} has no description`);
      });
      if (SBG.num(f.otherCredit) && !String(f.otherCreditDesc || '').trim()) add('Medium', b.unit, 'Credit amount has no description');
      if (!f.email) add('Info', b.unit, 'No email address - bill cannot be emailed');
      if (b.excessCredit > 0) add('Info', b.unit, `Credit of Rs ${SBG.fmt(b.excessCredit)} is more than the bill and will be carried forward`);
      Object.keys(f.useDeposit || {}).forEach((k) => {
        if (f.useDeposit[k] && !SBG.num((f.deposits || {})[k])) add('Info', b.unit, `Deposit adjustment is ticked but the ${k} deposit balance is zero`);
      });
    });
    if (!SBG.num(st.rates.maintRate) || !SBG.num(st.rates.sinkRate)) add('High', 'All', 'Maintenance or Sinking Fund rate is zero');
    if (st.period.dueDate && st.period.billDate && SBG.utc(st.period.dueDate) <= SBG.utc(st.period.billDate)) add('High', 'All', 'Due date is not after the bill date');
    const order = { High: 0, Medium: 1, Info: 2 };
    return out.sort((a, b) => order[a.severity] - order[b.severity]);
  };

  /* ---------- Data sent to AI: unit numbers and amounts only, never names or contacts ---------- */
  SBG.anonymisedRows = (bills) => bills.map((b) => ({
    flat: b.unit, wing: b.wing, area_sqft: b.area,
    service: b.service, maint_sinking: b.bldg, parking: b.parking, sublet: b.sublet,
    interest: b.interest, others: b.others,
    others_detail: b.otherItems.map((i) => `${i.desc || 'no description'}: ${SBG.round(i.amount)}`).join('; '),
    arrears: b.arrears,
    adjustments: b.totalAdj, net_due: b.netDue,
    previous_bill_payment: b.paymentState, instalments: b.instalments, max_days_late: b.daysLate,
    received_against_this_bill: b.received, still_outstanding: b.outstanding, collection_status: b.collectionState,
  }));
})();
