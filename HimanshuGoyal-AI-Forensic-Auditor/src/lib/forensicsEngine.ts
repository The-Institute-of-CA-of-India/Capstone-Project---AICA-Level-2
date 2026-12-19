import type {
  BenfordAnalysisResult,
  BenfordDigitStat,
  BenfordTwoDigitStat,
  CurrencyCode,
  ForensicAnalysisResult,
  ForensicFinding,
  ForensicModuleId,
  ForensicSettings,
  MasterEntityRecord,
  RelativeSizeFactorStat,
  RiskPriority,
  SplitClusterSummary,
  TransactionRecord,
  VendorRiskSummary,
} from '../types/forensics.ts';

export function formatCurrency(amount: number, currency: CurrencyCode = 'INR'): string {
  const localeMap: Record<CurrencyCode, string> = {
    INR: 'en-IN',
    USD: 'en-US',
    EUR: 'de-DE',
    GBP: 'en-GB',
  };
  return new Intl.NumberFormat(localeMap[currency], {
    style: 'currency',
    currency,
    maximumFractionDigits: amount % 1 === 0 ? 0 : 2,
  }).format(amount);
}

function daysBetween(isoA: string, isoB: string): number {
  const a = Date.parse(`${isoA}T00:00:00Z`);
  const b = Date.parse(`${isoB}T00:00:00Z`);
  return Math.round(Math.abs(b - a) / 86400000);
}

function median(values: number[]): number {
  if (values.length === 0) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 0 ? (sorted[mid - 1] + sorted[mid]) / 2 : sorted[mid];
}

function meanAndStdDev(values: number[]): { mean: number; stdDev: number } {
  if (values.length === 0) return { mean: 0, stdDev: 0 };
  const mean = values.reduce((acc, v) => acc + v, 0) / values.length;
  if (values.length < 2) return { mean, stdDev: 0 };
  const variance =
    values.reduce((acc, v) => acc + (v - mean) * (v - mean), 0) / (values.length - 1);
  return { mean, stdDev: Math.sqrt(variance) };
}

function invoiceStem(inv: string): string {
  return inv
    .toUpperCase()
    .replace(/[-_/]?(REV|R\d+|A|B|COPY|DUP)$/i, '')
    .replace(/[^A-Z0-9]/g, '');
}

// Levenshtein similarity (0..1) for disguised vendor detection
function normalizeLegalName(name: string): string {
  return name
    .toLowerCase()
    .replace(/\b(pvt|private|ltd|limited|llp|inc|corp|co|company|associates|enterprises)\b/g, '')
    .replace(/[^a-z0-9\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function levenshtein(a: string, b: string): number {
  const m = a.length;
  const n = b.length;
  if (m === 0) return n;
  if (n === 0) return m;
  const dp: number[] = Array.from({ length: n + 1 }, (_, i) => i);
  for (let i = 1; i <= m; i++) {
    let prev = dp[0];
    dp[0] = i;
    for (let j = 1; j <= n; j++) {
      const temp = dp[j];
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      dp[j] = Math.min(dp[j] + 1, dp[j - 1] + 1, prev + cost);
      prev = temp;
    }
  }
  return dp[n];
}

function stringSimilarity(a: string, b: string): number {
  const na = normalizeLegalName(a);
  const nb = normalizeLegalName(b);
  if (!na || !nb) return 0;
  if (na === nb) return 1;
  const maxLen = Math.max(na.length, nb.length);
  return 1 - levenshtein(na, nb) / maxLen;
}

// ============================================================================
// MODULE A: DUPLICATE TRANSACTION DETECTION
// ============================================================================
function detectDuplicates(
  txns: TransactionRecord[],
  settings: ForensicSettings
): ForensicFinding[] {
  const findings: ForensicFinding[] = [];
  const flaggedPairs = new Set<string>();

  const comboMap = new Map<string, TransactionRecord[]>();
  txns.forEach((t) => {
    if (!t.normalizedInvoice) return;
    const key = `${t.normalizedVendor}|${t.amount.toFixed(2)}|${t.normalizedInvoice}`;
    const arr = comboMap.get(key) ?? [];
    arr.push(t);
    comboMap.set(key, arr);
  });

  comboMap.forEach((group) => {
    if (group.length > 1) {
      const ids = group.map((g) => g.transactionId);
      group.forEach((t, idx) => {
        const peers = ids.filter((id) => id !== t.transactionId);
        flaggedPairs.add(`combo:${t.transactionId}`);
        findings.push({
          id: `DUP-COMBO-${t.transactionId}-${idx}`,
          module: 'duplicates',
          moduleLabel: 'Duplicate Transactions',
          subType: 'Exact Vendor + Amount + Invoice Match',
          priority: 'High',
          transactionId: t.transactionId,
          dateIso: t.dateIso,
          timestamp: t.timestamp,
          vendorName: t.vendorName,
          invoiceNumber: t.invoiceNumber,
          amount: t.amount,
          description: t.description,
          paymentReference: t.paymentReference,
          explanation: `Identical vendor "${t.vendorName}", invoice "${t.invoiceNumber}", and amount (${formatCurrency(
            t.amount,
            settings.currencyCode
          )}) appears ${group.length} times (${ids.join(', ')}). Strong indicator of duplicate posting or double disbursement.`,
          metricLabel: `${group.length}x Exact Match`,
          relatedTransactionIds: peers,
        });
      });
    }
  });

  const invMap = new Map<string, TransactionRecord[]>();
  txns.forEach((t) => {
    if (!t.normalizedInvoice) return;
    const arr = invMap.get(t.normalizedInvoice) ?? [];
    arr.push(t);
    invMap.set(t.normalizedInvoice, arr);
  });

  invMap.forEach((group) => {
    if (group.length > 1) {
      const allSameCombo = group.every((g) => flaggedPairs.has(`combo:${g.transactionId}`));
      if (allSameCombo) return;
      const ids = group.map((g) => g.transactionId);
      group.forEach((t, idx) => {
        if (flaggedPairs.has(`combo:${t.transactionId}`)) return;
        const peers = ids.filter((id) => id !== t.transactionId);
        flaggedPairs.add(`inv:${t.transactionId}`);
        findings.push({
          id: `DUP-INV-${t.transactionId}-${idx}`,
          module: 'duplicates',
          moduleLabel: 'Duplicate Transactions',
          subType: 'Duplicate Invoice Number',
          priority: 'High',
          transactionId: t.transactionId,
          dateIso: t.dateIso,
          timestamp: t.timestamp,
          vendorName: t.vendorName,
          invoiceNumber: t.invoiceNumber,
          amount: t.amount,
          description: t.description,
          paymentReference: t.paymentReference,
          explanation: `Invoice number "${t.invoiceNumber}" appears ${group.length} times across transactions ${ids.join(
            ', '
          )}. Indicates potential invoice reuse or re-submission.`,
          metricLabel: `Invoice Reused (${group.length}x)`,
          relatedTransactionIds: peers,
        });
      });
    }
  });

  const vendorAmtMap = new Map<string, TransactionRecord[]>();
  txns.forEach((t) => {
    const key = `${t.normalizedVendor}|${t.amount.toFixed(2)}`;
    const arr = vendorAmtMap.get(key) ?? [];
    arr.push(t);
    vendorAmtMap.set(key, arr);
  });

  vendorAmtMap.forEach((group) => {
    if (group.length < 2) return;
    const sorted = [...group].sort((a, b) => a.dateIso.localeCompare(b.dateIso));
    for (let i = 0; i < sorted.length; i++) {
      const a = sorted[i];
      if (flaggedPairs.has(`combo:${a.transactionId}`) || flaggedPairs.has(`inv:${a.transactionId}`)) {
        continue;
      }
      const nearPeers: TransactionRecord[] = [];
      for (let j = 0; j < sorted.length; j++) {
        if (i === j) continue;
        const b = sorted[j];
        if (daysBetween(a.dateIso, b.dateIso) <= settings.duplicateDayWindow) {
          nearPeers.push(b);
        }
      }
      if (nearPeers.length > 0) {
        const peerIds = nearPeers.map((p) => p.transactionId);
        const similarStem = nearPeers.some(
          (p) =>
            a.normalizedInvoice &&
            p.normalizedInvoice &&
            invoiceStem(a.normalizedInvoice) === invoiceStem(p.normalizedInvoice)
        );
        findings.push({
          id: `DUP-PAY-${a.transactionId}`,
          module: 'duplicates',
          moduleLabel: 'Duplicate Transactions',
          subType: similarStem
            ? 'Potential Duplicate Payment (Altered Invoice Suffix)'
            : 'Potential Duplicate Payment (Same Vendor & Amount)',
          priority: similarStem ? 'High' : 'Medium',
          transactionId: a.transactionId,
          dateIso: a.dateIso,
          timestamp: a.timestamp,
          vendorName: a.vendorName,
          invoiceNumber: a.invoiceNumber,
          amount: a.amount,
          description: a.description,
          paymentReference: a.paymentReference,
          explanation: `Same vendor "${a.vendorName}" paid identical amount ${formatCurrency(
            a.amount,
            settings.currencyCode
          )} within ${settings.duplicateDayWindow} days (matching ${peerIds.join(', ')}${
            similarStem ? '; invoice stems match with suffix alteration' : ''
          }).`,
          metricLabel: `${daysBetween(a.dateIso, nearPeers[0].dateIso)}d gap`,
          relatedTransactionIds: peerIds,
        });
      }
    }
  });

  return findings;
}

// ============================================================================
// MODULE B: ROUND FIGURE & UNUSUAL AMOUNT DETECTION
// ============================================================================
function detectRoundAndUnusualAmounts(
  txns: TransactionRecord[],
  settings: ForensicSettings
): ForensicFinding[] {
  const findings: ForensicFinding[] = [];
  const allAmounts = txns.map((t) => t.amount);
  const { mean: globalMean, stdDev: globalStd } = meanAndStdDev(allAmounts);

  const vendorTxns = new Map<string, TransactionRecord[]>();
  txns.forEach((t) => {
    const arr = vendorTxns.get(t.normalizedVendor) ?? [];
    arr.push(t);
    vendorTxns.set(t.normalizedVendor, arr);
  });

  txns.forEach((t) => {
    const isRound =
      t.amount >= settings.minRoundAmount &&
      settings.roundMultiple > 0 &&
      Math.abs(t.amount % settings.roundMultiple) < 0.001;

    if (isRound) {
      const isHundredK = t.amount >= 100000 && t.amount % 100000 === 0;
      const priority: RiskPriority = isHundredK ? 'Medium' : 'Low';
      findings.push({
        id: `RND-${t.transactionId}`,
        module: 'round_unusual',
        moduleLabel: 'Round & Unusual Amounts',
        subType: isHundredK ? 'Large Exact Round Figure (100k Multiple)' : 'Round Figure Transaction',
        priority,
        transactionId: t.transactionId,
        dateIso: t.dateIso,
        timestamp: t.timestamp,
        vendorName: t.vendorName,
        invoiceNumber: t.invoiceNumber,
        amount: t.amount,
        description: t.description,
        paymentReference: t.paymentReference,
        explanation: `Amount ${formatCurrency(
          t.amount,
          settings.currencyCode
        )} is an exact multiple of ${formatCurrency(
          isHundredK ? 100000 : settings.roundMultiple,
          settings.currencyCode
        )}. Genuine commercial invoices with taxes/quantities rarely settle on exact round figures; verify underlying itemized bills.`,
        metricLabel: `Multiple of ${formatCurrency(settings.roundMultiple, settings.currencyCode)}`,
        relatedTransactionIds: [],
      });
    }

    const vGroup = vendorTxns.get(t.normalizedVendor) ?? [];
    let flaggedAsVendorOutlier = false;
    if (vGroup.length >= 3) {
      const peerAmounts = vGroup
        .filter((p) => p.transactionId !== t.transactionId)
        .map((p) => p.amount);
      const peerMed = median(peerAmounts);
      const ratio = peerMed > 0 ? t.amount / peerMed : 0;
      if (peerMed > 0 && ratio >= settings.vendorOutlierMultiplier) {
        flaggedAsVendorOutlier = true;
        findings.push({
          id: `VOUT-${t.transactionId}`,
          module: 'round_unusual',
          moduleLabel: 'Round & Unusual Amounts',
          subType: 'Vendor Historical Pattern Outlier',
          priority: ratio >= settings.vendorOutlierMultiplier * 2 ? 'High' : 'Medium',
          transactionId: t.transactionId,
          dateIso: t.dateIso,
          timestamp: t.timestamp,
          vendorName: t.vendorName,
          invoiceNumber: t.invoiceNumber,
          amount: t.amount,
          description: t.description,
          paymentReference: t.paymentReference,
          explanation: `Transaction amount ${formatCurrency(
            t.amount,
            settings.currencyCode
          )} is ${ratio.toFixed(1)}x higher than "${t.vendorName}" historical median of ${formatCurrency(
            peerMed,
            settings.currencyCode
          )} across ${vGroup.length} transactions.`,
          metricLabel: `${ratio.toFixed(1)}x Vendor Median`,
          relatedTransactionIds: vGroup
            .filter((p) => p.transactionId !== t.transactionId)
            .slice(0, 5)
            .map((p) => p.transactionId),
        });
      }
    }

    if (globalStd > 0 && txns.length >= 10) {
      const z = (t.amount - globalMean) / globalStd;
      if (z >= settings.globalZScoreThreshold && !flaggedAsVendorOutlier) {
        findings.push({
          id: `GOUT-${t.transactionId}`,
          module: 'round_unusual',
          moduleLabel: 'Round & Unusual Amounts',
          subType: 'Global Statistical Outlier',
          priority: z >= settings.globalZScoreThreshold + 1 ? 'High' : 'Medium',
          transactionId: t.transactionId,
          dateIso: t.dateIso,
          timestamp: t.timestamp,
          vendorName: t.vendorName,
          invoiceNumber: t.invoiceNumber,
          amount: t.amount,
          description: t.description,
          paymentReference: t.paymentReference,
          explanation: `Transaction amount ${formatCurrency(
            t.amount,
            settings.currencyCode
          )} has a ledger-wide Z-score of ${z.toFixed(2)} (ledger mean ${formatCurrency(
            globalMean,
            settings.currencyCode
          )}, threshold Z >= ${settings.globalZScoreThreshold}).`,
          metricLabel: `Z = ${z.toFixed(2)}`,
          relatedTransactionIds: [],
        });
      }
    }
  });

  return findings;
}

// ============================================================================
// MODULE C: WEEKEND, AFTER-HOURS & UNUSUAL DATE ANALYSIS
// ============================================================================
function detectWeekendAndUnusualDates(
  txns: TransactionRecord[],
  settings: ForensicSettings
): ForensicFinding[] {
  const findings: ForensicFinding[] = [];
  const ledgerMedian = median(txns.map((t) => t.amount));

  txns.forEach((t) => {
    const [yStr, mStr, dStr] = t.dateIso.split('-');
    const y = Number(yStr);
    const m = Number(mStr);
    const d = Number(dStr);
    const utcDate = new Date(Date.UTC(y, m - 1, d));
    const dayOfWeek = utcDate.getUTCDay();
    const dayName = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'][
      dayOfWeek
    ];

    const isWeekend = dayOfWeek === 0 || dayOfWeek === 6;

    let isAfterHours = false;
    if (t.timestamp) {
      const parts = t.timestamp.split(':');
      const hourNum = Number(parts[0]);
      const minNum = Number(parts[1] ?? 0);
      if (
        hourNum < settings.businessHoursStart ||
        hourNum > settings.businessHoursEnd ||
        (hourNum === settings.businessHoursEnd && minNum > 0)
      ) {
        isAfterHours = true;
      }
    }

    const daysInMonth = new Date(Date.UTC(y, m, 0)).getUTCDate();
    const daysFromMonthEnd = daysInMonth - d;
    const isMonthEnd = daysFromMonthEnd < settings.monthEndWindowDays;
    const isFiscalYearEnd = (m === 3 || m === 12) && daysFromMonthEnd <= 2;

    const reasons: string[] = [];
    let subType = '';
    let priority: RiskPriority = 'Low';

    if (isWeekend) reasons.push(`posted on a weekend (${dayName})`);
    if (isAfterHours) {
      reasons.push(
        `recorded outside business hours (${t.timestamp}; normal ${settings.businessHoursStart}:00–${settings.businessHoursEnd}:00)`
      );
    }
    if (isFiscalYearEnd && t.amount >= ledgerMedian) {
      reasons.push(`high-value fiscal year-end posting (${t.dateIso}, above ledger median)`);
    } else if (isMonthEnd && t.amount >= ledgerMedian * 2) {
      reasons.push(
        `elevated month-end transaction (${
          daysFromMonthEnd === 0 ? 'last day' : `${daysFromMonthEnd}d before month-end`
        })`
      );
    }

    if (reasons.length === 0) return;

    if (isWeekend && isAfterHours) {
      subType = 'Weekend & After-Hours Posting';
      priority = 'High';
    } else if (isFiscalYearEnd && isAfterHours) {
      subType = 'Year-End After-Hours Posting';
      priority = 'High';
    } else if (isWeekend) {
      subType = `Weekend Posting (${dayName})`;
      priority = t.amount >= ledgerMedian * 1.5 ? 'Medium' : 'Low';
    } else if (isAfterHours) {
      subType = 'After-Hours Posting';
      priority = 'Medium';
    } else if (isFiscalYearEnd) {
      subType = 'Fiscal Year-End High-Value Posting';
      priority = 'Medium';
    } else {
      subType = 'Month-End Elevated Posting';
      priority = 'Low';
    }

    findings.push({
      id: `DATE-${t.transactionId}`,
      module: 'weekend_date',
      moduleLabel: 'Weekend & Date Timing',
      subType,
      priority,
      transactionId: t.transactionId,
      dateIso: t.dateIso,
      timestamp: t.timestamp,
      vendorName: t.vendorName,
      invoiceNumber: t.invoiceNumber,
      amount: t.amount,
      description: t.description,
      paymentReference: t.paymentReference,
      explanation: `Transaction was ${reasons.join(' and ')}. Non-standard posting windows can indicate bypassed review queues, manual overrides, or period-end window dressing.`,
      metricLabel: isAfterHours && t.timestamp ? `${dayName.slice(0, 3)} ${t.timestamp.slice(0, 5)}` : dayName,
      relatedTransactionIds: [],
    });
  });

  return findings;
}

// ============================================================================
// MODULE D: SPLIT TRANSACTION DETECTION
// ============================================================================
function detectSplitTransactions(
  txns: TransactionRecord[],
  settings: ForensicSettings
): { findings: ForensicFinding[]; clusters: SplitClusterSummary[] } {
  const findings: ForensicFinding[] = [];
  const clusters: SplitClusterSummary[] = [];

  const threshold = settings.approvalThreshold;
  const nearFloor = threshold * settings.nearThresholdPct;

  const vendorMap = new Map<string, TransactionRecord[]>();
  txns.forEach((t) => {
    const arr = vendorMap.get(t.normalizedVendor) ?? [];
    arr.push(t);
    vendorMap.set(t.normalizedVendor, arr);
  });

  let clusterSeq = 1;

  vendorMap.forEach((vTxns) => {
    const belowThreshold = vTxns
      .filter((t) => t.amount > 0 && t.amount < threshold)
      .sort((a, b) => a.dateIso.localeCompare(b.dateIso));

    if (belowThreshold.length < 2) return;

    let i = 0;
    while (i < belowThreshold.length) {
      const start = belowThreshold[i];
      const windowGroup: TransactionRecord[] = [start];
      let j = i + 1;
      while (j < belowThreshold.length) {
        const candidate = belowThreshold[j];
        if (daysBetween(start.dateIso, candidate.dateIso) <= settings.splitWindowDays) {
          windowGroup.push(candidate);
          j++;
        } else {
          break;
        }
      }

      if (windowGroup.length >= 2) {
        const cumulative = windowGroup.reduce((sum, x) => sum + x.amount, 0);
        const nearCount = windowGroup.filter((x) => x.amount >= nearFloor).length;

        const breachesThreshold = cumulative >= threshold;
        const strongPattern =
          nearCount >= 2 ||
          (windowGroup.length >= 3 && cumulative >= threshold) ||
          (nearCount >= 1 && cumulative >= threshold * 1.15);

        if (breachesThreshold && strongPattern) {
          const clusterId = `SPLIT-${clusterSeq++}`;
          const startDate = windowGroup[0].dateIso;
          const endDate = windowGroup[windowGroup.length - 1].dateIso;
          const daySpan = daysBetween(startDate, endDate);
          const txnIds = windowGroup.map((w) => w.transactionId);
          const priority: RiskPriority =
            nearCount >= 2 || cumulative >= threshold * 2 ? 'High' : 'Medium';

          const explanation = `${windowGroup.length} sub-threshold payments to "${
            start.vendorName
          }" within ${daySpan} day(s) (${startDate} to ${endDate}) total ${formatCurrency(
            cumulative,
            settings.currencyCode
          )}, exceeding the ${formatCurrency(
            threshold,
            settings.currencyCode
          )} approval limit (${((cumulative / threshold) * 100).toFixed(0)}% of threshold; ${nearCount} payment(s) within ${Math.round(
            (1 - settings.nearThresholdPct) * 100
          )}% below limit). Potential approval-control circumvention.`;

          clusters.push({
            clusterId,
            vendorName: start.vendorName,
            startDate,
            endDate,
            daySpan,
            transactionIds: txnIds,
            amounts: windowGroup.map((w) => w.amount),
            cumulativeTotal: cumulative,
            threshold,
            nearThresholdCount: nearCount,
            priority,
            explanation,
          });

          windowGroup.forEach((t) => {
            findings.push({
              id: `${clusterId}-${t.transactionId}`,
              module: 'split_transactions',
              moduleLabel: 'Split Transactions',
              subType:
                nearCount >= 2
                  ? 'Near-Threshold Split Cluster'
                  : 'Cumulative Approval Circumvention Indicator',
              priority,
              transactionId: t.transactionId,
              dateIso: t.dateIso,
              timestamp: t.timestamp,
              vendorName: t.vendorName,
              invoiceNumber: t.invoiceNumber,
              amount: t.amount,
              description: t.description,
              paymentReference: t.paymentReference,
              explanation,
              metricLabel: `Cluster ${formatCurrency(cumulative, settings.currencyCode)} (${windowGroup.length} txns)`,
              relatedTransactionIds: txnIds.filter((id) => id !== t.transactionId),
              clusterTotal: cumulative,
            });
          });

          i = j;
          continue;
        }
      }
      i++;
    }
  });

  return { findings, clusters };
}

// ============================================================================
// MODULE E: BENFORD'S LAW (FIRST-DIGIT & FIRST-TWO-DIGIT)
// ============================================================================
function extractFirstDigit(amount: number): number | null {
  if (!Number.isFinite(amount) || amount < 1) return null;
  const d = Number(amount.toExponential()[0]);
  return d >= 1 && d <= 9 ? d : null;
}

function extractFirstTwoDigits(amount: number): number | null {
  if (!Number.isFinite(amount) || amount < 10) return null;
  const digitsOnly = String(Math.floor(amount)).replace(/^0+/, '');
  if (digitsOnly.length < 2) return null;
  const val = Number(digitsOnly.slice(0, 2));
  return val >= 10 && val <= 99 ? val : null;
}

function analyzeBenfordsLaw(txns: TransactionRecord[]): BenfordAnalysisResult {
  const validAmounts = txns.map((t) => t.amount).filter((a) => Number.isFinite(a) && a >= 1);
  const n = validAmounts.length;

  const disclaimer =
    "Benford's Law deviations indicate statistical non-conformity—not proof of fraud. Legitimate fixed pricing, statutory fees, capped allowances, or small sample sizes frequently produce deviations.";

  if (n < 30) {
    return {
      applicable: false,
      sampleSize: n,
      confidenceLevel: 'Insufficient',
      chiSquare: 0,
      chiSquareCritical: 15.507,
      mad: 0,
      conformityVerdict: 'Not Applicable (Sample < 30)',
      digits: [],
      twoDigitApplicable: false,
      topTwoDigitSpikes: [],
      disclaimer,
      reasonIfNotApplicable: `Dataset contains only ${n} positive transactions. At least 30 transactions (ideally >= 100) are required before Benford's first-digit distribution yields meaningful statistical signals.`,
    };
  }

  const counts = new Array(10).fill(0);
  validAmounts.forEach((amt) => {
    const d = extractFirstDigit(amt);
    if (d !== null) counts[d]++;
  });

  let chiSquare = 0;
  let absDevSum = 0;
  const digits: BenfordDigitStat[] = [];

  for (let d = 1; d <= 9; d++) {
    const expectedProb = Math.log10(1 + 1 / d);
    const expectedPct = expectedProb * 100;
    const expectedCount = n * expectedProb;
    const actualCount = counts[d];
    const actualPct = (actualCount / n) * 100;
    const deviationPct = actualPct - expectedPct;

    chiSquare += Math.pow(actualCount - expectedCount, 2) / expectedCount;
    absDevSum += Math.abs(actualCount / n - expectedProb);

    const se = Math.sqrt((expectedProb * (1 - expectedProb)) / n);
    const continuityCorrection = 1 / (2 * n);
    const rawDiff = Math.abs(actualCount / n - expectedProb);
    const zScore = se > 0 ? Math.max(0, rawDiff - continuityCorrection) / se : 0;

    digits.push({
      digit: d,
      actualCount,
      actualPct,
      expectedPct,
      expectedCount,
      deviationPct,
      zScore,
      isSignificant: zScore > 1.96,
    });
  }

  const mad = absDevSum / 9;
  let conformityVerdict = 'Close Conformity';
  if (mad > 0.015) conformityVerdict = 'Nonconformity (Material Deviation)';
  else if (mad > 0.012) conformityVerdict = 'Marginally Acceptable Conformity';
  else if (mad > 0.006) conformityVerdict = 'Acceptable Conformity';

  let confidenceLevel: BenfordAnalysisResult['confidenceLevel'] = 'Low';
  if (n >= 500) confidenceLevel = 'High';
  else if (n >= 100) confidenceLevel = 'Moderate';

  // First-Two-Digit (10..99) analysis
  const twoDigitApplicable = n >= 50;
  const topTwoDigitSpikes: BenfordTwoDigitStat[] = [];
  if (twoDigitApplicable) {
    const twoCounts = new Array(100).fill(0);
    let twoN = 0;
    validAmounts.forEach((amt) => {
      const p = extractFirstTwoDigits(amt);
      if (p !== null) {
        twoCounts[p]++;
        twoN++;
      }
    });
    if (twoN >= 50) {
      const stats: BenfordTwoDigitStat[] = [];
      for (let p = 10; p <= 99; p++) {
        const expectedProb = Math.log10(1 + 1 / p);
        const actualCount = twoCounts[p];
        const actualPct = (actualCount / twoN) * 100;
        const expectedPct = expectedProb * 100;
        const se = Math.sqrt((expectedProb * (1 - expectedProb)) / twoN);
        const zScore =
          se > 0
            ? Math.max(0, Math.abs(actualCount / twoN - expectedProb) - 1 / (2 * twoN)) / se
            : 0;
        if (actualCount >= 2 && actualPct > expectedPct) {
          stats.push({
            prefix: p,
            actualCount,
            actualPct,
            expectedPct,
            zScore,
            isSignificant: zScore > 1.96,
          });
        }
      }
      stats.sort((a, b) => b.zScore - a.zScore || b.actualCount - a.actualCount);
      topTwoDigitSpikes.push(...stats.slice(0, 12));
    }
  }

  return {
    applicable: true,
    sampleSize: n,
    confidenceLevel,
    chiSquare,
    chiSquareCritical: 15.507,
    mad,
    conformityVerdict,
    digits,
    twoDigitApplicable,
    topTwoDigitSpikes,
    disclaimer,
  };
}

// ============================================================================
// MODULE G (ADVANCED FORENSICS): FUZZY VENDOR, MASTER CROSS-CHECK, RSF, SSD, REVERSALS
// ============================================================================
function detectAdvancedForensics(
  txns: TransactionRecord[],
  creditReversals: TransactionRecord[],
  masterRecords: MasterEntityRecord[],
  settings: ForensicSettings
): { findings: ForensicFinding[]; rsfStats: RelativeSizeFactorStat[] } {
  const findings: ForensicFinding[] = [];
  const rsfStats: RelativeSizeFactorStat[] = [];

  // 1. Fuzzy Disguised Vendor Detection
  const distinctVendors = Array.from(new Set(txns.map((t) => t.vendorName)));
  const vendorTxnsMap = new Map<string, TransactionRecord[]>();
  txns.forEach((t) => {
    const arr = vendorTxnsMap.get(t.vendorName) ?? [];
    arr.push(t);
    vendorTxnsMap.set(t.vendorName, arr);
  });

  const fuzzyPaired = new Set<string>();
  for (let i = 0; i < distinctVendors.length; i++) {
    for (let j = i + 1; j < distinctVendors.length; j++) {
      const vA = distinctVendors[i];
      const vB = distinctVendors[j];
      const sim = stringSimilarity(vA, vB);
      if (sim >= settings.fuzzyVendorThreshold && sim < 1.0) {
        const listA = vendorTxnsMap.get(vA) ?? [];
        const listB = vendorTxnsMap.get(vB) ?? [];
        const keyPair = [vA, vB].sort().join('|');
        if (fuzzyPaired.has(keyPair)) continue;
        fuzzyPaired.add(keyPair);

        // Flag the smaller-count spelling variant (or first txn of each)
        const targetList = listB.length <= listA.length ? listB : listA;
        const peerList = listB.length <= listA.length ? listA : listB;
        const peerName = peerList[0]?.vendorName ?? vA;
        targetList.forEach((t) => {
          findings.push({
            id: `FUZZY-${t.transactionId}`,
            module: 'advanced_forensics',
            moduleLabel: 'Advanced Forensics',
            subType: 'Fuzzy / Disguised Vendor Variant',
            priority: 'High',
            transactionId: t.transactionId,
            dateIso: t.dateIso,
            timestamp: t.timestamp,
            vendorName: t.vendorName,
            invoiceNumber: t.invoiceNumber,
            amount: t.amount,
            description: t.description,
            paymentReference: t.paymentReference,
            explanation: `Vendor name "${t.vendorName}" shares ${(sim * 100).toFixed(
              0
            )}% lexical similarity with "${peerName}" (${peerList.length} txns). Disguised spelling variants can evade vendor-level duplicate and split-limit controls.`,
            metricLabel: `${(sim * 100).toFixed(0)}% Name Match`,
            relatedTransactionIds: peerList.slice(0, 4).map((p) => p.transactionId),
          });
        });
      }
    }
  }

  // 2. Vendor & Employee Master Cross-Check (Shared Bank, Tax ID, Phone, Address)
  if (masterRecords.length > 0) {
    const checkSharedAttribute = (
      attrName: string,
      extractor: (m: MasterEntityRecord) => string | undefined
    ) => {
      const attrMap = new Map<string, MasterEntityRecord[]>();
      masterRecords.forEach((m) => {
        const raw = extractor(m);
        if (!raw) return;
        const norm = raw.toLowerCase().replace(/[^a-z0-9]/g, '');
        if (norm.length < 5) return;
        const arr = attrMap.get(norm) ?? [];
        arr.push(m);
        attrMap.set(norm, arr);
      });

      attrMap.forEach((group, normVal) => {
        if (group.length < 2) return;
        const hasEmployee = group.some((g) => g.entityType === 'Employee');
        const vendorMembers = group.filter((g) => g.entityType === 'Vendor');
        if (vendorMembers.length === 0) return;

        vendorMembers.forEach((vm) => {
          const matchingTxns = txns.filter(
            (t) =>
              t.normalizedVendor === vm.name.toLowerCase().replace(/\s+/g, ' ')
          );
          if (matchingTxns.length === 0) return;
          const otherNames = group
            .filter((g) => g.name !== vm.name)
            .map((g) => `${g.name} (${g.entityType})`);
          const representative = matchingTxns[matchingTxns.length - 1];
          findings.push({
            id: `MASTER-${attrName}-${representative.transactionId}-${normVal.slice(0, 6)}`,
            module: 'advanced_forensics',
            moduleLabel: 'Advanced Forensics',
            subType: hasEmployee
              ? `Conflict of Interest (Vendor-Employee Shared ${attrName})`
              : `Shell / Common-Control Indicator (Shared ${attrName})`,
            priority: 'High',
            transactionId: representative.transactionId,
            dateIso: representative.dateIso,
            timestamp: representative.timestamp,
            vendorName: representative.vendorName,
            invoiceNumber: representative.invoiceNumber,
            amount: representative.amount,
            description: representative.description,
            paymentReference: representative.paymentReference,
            explanation: `Master file cross-check indicates "${vm.name}" (${matchingTxns.length} ledger txns) shares ${attrName} ("${
              extractor(vm) ?? ''
            }") with ${otherNames.join(', ')}. Requires KYC, beneficial ownership, and related-party disclosure verification.`,
            metricLabel: `Shared ${attrName}`,
            relatedTransactionIds: matchingTxns.slice(0, 4).map((m) => m.transactionId),
          });
        });
      });
    };

    checkSharedAttribute('Bank Account', (m) => m.bankAccount);
    checkSharedAttribute('Tax/PAN/GSTIN', (m) => m.taxId);
    checkSharedAttribute('Phone', (m) => m.phone);
    checkSharedAttribute('Address', (m) => m.address);
  }

  // 3. Relative Size Factor (RSF = Largest / Second-Largest) per Vendor
  vendorTxnsMap.forEach((vTxns, vendorName) => {
    if (vTxns.length < 3) return;
    const sorted = [...vTxns].sort((a, b) => b.amount - a.amount);
    const largest = sorted[0];
    const second = sorted[1];
    if (second.amount <= 0) return;
    const ratio = largest.amount / second.amount;
    const flagged = ratio >= settings.rsfThreshold;
    rsfStats.push({
      vendorName,
      transactionCount: vTxns.length,
      largestAmount: largest.amount,
      largestTxnId: largest.transactionId,
      secondLargestAmount: second.amount,
      rsfRatio: ratio,
      flagged,
    });

    if (flagged) {
      findings.push({
        id: `RSF-${largest.transactionId}`,
        module: 'advanced_forensics',
        moduleLabel: 'Advanced Forensics',
        subType: 'Relative Size Factor (RSF) Spike',
        priority: ratio >= settings.rsfThreshold * 2 ? 'High' : 'Medium',
        transactionId: largest.transactionId,
        dateIso: largest.dateIso,
        timestamp: largest.timestamp,
        vendorName: largest.vendorName,
        invoiceNumber: largest.invoiceNumber,
        amount: largest.amount,
        description: largest.description,
        paymentReference: largest.paymentReference,
        explanation: `Largest payment to "${vendorName}" (${formatCurrency(
          largest.amount,
          settings.currencyCode
        )}) is ${ratio.toFixed(2)}x its second-largest invoice (${formatCurrency(
          second.amount,
          settings.currencyCode
        )}), exceeding the RSF threshold of ${settings.rsfThreshold}x.`,
        metricLabel: `RSF = ${ratio.toFixed(2)}x`,
        relatedTransactionIds: [second.transactionId],
      });
    }
  });
  rsfStats.sort((a, b) => b.rsfRatio - a.rsfRatio);

  // 4. Same-Same-Different (SSD): Same Date + Same Amount across Different Vendors
  const ssdMap = new Map<string, TransactionRecord[]>();
  txns.forEach((t) => {
    if (t.amount < 10000) return;
    const key = `${t.dateIso}|${t.amount.toFixed(2)}`;
    const arr = ssdMap.get(key) ?? [];
    arr.push(t);
    ssdMap.set(key, arr);
  });

  ssdMap.forEach((group) => {
    const distinctV = new Set(group.map((g) => g.normalizedVendor));
    if (distinctV.size >= 2) {
      const ids = group.map((g) => g.transactionId);
      group.forEach((t) => {
        const otherVendors = group
          .filter((g) => g.normalizedVendor !== t.normalizedVendor)
          .map((g) => `${g.vendorName} (${g.transactionId})`);
        findings.push({
          id: `SSD-${t.transactionId}`,
          module: 'advanced_forensics',
          moduleLabel: 'Advanced Forensics',
          subType: 'Same-Same-Different (Same Date & Amount, Different Vendor)',
          priority: 'Medium',
          transactionId: t.transactionId,
          dateIso: t.dateIso,
          timestamp: t.timestamp,
          vendorName: t.vendorName,
          invoiceNumber: t.invoiceNumber,
          amount: t.amount,
          description: t.description,
          paymentReference: t.paymentReference,
          explanation: `Same-Same-Different pattern: Exact amount ${formatCurrency(
            t.amount,
            settings.currencyCode
          )} posted on ${t.dateIso} to both "${t.vendorName}" and ${otherVendors.join(', ')}. May indicate split-award invoicing or pass-through billing.`,
          metricLabel: `SSD (${group.length} vendors)`,
          relatedTransactionIds: ids.filter((id) => id !== t.transactionId),
        });
      });
    }
  });

  // 5. Credit / Period-End Reversal Pairing
  creditReversals.forEach((cr) => {
    const absAmt = Math.abs(cr.amount);
    const matchingDebits = txns.filter(
      (t) =>
        t.normalizedVendor === cr.normalizedVendor &&
        Math.abs(t.amount - absAmt) < 0.01 &&
        daysBetween(t.dateIso, cr.dateIso) <= 14
    );
    matchingDebits.forEach((deb) => {
      const crossesMonth = deb.dateIso.slice(0, 7) !== cr.dateIso.slice(0, 7);
      findings.push({
        id: `REV-${deb.transactionId}-${cr.transactionId}`,
        module: 'advanced_forensics',
        moduleLabel: 'Advanced Forensics',
        subType: crossesMonth
          ? 'Cross-Period Debit & Reversal (Window-Dressing Indicator)'
          : 'Rapid Debit-Reversal Cycle',
        priority: crossesMonth ? 'High' : 'Medium',
        transactionId: deb.transactionId,
        dateIso: deb.dateIso,
        timestamp: deb.timestamp,
        vendorName: deb.vendorName,
        invoiceNumber: deb.invoiceNumber,
        amount: deb.amount,
        description: deb.description,
        paymentReference: deb.paymentReference,
        explanation: `Debit ${deb.transactionId} (${formatCurrency(
          deb.amount,
          settings.currencyCode
        )} on ${deb.dateIso}) was reversed by credit entry ${cr.transactionId} (${cr.dateIso}, ${
          daysBetween(deb.dateIso, cr.dateIso)
        }d later)${
          crossesMonth ? ' across a reporting period boundary' : ''
        }. Verify authenticity of accrual/delivery.`,
        metricLabel: `Reversed in ${daysBetween(deb.dateIso, cr.dateIso)}d`,
        relatedTransactionIds: [cr.transactionId],
      });
    });
  });

  return { findings, rsfStats };
}

// ============================================================================
// MASTER DETERMINISTIC ORCHESTRATOR
// ============================================================================
export function runDeterministicForensics(
  txns: TransactionRecord[],
  settings: ForensicSettings,
  datasetName: string,
  creditReversals: TransactionRecord[] = [],
  masterRecords: MasterEntityRecord[] = []
): ForensicAnalysisResult {
  const dupFindings = detectDuplicates(txns, settings);
  const roundUnusualFindings = detectRoundAndUnusualAmounts(txns, settings);
  const dateFindings = detectWeekendAndUnusualDates(txns, settings);
  const { findings: splitFindings, clusters: splitClusters } = detectSplitTransactions(
    txns,
    settings
  );
  const benford = analyzeBenfordsLaw(txns);
  const { findings: advancedFindings, rsfStats } = detectAdvancedForensics(
    txns,
    creditReversals,
    masterRecords,
    settings
  );

  const allFindings: ForensicFinding[] = [
    ...dupFindings,
    ...splitFindings,
    ...advancedFindings,
    ...roundUnusualFindings,
    ...dateFindings,
  ];

  const prioRank: Record<RiskPriority, number> = { High: 3, Medium: 2, Low: 1 };
  allFindings.sort((a, b) => {
    const r = prioRank[b.priority] - prioRank[a.priority];
    if (r !== 0) return r;
    return b.amount - a.amount;
  });

  const priorityCounts: Record<RiskPriority, number> = { High: 0, Medium: 0, Low: 0 };
  const moduleCounts: Record<ForensicModuleId, number> = {
    duplicates: dupFindings.length,
    round_unusual: roundUnusualFindings.length,
    weekend_date: dateFindings.length,
    split_transactions: splitFindings.length,
    benford: benford.applicable
      ? benford.digits.filter((d) => d.isSignificant).length
      : 0,
    advanced_forensics: advancedFindings.length,
  };

  allFindings.forEach((f) => {
    priorityCounts[f.priority]++;
  });

  const flaggedTxnIds = new Set(allFindings.map((f) => f.transactionId));
  const txnById = new Map(txns.map((t) => [t.transactionId, t]));

  let suspiciousValue = 0;
  flaggedTxnIds.forEach((id) => {
    const t = txnById.get(id);
    if (t) suspiciousValue += t.amount;
  });

  const totalValue = txns.reduce((acc, t) => acc + t.amount, 0);

  const vendorAgg = new Map<
    string,
    {
      vendorName: string;
      txnIds: Set<string>;
      totalValue: number;
      flaggedTxnIds: Set<string>;
      flaggedValue: number;
      highCount: number;
      mediumCount: number;
      lowCount: number;
      modules: Set<string>;
    }
  >();

  txns.forEach((t) => {
    const entry = vendorAgg.get(t.normalizedVendor) ?? {
      vendorName: t.vendorName,
      txnIds: new Set<string>(),
      totalValue: 0,
      flaggedTxnIds: new Set<string>(),
      flaggedValue: 0,
      highCount: 0,
      mediumCount: 0,
      lowCount: 0,
      modules: new Set<string>(),
    };
    entry.txnIds.add(t.transactionId);
    entry.totalValue += t.amount;
    vendorAgg.set(t.normalizedVendor, entry);
  });

  allFindings.forEach((f) => {
    const key = f.vendorName.toLowerCase().replace(/\s+/g, ' ');
    const entry = vendorAgg.get(key);
    if (!entry) return;
    if (!entry.flaggedTxnIds.has(f.transactionId)) {
      entry.flaggedTxnIds.add(f.transactionId);
      entry.flaggedValue += f.amount;
    }
    if (f.priority === 'High') entry.highCount++;
    else if (f.priority === 'Medium') entry.mediumCount++;
    else entry.lowCount++;
    entry.modules.add(f.moduleLabel);
  });

  const vendorRisks: VendorRiskSummary[] = Array.from(vendorAgg.values())
    .map((v) => {
      const riskScore = v.highCount * 3 + v.mediumCount * 2 + v.lowCount * 1;
      let highestPriority: VendorRiskSummary['highestPriority'] = 'Clear';
      if (v.highCount > 0) highestPriority = 'High';
      else if (v.mediumCount > 0) highestPriority = 'Medium';
      else if (v.lowCount > 0) highestPriority = 'Low';

      return {
        vendorName: v.vendorName,
        transactionCount: v.txnIds.size,
        totalValue: v.totalValue,
        flaggedCount: v.flaggedTxnIds.size,
        flaggedValue: v.flaggedValue,
        highCount: v.highCount,
        mediumCount: v.mediumCount,
        lowCount: v.lowCount,
        riskScore,
        highestPriority,
        modulesTriggered: Array.from(v.modules),
      };
    })
    .sort((a, b) => b.riskScore - a.riskScore || b.flaggedValue - a.flaggedValue);

  return {
    analyzedAt: new Date().toISOString(),
    datasetName,
    totalTransactions: txns.length,
    totalValue,
    suspiciousTransactionCount: flaggedTxnIds.size,
    suspiciousValue,
    priorityCounts,
    moduleCounts,
    findings: allFindings,
    vendorRisks,
    benford,
    splitClusters,
    rsfStats,
    creditReversalCount: creditReversals.length,
  };
}
