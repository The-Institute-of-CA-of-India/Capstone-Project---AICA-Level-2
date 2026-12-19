import { jsPDF } from 'jspdf';
import autoTable from 'jspdf-autotable';
import * as XLSX from 'xlsx';
import { formatCurrency } from './forensicsEngine';
import type {
  AIInvestigationReport,
  FindingDisposition,
  ForensicAnalysisResult,
  ForensicSettings,
  TransactionRecord,
} from '../types/forensics';

const PROFESSIONAL_DISCLAIMER =
  'LIMITATIONS & PROFESSIONAL DISCLAIMER: This forensic investigation report is prepared strictly for internal audit, risk assessment, and forensic inquiry support. Statistical anomalies, Benford deviations, split-payment clusters, and timing flags constitute risk indicators only and do not establish fraud, misconduct, or legal liability. All findings must be corroborated through independent primary source documentation, third-party confirmations, and formal audit procedures in accordance with ICAI Forensic Accounting and Investigation Standards (FAIS).';

function sanitizeFileSlug(name: string): string {
  return name.replace(/[^a-zA-Z0-9_-]+/g, '_').replace(/^_+|_+$/g, '') || 'ledger';
}

function renderBenfordChartPng(analysis: ForensicAnalysisResult): string | null {
  if (!analysis.benford.applicable || typeof document === 'undefined') return null;
  const canvas = document.createElement('canvas');
  canvas.width = 960;
  canvas.height = 380;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;

  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  ctx.fillStyle = '#0f172a';
  ctx.font = 'bold 18px sans-serif';
  ctx.fillText("Benford's Law First-Digit Distribution (Actual vs. Theoretical)", 36, 34);
  ctx.fillStyle = '#64748b';
  ctx.font = '13px sans-serif';
  ctx.fillText(
    `N = ${analysis.benford.sampleSize} | Chi2 = ${analysis.benford.chiSquare.toFixed(2)} | MAD = ${analysis.benford.mad.toFixed(4)} (${analysis.benford.conformityVerdict})`,
    36,
    56
  );

  const padL = 62;
  const padR = 30;
  const padT = 82;
  const padB = 48;
  const plotW = canvas.width - padL - padR;
  const plotH = canvas.height - padT - padB;
  const maxPct = Math.max(
    36,
    ...analysis.benford.digits.map((d) => Math.max(d.actualPct, d.expectedPct))
  );
  const slotW = plotW / 9;

  // Gridlines
  ctx.strokeStyle = '#e2e8f0';
  ctx.lineWidth = 1;
  ctx.font = '11px monospace';
  ctx.fillStyle = '#64748b';
  [0, 10, 20, 30].forEach((tick) => {
    const y = padT + plotH - (tick / maxPct) * plotH;
    ctx.beginPath();
    ctx.moveTo(padL, y);
    ctx.lineTo(canvas.width - padR, y);
    ctx.stroke();
    ctx.fillText(`${tick}%`, 22, y + 4);
  });

  // Bars
  analysis.benford.digits.forEach((d, i) => {
    const barW = slotW * 0.52;
    const x = padL + i * slotW + (slotW - barW) / 2;
    const y = padT + plotH - (d.actualPct / maxPct) * plotH;
    const h = Math.max(2, padT + plotH - y);

    ctx.fillStyle = d.isSignificant ? '#e11d48' : '#2563eb';
    ctx.fillRect(x, y, barW, h);

    ctx.fillStyle = '#0f172a';
    ctx.font = '11px monospace';
    ctx.textAlign = 'center';
    ctx.fillText(`${d.actualPct.toFixed(1)}%`, x + barW / 2, y - 6);
    ctx.fillText(String(d.digit), x + barW / 2, padT + plotH + 22);
  });

  // Expected theoretical curve
  ctx.strokeStyle = '#0f172a';
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  analysis.benford.digits.forEach((d, i) => {
    const cx = padL + i * slotW + slotW / 2;
    const cy = padT + plotH - (d.expectedPct / maxPct) * plotH;
    if (i === 0) ctx.moveTo(cx, cy);
    else ctx.lineTo(cx, cy);
  });
  ctx.stroke();

  analysis.benford.digits.forEach((d, i) => {
    const cx = padL + i * slotW + slotW / 2;
    const cy = padT + plotH - (d.expectedPct / maxPct) * plotH;
    ctx.fillStyle = '#ffffff';
    ctx.beginPath();
    ctx.arc(cx, cy, 4.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  });

  return canvas.toDataURL('image/png');
}

function renderModuleSummaryPng(analysis: ForensicAnalysisResult): string | null {
  if (typeof document === 'undefined') return null;
  const canvas = document.createElement('canvas');
  canvas.width = 960;
  canvas.height = 290;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;

  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  ctx.fillStyle = '#0f172a';
  ctx.font = 'bold 18px sans-serif';
  ctx.fillText('Module-Wise Deterministic Alert Distribution', 36, 34);

  const items = [
    { label: 'Duplicate Transactions', count: analysis.moduleCounts.duplicates },
    { label: 'Split Transactions', count: analysis.moduleCounts.split_transactions },
    { label: 'Round & Unusual Amounts', count: analysis.moduleCounts.round_unusual },
    { label: 'Weekend & Date Timing', count: analysis.moduleCounts.weekend_date },
    { label: 'Advanced Forensics (Fuzzy/RSF/SSD/Master)', count: analysis.moduleCounts.advanced_forensics },
  ];

  const maxCount = Math.max(...items.map((x) => x.count), 1);
  const startY = 72;
  const rowH = 40;

  items.forEach((item, idx) => {
    const y = startY + idx * rowH;
    ctx.fillStyle = '#334155';
    ctx.font = '14px sans-serif';
    ctx.textAlign = 'left';
    ctx.fillText(item.label, 36, y + 16);

    const barX = 365;
    const maxBarW = 480;
    ctx.fillStyle = '#f1f5f9';
    ctx.fillRect(barX, y + 2, maxBarW, 18);

    const w = Math.max(4, (item.count / maxCount) * maxBarW);
    ctx.fillStyle = '#1d63eb';
    ctx.fillRect(barX, y + 2, w, 18);

    ctx.fillStyle = '#0f172a';
    ctx.font = 'bold 14px monospace';
    ctx.fillText(String(item.count), barX + maxBarW + 18, y + 16);
  });

  return canvas.toDataURL('image/png');
}

export function exportDemoCsv(
  transactions: TransactionRecord[],
  fileName = 'Veritas_Demo_AP_Ledger.csv'
) {
  const headers = [
    'Transaction ID',
    'Transaction Date',
    'Vendor Name',
    'Invoice Number',
    'Description',
    'Transaction Amount',
    'Payment Reference',
    'Department',
    'Approved By',
  ];
  const rows = transactions.map((t) => [
    t.transactionId,
    t.rawDate,
    t.vendorName,
    t.invoiceNumber,
    t.description,
    t.amount,
    t.paymentReference,
    t.department ?? '',
    t.approvedBy ?? '',
  ]);
  const ws = XLSX.utils.aoa_to_sheet([headers, ...rows]);
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, 'Ledger');
  XLSX.writeFile(wb, fileName, { bookType: 'csv' });
}

export function exportPbcClientQuerySheet(
  analysis: ForensicAnalysisResult,
  dispositions: Record<string, FindingDisposition>,
  settings: ForensicSettings
) {
  const queried = analysis.findings.filter(
    (f) => dispositions[f.id]?.status === 'Query Raised'
  );
  const targetFindings =
    queried.length > 0
      ? queried
      : analysis.findings.filter(
          (f) =>
            f.priority === 'High' &&
            dispositions[f.id]?.status !== 'False Positive'
        );

  const headers = [
    'PBC Query Ref',
    'Transaction ID',
    'Date',
    'Vendor Name',
    'Invoice Number',
    'Amount',
    'Forensic Module',
    'Priority',
    'Audit Observation / Question',
    'Auditor Remark',
    'Required Supporting Documents',
    'Client Management Response',
  ];

  const rows = targetFindings.map((f, idx) => {
    const disp = dispositions[f.id];
    const docsNeeded =
      f.module === 'duplicates'
        ? 'Original Tax Invoice, Bank UTR Proof, Credit Note / Refund Ledger'
        : f.module === 'split_transactions'
        ? 'Approved Purchase Orders, Consolidated Contract, Management Approval Note'
        : f.module === 'advanced_forensics'
        ? 'Vendor KYC (PAN/GSTIN/Cancelled Cheque), Related-Party Declaration, GRN'
        : 'Original Tax Invoice, Goods Receipt Note (GRN), Approval Email Trail';
    return [
      `PBC-${String(idx + 1).padStart(3, '0')}`,
      f.transactionId,
      f.dateIso,
      f.vendorName,
      f.invoiceNumber || '—',
      f.amount,
      f.moduleLabel,
      f.priority,
      f.explanation,
      disp?.remark || '',
      docsNeeded,
      '',
    ];
  });

  const ws = XLSX.utils.aoa_to_sheet([
    [`CLIENT PBC (PREPARED BY CLIENT) DOCUMENT REQUEST — ${settings.clientEntity}`],
    [`Engagement Ref: ${settings.engagementRef} | Auditor: ${settings.auditorName}`],
    [],
    headers,
    ...rows,
  ]);
  ws['!cols'] = [
    { wch: 14 },
    { wch: 14 },
    { wch: 12 },
    { wch: 28 },
    { wch: 16 },
    { wch: 14 },
    { wch: 22 },
    { wch: 10 },
    { wch: 48 },
    { wch: 28 },
    { wch: 38 },
    { wch: 30 },
  ];

  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, 'PBC Client Queries');
  XLSX.writeFile(wb, `PBC_Client_Queries_${sanitizeFileSlug(analysis.datasetName)}.xlsx`);
}

export function exportExcelReport(
  transactions: TransactionRecord[],
  analysis: ForensicAnalysisResult,
  settings: ForensicSettings,
  aiReport: AIInvestigationReport | null,
  dispositions: Record<string, FindingDisposition> = {}
) {
  const wb = XLSX.utils.book_new();
  const cc = settings.currencyCode;

  const summaryRows: Array<Array<string | number>> = [
    ['VERITAS FORENSICS — FORENSIC ACCOUNTING INVESTIGATION REPORT'],
    ['Generated At', new Date(analysis.analyzedAt).toLocaleString()],
    ['Engagement Reference', settings.engagementRef],
    ['Audit Firm', settings.firmName],
    ['Lead Forensic Auditor', settings.auditorName],
    ['Client / Entity', settings.clientEntity],
    ['Dataset Analysed', analysis.datasetName],
    ['Currency', cc],
    [],
    ['KEY INVESTIGATION METRICS'],
    ['Total Transactions Analysed', analysis.totalTransactions],
    ['Total Ledger Value', analysis.totalValue],
    ['Suspicious / Flagged Transactions', analysis.suspiciousTransactionCount],
    ['Flagged Transaction Value', analysis.suspiciousValue],
    ['Credit / Reversal Rows Analysed', analysis.creditReversalCount],
    ['Total Rule Alerts Triggered', analysis.findings.length],
    ['High Priority Alerts', analysis.priorityCounts.High],
    ['Medium Priority Alerts', analysis.priorityCounts.Medium],
    ['Low Priority Alerts', analysis.priorityCounts.Low],
    [],
    ['METHODOLOGY & CONFIGURED THRESHOLDS'],
    ['Duplicate Payment Window (Days)', settings.duplicateDayWindow],
    ['Round Figure Multiple', settings.roundMultiple],
    ['Minimum Round Figure Amount', settings.minRoundAmount],
    ['Vendor Historical Outlier Multiplier', `${settings.vendorOutlierMultiplier}x median`],
    ['Global Statistical Outlier Z-Score', settings.globalZScoreThreshold],
    ['Business Hours Window', `${settings.businessHoursStart}:00 - ${settings.businessHoursEnd}:00`],
    ['Split Transaction Window (Days)', settings.splitWindowDays],
    ['Approval Threshold Limit', settings.approvalThreshold],
    ['Fuzzy Vendor Similarity Threshold', `${Math.round(settings.fuzzyVendorThreshold * 100)}%`],
    ['Relative Size Factor (RSF) Threshold', `${settings.rsfThreshold}x`],
    [],
    ['LIMITATIONS & DISCLAIMER'],
    [PROFESSIONAL_DISCLAIMER],
  ];
  const wsSummary = XLSX.utils.aoa_to_sheet(summaryRows);
  wsSummary['!cols'] = [{ wch: 40 }, { wch: 62 }];
  XLSX.utils.book_append_sheet(wb, wsSummary, 'Executive Summary');

  const findingHeaders = [
    'Finding ID',
    'Priority',
    'Disposition Status',
    'Auditor Remark',
    'Evidence Ref',
    'Forensic Module',
    'Sub-Type',
    'Transaction ID',
    'Date',
    'Vendor Name',
    'Invoice Number',
    'Amount',
    'Related Transactions',
    'Forensic Explanation',
  ];
  const findingRows = analysis.findings.map((f) => {
    const disp = dispositions[f.id];
    return [
      f.id,
      f.priority,
      disp?.status ?? 'Open',
      disp?.remark ?? '',
      disp?.evidenceRef ?? '',
      f.moduleLabel,
      f.subType,
      f.transactionId,
      f.dateIso,
      f.vendorName,
      f.invoiceNumber,
      f.amount,
      f.relatedTransactionIds.join(', '),
      f.explanation,
    ];
  });
  const wsFindings = XLSX.utils.aoa_to_sheet([findingHeaders, ...findingRows]);
  wsFindings['!cols'] = [
    { wch: 20 },
    { wch: 10 },
    { wch: 18 },
    { wch: 28 },
    { wch: 18 },
    { wch: 22 },
    { wch: 30 },
    { wch: 14 },
    { wch: 12 },
    { wch: 26 },
    { wch: 16 },
    { wch: 14 },
    { wch: 22 },
    { wch: 52 },
  ];
  XLSX.utils.book_append_sheet(wb, wsFindings, 'Flagged Findings');

  const vendorHeaders = [
    'Vendor Name',
    'Total Txns',
    'Total Value',
    'Flagged Txns',
    'Flagged Value',
    'High Alerts',
    'Medium Alerts',
    'Low Alerts',
    'Highest Priority',
    'Modules Triggered',
  ];
  const vendorRows = analysis.vendorRisks.map((v) => [
    v.vendorName,
    v.transactionCount,
    v.totalValue,
    v.flaggedCount,
    v.flaggedValue,
    v.highCount,
    v.mediumCount,
    v.lowCount,
    v.highestPriority,
    v.modulesTriggered.join('; '),
  ]);
  const wsVendors = XLSX.utils.aoa_to_sheet([vendorHeaders, ...vendorRows]);
  wsVendors['!cols'] = [
    { wch: 30 },
    { wch: 12 },
    { wch: 16 },
    { wch: 14 },
    { wch: 16 },
    { wch: 12 },
    { wch: 14 },
    { wch: 12 },
    { wch: 16 },
    { wch: 38 },
  ];
  XLSX.utils.book_append_sheet(wb, wsVendors, 'Vendor Risk Summary');

  const benfordRows: Array<Array<string | number>> = [
    ["BENFORD'S LAW FIRST-DIGIT & TWO-DIGIT ANALYSIS"],
    ['Applicable', analysis.benford.applicable ? 'Yes' : 'No'],
    ['Sample Size', analysis.benford.sampleSize],
    ['Sample Confidence', analysis.benford.confidenceLevel],
    ['Chi-Square Statistic', Number(analysis.benford.chiSquare.toFixed(3))],
    ['Critical Value (p=0.05, df=8)', analysis.benford.chiSquareCritical],
    ['Mean Absolute Deviation (MAD)', Number(analysis.benford.mad.toFixed(5))],
    ['Conformity Verdict', analysis.benford.conformityVerdict],
    ['Forensic Caveat', analysis.benford.disclaimer],
    [],
    ['Digit', 'Actual Count', 'Actual %', 'Benford Expected %', 'Deviation %', 'Z-Score', 'Statistically Significant'],
  ];
  analysis.benford.digits.forEach((d) => {
    benfordRows.push([
      d.digit,
      d.actualCount,
      Number(d.actualPct.toFixed(2)),
      Number(d.expectedPct.toFixed(2)),
      Number(d.deviationPct.toFixed(2)),
      Number(d.zScore.toFixed(2)),
      d.isSignificant ? 'Yes' : 'No',
    ]);
  });
  const wsBenford = XLSX.utils.aoa_to_sheet(benfordRows);
  wsBenford['!cols'] = [{ wch: 28 }, { wch: 14 }, { wch: 12 }, { wch: 20 }, { wch: 14 }, { wch: 12 }, { wch: 22 }];
  XLSX.utils.book_append_sheet(wb, wsBenford, 'Benford Analysis');

  if (aiReport) {
    const aiRows: Array<Array<string>> = [
      ['AI-ASSISTED FORENSIC INTERPRETATION (GEMINI)'],
      ['Generated At', new Date(aiReport.generatedAt).toLocaleString()],
      ['Model', aiReport.modelUsed],
      [],
      ['EXECUTIVE SUMMARY'],
      [aiReport.executiveSummary],
      [],
      ['SUSPICIOUS PATTERNS (FACTS VS ASSUMPTIONS VS HYPOTHESES)'],
      ['Pattern Title', 'Priority', 'Verified Facts', 'Analytical Assumptions', 'Investigation Hypothesis'],
    ];
    aiReport.suspiciousPatterns.forEach((p) => {
      aiRows.push([p.title, p.priority, p.facts, p.assumptions, p.hypothesis]);
    });
    aiRows.push([], ['CONTROL WEAKNESSES'], ['Control Area', 'Observation', 'Potential Impact']);
    aiReport.controlWeaknesses.forEach((c) => {
      aiRows.push([c.controlArea, c.observation, c.potentialImpact]);
    });
    aiRows.push(
      [],
      ['RECOMMENDED FORENSIC PROCEDURES'],
      ['Priority', 'Target Area', 'Audit Procedure', 'Supporting Documents']
    );
    aiReport.recommendedProcedures.forEach((r) => {
      aiRows.push([r.priority, r.targetArea, r.procedure, r.supportingDocuments.join('; ')]);
    });
    aiRows.push([], ['DISCLAIMER'], [aiReport.professionalDisclaimer]);

    const wsAi = XLSX.utils.aoa_to_sheet(aiRows);
    wsAi['!cols'] = [{ wch: 28 }, { wch: 14 }, { wch: 44 }, { wch: 38 }, { wch: 44 }];
    XLSX.utils.book_append_sheet(wb, wsAi, 'AI Investigation');
  }

  const flaggedSet = new Set(analysis.findings.map((f) => f.transactionId));
  const ledgerHeaders = [
    'Row',
    'Transaction ID',
    'Date',
    'Time',
    'Vendor Name',
    'Invoice Number',
    'Amount',
    'Payment Reference',
    'Description',
    'Forensic Status',
  ];
  const ledgerRows = transactions.map((t) => [
    t.rowIndex,
    t.transactionId,
    t.dateIso,
    t.timestamp ?? '',
    t.vendorName,
    t.invoiceNumber,
    t.amount,
    t.paymentReference,
    t.description,
    flaggedSet.has(t.transactionId) ? 'Flagged Indicator' : 'Clear',
  ]);
  const wsLedger = XLSX.utils.aoa_to_sheet([ledgerHeaders, ...ledgerRows]);
  wsLedger['!cols'] = [
    { wch: 8 },
    { wch: 14 },
    { wch: 12 },
    { wch: 10 },
    { wch: 28 },
    { wch: 16 },
    { wch: 14 },
    { wch: 16 },
    { wch: 36 },
    { wch: 18 },
  ];
  XLSX.utils.book_append_sheet(wb, wsLedger, 'Full Ledger');

  const outName = `Forensic_Investigation_${sanitizeFileSlug(analysis.datasetName)}.xlsx`;
  XLSX.writeFile(wb, outName);
}

export function exportPdfReport(
  analysis: ForensicAnalysisResult,
  settings: ForensicSettings,
  aiReport: AIInvestigationReport | null,
  dispositions: Record<string, FindingDisposition> = {}
) {
  const doc = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' });
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const cc = settings.currencyCode;

  const fmt = (n: number) => formatCurrency(n, cc).replace('₹', 'INR ');

  // Navy Header Banner
  doc.setFillColor(15, 23, 42);
  doc.rect(0, 0, pageWidth, 36, 'F');
  doc.setTextColor(255, 255, 255);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(17);
  doc.text('FINANCIAL FORENSICS INVESTIGATION REPORT', 14, 15);
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9.5);
  doc.setTextColor(148, 163, 184);
  doc.text(`${settings.firmName}  |  Ref: ${settings.engagementRef}`, 14, 22);
  doc.text(
    `Client: ${settings.clientEntity}  |  Lead Auditor: ${settings.auditorName}`,
    14,
    28
  );

  let y = 44;

  // Section 1: Executive Summary
  doc.setTextColor(15, 23, 42);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(12);
  doc.text('1. Executive Summary & Scope', 14, y);
  y += 4;

  const falsePosCount = Object.values(dispositions).filter(
    (d) => d.status === 'False Positive'
  ).length;
  const confirmedCount = Object.values(dispositions).filter(
    (d) => d.status === 'Confirmed Exception'
  ).length;

  autoTable(doc, {
    startY: y,
    theme: 'grid',
    headStyles: { fillColor: [30, 41, 59], textColor: 255, fontSize: 9 },
    bodyStyles: { fontSize: 8.5, textColor: [30, 41, 59] },
    head: [['Ledger Scope Metric', 'Verified Value', 'Risk & Disposition Breakdown', 'Count']],
    body: [
      ['Dataset Analysed', analysis.datasetName, 'High Priority Alerts', String(analysis.priorityCounts.High)],
      ['Total Transactions Analysed', String(analysis.totalTransactions), 'Medium Priority Alerts', String(analysis.priorityCounts.Medium)],
      ['Total Ledger Value', fmt(analysis.totalValue), 'Low Priority Alerts', String(analysis.priorityCounts.Low)],
      [
        'Flagged Transactions',
        `${analysis.suspiciousTransactionCount} (${((analysis.suspiciousTransactionCount / Math.max(1, analysis.totalTransactions)) * 100).toFixed(1)}%)`,
        'Confirmed / False Positive',
        `${confirmedCount} Confirmed / ${falsePosCount} Cleared`,
      ],
    ],
  });

  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 8;

  if (aiReport?.executiveSummary) {
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(10);
    doc.text('AI-Assisted Forensic Narrative Summary', 14, y);
    y += 5;
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(8.5);
    const lines = doc.splitTextToSize(aiReport.executiveSummary.replace(/₹/g, 'INR '), pageWidth - 28);
    doc.text(lines, 14, y);
    y += lines.length * 4.2 + 5;
  }

  // Embedded Visual Charts
  const moduleChartPng = renderModuleSummaryPng(analysis);
  const benfordChartPng = renderBenfordChartPng(analysis);

  if (moduleChartPng || benfordChartPng) {
    if (y > pageHeight - 95) {
      doc.addPage();
      y = 18;
    }
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(12);
    doc.text('2. Visual Forensic Analytics', 14, y);
    y += 5;
    if (moduleChartPng) {
      doc.addImage(moduleChartPng, 'PNG', 14, y, pageWidth - 28, 54);
      y += 58;
    }
    if (benfordChartPng) {
      if (y > pageHeight - 75) {
        doc.addPage();
        y = 18;
      }
      doc.addImage(benfordChartPng, 'PNG', 14, y, pageWidth - 28, 68);
      y += 74;
    }
  }

  // Section 3: Methodology & Thresholds
  if (y > pageHeight - 55) {
    doc.addPage();
    y = 18;
  }
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(12);
  doc.text('3. Deterministic Investigation Methodology & Thresholds', 14, y);
  y += 4;

  autoTable(doc, {
    startY: y,
    theme: 'striped',
    headStyles: { fillColor: [30, 41, 59], textColor: 255, fontSize: 8.5 },
    bodyStyles: { fontSize: 8, textColor: [30, 41, 59] },
    head: [['Forensic Module', 'Configured Parameter', 'Alerts Triggered']],
    body: [
      ['A. Duplicate Transaction Detection', `Vendor+Amt+Inv match; ${settings.duplicateDayWindow}-day payment window`, String(analysis.moduleCounts.duplicates)],
      ['B. Round & Unusual Amounts', `Multiple of ${fmt(settings.roundMultiple)}; >= ${settings.vendorOutlierMultiplier}x vendor median; Z >= ${settings.globalZScoreThreshold}`, String(analysis.moduleCounts.round_unusual)],
      ['C. Weekend & Unusual Timing', `Sat/Sun; outside ${settings.businessHoursStart}:00-${settings.businessHoursEnd}:00; last ${settings.monthEndWindowDays}d month-end`, String(analysis.moduleCounts.weekend_date)],
      ['D. Split Transaction Detection', `Approval limit ${fmt(settings.approvalThreshold)}; ${settings.splitWindowDays}-day rolling cluster`, String(analysis.moduleCounts.split_transactions)],
      [
        "E. Benford's Law First-Digit Test",
        analysis.benford.applicable
          ? `N=${analysis.benford.sampleSize}; Chi2=${analysis.benford.chiSquare.toFixed(2)}; MAD=${analysis.benford.mad.toFixed(4)}`
          : `Not applicable (N=${analysis.benford.sampleSize} < 30)`,
        `${analysis.moduleCounts.benford} sig. digit(s)`,
      ],
      [
        'F. Advanced Forensics (Fuzzy/Master/RSF/SSD/Rev)',
        `Fuzzy >= ${Math.round(settings.fuzzyVendorThreshold * 100)}%; RSF >= ${settings.rsfThreshold}x; Master KYC & Reversals`,
        String(analysis.moduleCounts.advanced_forensics),
      ],
    ],
  });

  y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 8;

  // Section 4: Flagged Transaction Schedule with Disposition Status
  if (analysis.findings.length > 0) {
    if (y > pageHeight - 55) {
      doc.addPage();
      y = 18;
    }
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(12);
    doc.text('4. Detailed Flagged Transaction Findings & Dispositions', 14, y);
    y += 4;

    autoTable(doc, {
      startY: y,
      theme: 'striped',
      headStyles: { fillColor: [30, 41, 59], textColor: 255, fontSize: 7.5 },
      bodyStyles: { fontSize: 7.2, textColor: [30, 41, 59], cellPadding: 2 },
      columnStyles: {
        0: { cellWidth: 16 },
        1: { cellWidth: 13 },
        2: { cellWidth: 20 },
        3: { cellWidth: 28 },
        4: { cellWidth: 22 },
        5: { cellWidth: 26 },
        6: { cellWidth: 57 },
      },
      head: [['Txn ID', 'Priority', 'Status', 'Vendor', 'Amount', 'Module', 'Explanation & Remark']],
      body: analysis.findings.slice(0, 65).map((f) => {
        const disp = dispositions[f.id];
        const status = disp?.status ?? 'Open';
        const note = disp?.remark ? `${f.explanation} [Remark: ${disp.remark}]` : f.explanation;
        return [
          f.transactionId,
          f.priority,
          status,
          f.vendorName,
          fmt(f.amount),
          f.moduleLabel,
          note.replace(/₹/g, 'INR '),
        ];
      }),
    });
    y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 8;
  }

  // Section 5: AI Recommended Procedures
  if (aiReport) {
    if (y > pageHeight - 55) {
      doc.addPage();
      y = 18;
    }
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(12);
    doc.text('5. Control Weaknesses & Recommended Forensic Procedures', 14, y);
    y += 4;

    autoTable(doc, {
      startY: y,
      theme: 'grid',
      headStyles: { fillColor: [37, 99, 235], textColor: 255, fontSize: 8 },
      bodyStyles: { fontSize: 7.8, textColor: [30, 41, 59] },
      head: [['Priority', 'Target Area', 'Recommended Forensic Procedure', 'Supporting Documents']],
      body: aiReport.recommendedProcedures.map((r) => [
        r.priority,
        r.targetArea,
        r.procedure.replace(/₹/g, 'INR '),
        r.supportingDocuments.join(', '),
      ]),
    });
    y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 8;
  }

  // Section 6: Limitations & Professional Disclaimer
  if (y > pageHeight - 40) {
    doc.addPage();
    y = 18;
  }
  doc.setDrawColor(203, 213, 225);
  doc.setFillColor(248, 250, 252);
  const disclaimerText = aiReport?.professionalDisclaimer || PROFESSIONAL_DISCLAIMER;
  const discLines = doc.splitTextToSize(disclaimerText.replace(/₹/g, 'INR '), pageWidth - 36);
  const boxHeight = discLines.length * 4 + 12;
  doc.rect(14, y, pageWidth - 28, boxHeight, 'FD');
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(9);
  doc.setTextColor(15, 23, 42);
  doc.text('Limitations & Chartered Accountant Professional Disclaimer', 18, y + 6);
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(7.8);
  doc.setTextColor(71, 85, 105);
  doc.text(discLines, 18, y + 11);

  const totalPages = doc.getNumberOfPages();
  for (let i = 1; i <= totalPages; i++) {
    doc.setPage(i);
    doc.setFontSize(7.5);
    doc.setTextColor(100, 116, 139);
    doc.text(
      `Veritas Forensics  ·  ${settings.engagementRef}  ·  Page ${i} of ${totalPages}`,
      14,
      pageHeight - 8
    );
  }

  const outName = `Forensic_Report_${sanitizeFileSlug(analysis.datasetName)}.pdf`;
  doc.save(outName);
}
