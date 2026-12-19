/* Society Bill Generator - draws each bill as an A4 PDF page in the society's bill layout (uses jsPDF). */
(function () {
  const SBG = (window.SBG = window.SBG || {});
  const L = 15, R = 195, MID = 122, TOTAL_X = 142, ROW = 5.2;

  // jsPDF's built-in fonts cannot print the rupee sign, so the PDF uses "Rs."
  const money = (n) => 'Rs. ' + SBG.fmt(n);

  function newDoc() {
    if (!window.jspdf || !window.jspdf.jsPDF) {
      throw new Error('The PDF library did not load. Check your internet connection and reload the page.');
    }
    return new window.jspdf.jsPDF({ unit: 'mm', format: 'a4' });
  }

  function drawBill(doc, b, st) {
    const S = st.society, P = st.period;
    let y = 18;
    const shade = (yy, h = ROW) => { doc.setFillColor(240, 240, 240); doc.rect(L, yy - 3.8, R - L, h, 'F'); };
    const underline = (xRight, yy, w = 30) => { doc.setLineWidth(0.25); doc.line(xRight - w, yy + 1.2, xRight, yy + 1.2); };

    // One ledger row: label, optional amount in the middle column, optional amount in the right column
    function row(label, o = {}) {
      if (o.shade) shade(y);
      doc.setFont('helvetica', o.bold ? 'bold' : 'normal');
      if (label) doc.text(label, L + (o.indent ? 18 : 1), y);
      if (o.totalLabel) doc.text(o.totalLabel, TOTAL_X, y);
      if (o.mid !== undefined) { doc.text(money(o.mid), MID, y, { align: 'right' }); underline(MID, y); }
      if (o.right !== undefined) { doc.text(money(o.right), R - 1, y, { align: 'right' }); underline(R - 1, y); }
      y += ROW;
    }

    // Header
    doc.setTextColor(0, 0, 0);
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(13);
    [S.name, S.regNo, S.address].filter(Boolean).forEach((line) => { doc.text(line, 105, y, { align: 'center' }); y += 6; });
    y += 5;

    // Bill details
    doc.setFontSize(10);
    doc.text(`Bill# ${b.billNo}`, L, y);
    doc.text(`Bill Date: ${SBG.dmy(P.billDate)}`, 78, y);
    doc.text(`Bill Due Date: ${SBG.dmy(P.dueDate)}`, 140, y);
    y += 5;
    doc.text(`Bill Period: ${SBG.dmy(P.start)} - ${SBG.dmy(P.end)} (${b.periodLabel})`, L, y);
    y += 5;
    doc.text(`Member: ${b.member || ''}`, L, y);
    doc.text(`Flat# ${b.unit || ''}`, MID - 10, y);
    y += 8;

    // Status of the previous payment
    row(b.paymentStatus, { bold: true, shade: true });

    // Charges
    doc.setFontSize(10);
    row('Service Charges', { right: b.service });
    row('Bldg Maint & Sinking Fund', { right: b.bldg });
    row('Maintenance Fund', { indent: true, mid: b.maintFund });
    row('Sinking Fund', { indent: true, mid: b.sinkFund });
    row('Parking Charges', { right: b.parking });
    row('Garage Car parking', { indent: true, mid: b.garage });
    row('Open Car parking', { indent: true, mid: b.openCar });
    row('Two wheeler Parking', { indent: true, mid: b.twoWheeler });
    row('Subletting charges', { right: b.sublet });
    row(`Interest on Arrears @${SBG.num(st.rates.interest)}% p.a`, { mid: b.interestBase, right: b.interest });
    row('Others', { right: b.others });
    row('', { totalLabel: 'Total', right: b.currentTotal, shade: true });
    row(`Add Arrears as on: ${SBG.dmy(P.start)}`, { right: b.arrears });
    row('', { totalLabel: 'Total', right: b.grandTotal, shade: true });

    // Adjustments
    row('Less Payment adjusted & / or received');
    row('a. Adjusted against overall deposit', { mid: b.adj.overall });
    row('b. Adjusted against parking deposit', { mid: b.adj.parking });
    row('c. Adjusted against maint. & sinking deposit', { mid: b.adj.maint });
    row('d. Adjusted against other deposit', { mid: b.adj.other });
    row('e. Other (advance / credit)', { mid: b.adj.credit });
    row('', { totalLabel: 'Total', right: b.totalAdj, shade: true });

    // Net amount due
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(11);
    doc.text(`Net Amount Due as on ${SBG.dmy(P.end)}`, L + 1, y);
    doc.setLineDashPattern([0.8, 0.8], 0);
    doc.setLineWidth(0.2);
    doc.line(L + 78, y - 1, R - 36, y - 1);
    doc.setLineDashPattern([], 0);
    doc.text(money(b.netDue), R - 1, y, { align: 'right' });
    doc.setLineWidth(0.4);
    doc.line(R - 34, y + 1.3, R - 1, y + 1.3);
    y += ROW;
    doc.setFontSize(10);
    doc.text(`(${b.words})`, R - 1, y, { align: 'right' });
    y += ROW + 1;

    // Deposit position
    doc.setFont('helvetica', 'normal');
    doc.text('Deposit position', L + 1, y);
    y += ROW;
    const cols = [92, 130, 162, R - 1];
    doc.setFontSize(9);
    ['Overall Deposit', 'Maint. & Sinking Fund', 'Parking', 'Any Other'].forEach((h, i) => doc.text(h, cols[i], y, { align: 'right' }));
    y += ROW;
    const order = ['overall', 'maint', 'parking', 'other'];
    const dep = {};
    b.deposits.forEach((d) => { dep[d.key] = d; });
    [[`B/F as on ${SBG.dmy(P.start)}`, 'bf'], ['Less: Adjusted as above', 'adjusted'], [`Balance as on ${SBG.dmy(P.end)}`, 'balance']].forEach(([label, k]) => {
      doc.text(label, L + 1, y);
      order.forEach((key, i) => { doc.text(money(dep[key][k]), cols[i], y, { align: 'right' }); underline(cols[i], y, 24); });
      y += ROW;
    });

    // Remarks
    doc.setFont('helvetica', 'bold');
    doc.text('Remarks', L + 1, y);
    y += 4.6;
    doc.setFont('helvetica', 'normal');
    const lines = doc.splitTextToSize(b.remarks || ' ', R - L - 2).slice(0, 5);
    shade(y, lines.length * 4.2 + 1);
    lines.forEach((ln) => { doc.text(ln, L + 1, y); y += 4.2; });
    y += 3;

    // Signature block
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(10);
    doc.text('E & OE', 150, y, { align: 'center' });
    y += 5;
    doc.text(`For ${S.shortName || S.name}`, 150, y, { align: 'center' });
    y += 14;
    doc.text(S.signatory || 'Chairperson / Secretary / Treasurer', 150, y, { align: 'center' });
    y += 8;

    // Notes
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(9);
    const notes = [
      'Notes:',
      `1. Any Discrepancy in this bill should be brought to the notice of the Treasurer within ${SBG.num(S.discrepancyDays) || 7} days of the date hereof, otherwise the bill shall be considered accepted.`,
      '2. Pay this bill before the "Bill Due Date" to avoid interest penalty as per prevailing rate.',
      `3. Cheque payments may be made in favour of "${S.chequeFavour || S.name}"`,
      `4. For NEFT payment: ${S.bankDetails || ''}`,
    ];
    notes.forEach((n) => {
      doc.splitTextToSize(n, R - L - 2).forEach((ln) => { doc.text(ln, L + 1, y); y += 4.2; });
    });
  }

  // Payment receipt on an A5 landscape page
  function drawReceipt(doc, r, b, st) {
    const S = st.society;
    const W = 210, LM = 14, RM = W - 14;
    let y = 16;
    doc.setDrawColor(60, 60, 60);
    doc.setLineWidth(0.5);
    doc.rect(8, 8, W - 16, 148 - 16);
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(13);
    doc.text(S.name, W / 2, y, { align: 'center' }); y += 5.5;
    doc.setFontSize(10);
    [S.regNo, S.address].filter(Boolean).forEach((l) => { doc.text(l, W / 2, y, { align: 'center' }); y += 5; });
    y += 3;
    doc.setFontSize(12);
    doc.text('PAYMENT RECEIPT', W / 2, y, { align: 'center' });
    doc.setLineWidth(0.3);
    doc.line(W / 2 - 22, y + 1.5, W / 2 + 22, y + 1.5);
    y += 10;

    doc.setFontSize(10);
    doc.text(`Receipt No: ${r.no || '-'}`, LM, y);
    doc.text(`Date: ${SBG.dmy(r.date)}`, RM, y, { align: 'right' });
    y += 9;

    doc.setFont('helvetica', 'normal');
    doc.setFontSize(11);
    const mode = r.mode ? ` by ${r.mode}` : '';
    const ref = r.ref ? ` (${r.ref})` : '';
    const text = `Received with thanks from ${b.member || ''} (Flat ${b.unit || ''}) the sum of Rs. ${SBG.fmt(r.amount)} ` +
      `(${SBG.inWords(r.amount)})${mode}${ref} towards maintenance bill no. ${b.billNo} for the period ` +
      `${SBG.dmy(st.period.start)} to ${SBG.dmy(st.period.end)}.`;
    doc.splitTextToSize(text, RM - LM).forEach((ln) => { doc.text(ln, LM, y); y += 6; });
    y += 4;

    if (r.cancelled) {
      doc.setFont('helvetica', 'bold');
      doc.setTextColor(200, 30, 30);
      doc.setFontSize(34);
      doc.text('CANCELLED', W / 2, 108, { align: 'center' });
      doc.setFontSize(10);
      doc.text(doc.splitTextToSize(`Cancelled on ${SBG.dmy(r.cancelDate)}. Reason: ${r.cancelReason}`, RM - LM).slice(0, 3), W / 2, 117, { align: 'center' });
      doc.setTextColor(0);
      return;
    }

    // Balance after this receipt (receipts counted in date order up to this one)
    const sorted = b.receipts.slice().sort((a, c) => String(a.date || '').localeCompare(String(c.date || '')) || (a.no || '').localeCompare(c.no || ''));
    let upto = 0;
    for (const x of sorted) { upto += SBG.num(x.amount); if (x.id === r.id) break; }
    const balance = Math.max(0, b.netDue - upto);

    doc.setFontSize(10);
    doc.text(`Bill amount: Rs. ${SBG.fmt(b.netDue)}    Received to date: Rs. ${SBG.fmt(upto)}    Balance: Rs. ${SBG.fmt(balance)}`, LM, y);
    y += 10;

    doc.setFont('helvetica', 'bold');
    doc.setFontSize(13);
    doc.setLineWidth(0.4);
    doc.rect(LM, y - 6, 52, 10);
    doc.text(`Rs. ${SBG.fmt(r.amount)}`, LM + 26, y + 0.5, { align: 'center' });

    doc.setFontSize(10);
    doc.text(`For ${S.shortName || S.name}`, RM, y - 2, { align: 'right' });
    doc.text('Treasurer / Authorised Signatory', RM, y + 14, { align: 'right' });

    doc.setFont('helvetica', 'normal');
    doc.setFontSize(8.5);
    const foot = r.mode === 'Cheque' ? 'Cheque payments are subject to realisation. ' : '';
    doc.text(`${foot}This is a computer-generated receipt.`, LM, 148 - 13);
  }

  const safe = (s) => String(s || 'flat').replace(/[^A-Za-z0-9-]+/g, '-');

  SBG.pdf = {
    single(bill, st) {
      const doc = newDoc();
      drawBill(doc, bill, st);
      return doc;
    },
    all(bills, st) {
      const doc = newDoc();
      bills.forEach((b, i) => { if (i) doc.addPage(); drawBill(doc, b, st); });
      return doc;
    },
    receipt(r, bill, st) {
      if (!window.jspdf || !window.jspdf.jsPDF) {
        throw new Error('The PDF library did not load. Check your internet connection and reload the page.');
      }
      const doc = new window.jspdf.jsPDF({ unit: 'mm', format: 'a5', orientation: 'landscape' });
      drawReceipt(doc, r, bill, st);
      return doc;
    },
    receiptFileName(r, bill) { return `Receipt_${safe(r.no || 'receipt')}_${safe(bill.unit)}.pdf`; },
    fileName(bill, st) { return `Bill_${safe(bill.unit)}_${SBG.fyLabel(st.period.start)}.pdf`; },
    allFileName(st) { return `Society_Bills_${SBG.fyLabel(st.period.start)}.pdf`; },
  };
})();
