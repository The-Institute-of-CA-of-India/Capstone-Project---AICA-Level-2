import React, { useMemo, useState } from 'react';
import { Info } from 'lucide-react';
import { formatCurrency } from '../lib/forensicsEngine';
import type {
  ForensicAnalysisResult,
  ForensicModuleId,
  ForensicSettings,
  TransactionRecord,
} from '../types/forensics';
import { BenfordChart } from './Charts';
import { PriorityText } from './DashboardView';

interface ForensicTestsViewProps {
  transactions: TransactionRecord[];
  analysis: ForensicAnalysisResult;
  settings: ForensicSettings;
  initialTab?: ForensicModuleId;
  onSelectTransaction: (txnId: string) => void;
}

const TEST_TABS: Array<{ id: ForensicModuleId; title: string; code: string }> = [
  { id: 'duplicates', title: 'Duplicate Transactions', code: 'Module A' },
  { id: 'round_unusual', title: 'Round & Unusual Amounts', code: 'Module B' },
  { id: 'weekend_date', title: 'Weekend & Date Timing', code: 'Module C' },
  { id: 'split_transactions', title: 'Split Transactions', code: 'Module D' },
  { id: 'benford', title: "Benford's Law (1 & 2 Digit)", code: 'Module E' },
  { id: 'advanced_forensics', title: 'Fuzzy / Master / RSF / SSD', code: 'Module F' },
];

export const ForensicTestsView: React.FC<ForensicTestsViewProps> = ({
  transactions,
  analysis,
  settings,
  initialTab = 'duplicates',
  onSelectTransaction,
}) => {
  const [activeTab, setActiveTab] = useState<ForensicModuleId>(initialTab);
  const [selectedDigit, setSelectedDigit] = useState<number | null>(null);
  const cc = settings.currencyCode;

  const moduleFindings = useMemo(
    () => analysis.findings.filter((f) => f.module === activeTab),
    [analysis.findings, activeTab]
  );

  const benfordMatchingTxns = useMemo(() => {
    if (selectedDigit === null) return [];
    return transactions.filter((t) => {
      if (t.amount < 1) return false;
      const first = Number(t.amount.toExponential()[0]);
      return first === selectedDigit;
    });
  }, [transactions, selectedDigit]);

  return (
    <div className="space-y-6">
      {/* Segmented Module Selector */}
      <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-slate-200 bg-white p-1.5">
        {TEST_TABS.map((tab) => {
          const active = activeTab === tab.id;
          const count = analysis.moduleCounts[tab.id];
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 rounded-md px-3.5 py-2 text-xs font-medium transition-colors whitespace-nowrap shrink-0 ${
                active
                  ? 'bg-slate-900 text-white'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`}
            >
              <span>
                {tab.code}: {tab.title}
              </span>
              <span
                className={`font-mono tabular-nums text-[11px] ${
                  active ? 'text-blue-300' : 'text-slate-400'
                }`}
              >
                ({count})
              </span>
            </button>
          );
        })}
      </div>

      {/* Module A, B, C Standard Findings Table */}
      {(activeTab === 'duplicates' ||
        activeTab === 'round_unusual' ||
        activeTab === 'weekend_date') && (
        <div className="rounded-lg border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-5 py-4">
            <h2 className="text-base font-semibold text-slate-900">
              {TEST_TABS.find((t) => t.id === activeTab)?.title}
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              {activeTab === 'duplicates' &&
                `Identifies exact invoice+vendor+amount matches, reused invoice numbers, and potential duplicate payments within ${settings.duplicateDayWindow} days.`}
              {activeTab === 'round_unusual' &&
                `Flags exact multiples of ${formatCurrency(settings.roundMultiple, cc)} (>= ${formatCurrency(
                  settings.minRoundAmount,
                  cc
                )}), vendor outliers (>= ${settings.vendorOutlierMultiplier}x vendor median), and global outliers (Z >= ${settings.globalZScoreThreshold}).`}
              {activeTab === 'weekend_date' &&
                `Detects Saturday/Sunday postings, transactions outside ${settings.businessHoursStart}:00–${settings.businessHoursEnd}:00, and elevated month-end / fiscal year-end entries.`}
            </p>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-medium text-slate-600">
                  <th className="px-4 py-2.5">Priority</th>
                  <th className="px-4 py-2.5">Rule Sub-Type</th>
                  <th className="px-4 py-2.5">Txn ID</th>
                  <th className="px-4 py-2.5">Date &amp; Time</th>
                  <th className="px-4 py-2.5">Vendor &amp; Invoice</th>
                  <th className="px-4 py-2.5 text-right">Amount</th>
                  <th className="px-4 py-2.5">Forensic Explanation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {moduleFindings.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-10 text-center text-slate-500">
                      No anomalies triggered under this module with the current thresholds.
                    </td>
                  </tr>
                ) : (
                  moduleFindings.map((f) => (
                    <tr
                      key={f.id}
                      onClick={() => onSelectTransaction(f.transactionId)}
                      className="cursor-pointer hover:bg-blue-50/40"
                    >
                      <td className="px-4 py-2.5 whitespace-nowrap">
                        <PriorityText priority={f.priority} />
                      </td>
                      <td className="px-4 py-2.5 font-medium text-slate-900 whitespace-nowrap">
                        <div>{f.subType}</div>
                        <div className="font-mono text-[11px] text-slate-500">{f.metricLabel}</div>
                      </td>
                      <td className="px-4 py-2.5 font-mono text-slate-900 whitespace-nowrap">
                        {f.transactionId}
                      </td>
                      <td className="px-4 py-2.5 font-mono tabular-nums text-slate-600 whitespace-nowrap">
                        {f.dateIso}
                        {f.timestamp ? ` ${f.timestamp}` : ''}
                      </td>
                      <td className="px-4 py-2.5 max-w-[200px]">
                        <div className="truncate font-medium text-slate-900">{f.vendorName}</div>
                        <div className="truncate font-mono text-[11px] text-slate-500">
                          {f.invoiceNumber || '—'}
                        </div>
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono font-medium tabular-nums text-slate-900 whitespace-nowrap">
                        {formatCurrency(f.amount, cc)}
                      </td>
                      <td className="px-4 py-2.5 text-slate-600 max-w-md">{f.explanation}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Module D: Split Transaction Clusters */}
      {activeTab === 'split_transactions' && (
        <div className="space-y-4">
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <h2 className="text-base font-semibold text-slate-900">
              Module D: Split Transaction &amp; Approval-Control Circumvention
            </h2>
            <p className="mt-1 text-xs text-slate-500">
              Detects multiple payments to the same vendor within a{' '}
              <span className="font-mono font-medium text-slate-800">
                {settings.splitWindowDays}-day
              </span>{' '}
              rolling window where individual transactions remain below the{' '}
              <span className="font-mono font-medium text-slate-800">
                {formatCurrency(settings.approvalThreshold, cc)}
              </span>{' '}
              approval limit while their cumulative value exceeds it.
            </p>
          </div>

          {analysis.splitClusters.length === 0 ? (
            <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
              No split-transaction clusters identified under current window and threshold rules.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {analysis.splitClusters.map((c) => {
                const breachPct = Math.round((c.cumulativeTotal / c.threshold) * 100);
                return (
                  <div
                    key={c.clusterId}
                    className="rounded-lg border border-slate-200 bg-white p-5 space-y-4"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2 text-xs text-slate-500">
                          <span className="font-mono font-semibold text-slate-700">
                            {c.clusterId}
                          </span>
                          <span>·</span>
                          <span>
                            {c.startDate} to {c.endDate} ({c.daySpan}d span)
                          </span>
                        </div>
                        <h3 className="mt-1 text-sm font-semibold text-slate-900">
                          {c.vendorName}
                        </h3>
                      </div>
                      <PriorityText priority={c.priority} />
                    </div>

                    <div className="grid grid-cols-3 gap-3 border-y border-slate-100 py-3">
                      <div>
                        <div className="text-[11px] text-slate-500">Cumulative Value</div>
                        <div className="mt-0.5 font-mono text-sm font-semibold tabular-nums text-rose-700">
                          {formatCurrency(c.cumulativeTotal, cc)}
                        </div>
                      </div>
                      <div>
                        <div className="text-[11px] text-slate-500">Approval Limit</div>
                        <div className="mt-0.5 font-mono text-sm font-medium tabular-nums text-slate-800">
                          {formatCurrency(c.threshold, cc)}
                        </div>
                      </div>
                      <div>
                        <div className="text-[11px] text-slate-500">Limit Breach</div>
                        <div className="mt-0.5 font-mono text-sm font-semibold tabular-nums text-slate-900">
                          {breachPct}% ({c.transactionIds.length} txns)
                        </div>
                      </div>
                    </div>

                    <p className="text-xs leading-relaxed text-slate-600">{c.explanation}</p>

                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <span className="text-[11px] font-medium text-slate-500">
                        Cluster Transactions:
                      </span>
                      {c.transactionIds.map((id, idx) => (
                        <button
                          key={id}
                          type="button"
                          onClick={() => onSelectTransaction(id)}
                          className="rounded border border-slate-200 bg-slate-50 px-2 py-1 font-mono text-[11px] text-slate-800 hover:border-blue-600 hover:bg-blue-50"
                        >
                          {id} ({formatCurrency(c.amounts[idx], cc)})
                        </button>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Module E: Benford's Law Analysis (1-Digit & First-Two-Digit Spikes) */}
      {activeTab === 'benford' && (
        <div className="space-y-6">
          <div className="rounded-lg border border-slate-200 bg-white p-6 space-y-5">
            <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Module E: Benford&apos;s Law First-Digit &amp; Two-Digit Frequency Analysis
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  Compares observed leading-digit frequencies against Benford&apos;s logarithmic expectation{' '}
                  <span className="font-mono">P(d) = log10(1 + 1/d)</span>.
                </p>
              </div>
              {analysis.benford.applicable && (
                <div className="text-right font-mono text-xs tabular-nums">
                  <div className="font-semibold text-slate-900">
                    {analysis.benford.conformityVerdict}
                  </div>
                  <div className="text-slate-500">
                    N = {analysis.benford.sampleSize} ({analysis.benford.confidenceLevel} Sample) ·{' '}
                    &chi;&sup2; = {analysis.benford.chiSquare.toFixed(2)} (crit{' '}
                    {analysis.benford.chiSquareCritical}) · MAD ={' '}
                    {analysis.benford.mad.toFixed(4)}
                  </div>
                </div>
              )}
            </div>

            <BenfordChart
              benford={analysis.benford}
              selectedDigit={selectedDigit}
              onSelectDigit={setSelectedDigit}
            />

            <div className="flex items-start gap-2.5 rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-700">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-600" />
              <div>
                <span className="font-semibold text-slate-900">
                  Forensic Scope &amp; Sample-Size Note:{' '}
                </span>
                {analysis.benford.disclaimer} Current sample confidence:{' '}
                <span className="font-mono font-medium text-slate-900">
                  {analysis.benford.confidenceLevel} (N = {analysis.benford.sampleSize})
                </span>
                .
              </div>
            </div>
          </div>

          {analysis.benford.applicable && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <div className="rounded-lg border border-slate-200 bg-white lg:col-span-7 overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-medium text-slate-600">
                      <th className="px-4 py-2.5">Digit</th>
                      <th className="px-4 py-2.5 text-right">Actual Count</th>
                      <th className="px-4 py-2.5 text-right">Actual %</th>
                      <th className="px-4 py-2.5 text-right">Benford %</th>
                      <th className="px-4 py-2.5 text-right">Deviation</th>
                      <th className="px-4 py-2.5 text-right">Z-Score</th>
                      <th className="px-4 py-2.5">Signal</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono tabular-nums">
                    {analysis.benford.digits.map((d) => (
                      <tr
                        key={d.digit}
                        onClick={() =>
                          setSelectedDigit(selectedDigit === d.digit ? null : d.digit)
                        }
                        className={`cursor-pointer transition-colors ${
                          selectedDigit === d.digit ? 'bg-blue-50' : 'hover:bg-slate-50'
                        }`}
                      >
                        <td className="px-4 py-2 font-semibold text-slate-900">{d.digit}</td>
                        <td className="px-4 py-2 text-right text-slate-700">{d.actualCount}</td>
                        <td className="px-4 py-2 text-right text-slate-900">
                          {d.actualPct.toFixed(2)}%
                        </td>
                        <td className="px-4 py-2 text-right text-slate-500">
                          {d.expectedPct.toFixed(2)}%
                        </td>
                        <td
                          className={`px-4 py-2 text-right font-medium ${
                            d.deviationPct > 0 ? 'text-rose-700' : 'text-blue-700'
                          }`}
                        >
                          {d.deviationPct >= 0 ? '+' : ''}
                          {d.deviationPct.toFixed(2)}%
                        </td>
                        <td className="px-4 py-2 text-right text-slate-700">
                          {d.zScore.toFixed(2)}
                        </td>
                        <td className="px-4 py-2 font-sans text-xs">
                          {d.isSignificant ? (
                            <span className="font-medium text-rose-700">Significant Spike</span>
                          ) : (
                            <span className="text-slate-500">Nominal</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="rounded-lg border border-slate-200 bg-white lg:col-span-5 flex flex-col">
                <div className="border-b border-slate-200 px-4 py-3">
                  <h3 className="text-xs font-semibold text-slate-900">
                    {selectedDigit !== null
                      ? `Transactions Starting With Digit "${selectedDigit}" (${benfordMatchingTxns.length})`
                      : 'Digit Drill-Down Inspector'}
                  </h3>
                </div>
                <div className="max-h-72 flex-1 overflow-y-auto divide-y divide-slate-100">
                  {selectedDigit === null ? (
                    <div className="p-6 text-center text-xs text-slate-500">
                      Click any digit bar in the chart or row in the table to inspect the underlying ledger transactions.
                    </div>
                  ) : benfordMatchingTxns.length === 0 ? (
                    <div className="p-6 text-center text-xs text-slate-500">
                      No transactions start with digit {selectedDigit}.
                    </div>
                  ) : (
                    benfordMatchingTxns.map((t) => (
                      <button
                        key={t.transactionId}
                        type="button"
                        onClick={() => onSelectTransaction(t.transactionId)}
                        className="flex w-full items-center justify-between gap-3 px-4 py-2.5 text-left text-xs hover:bg-blue-50/40"
                      >
                        <div className="min-w-0">
                          <div className="truncate font-medium text-slate-900">
                            {t.vendorName}
                          </div>
                          <div className="font-mono text-[11px] text-slate-500">
                            {t.transactionId} · {t.dateIso}
                          </div>
                        </div>
                        <span className="shrink-0 font-mono font-medium tabular-nums text-slate-900">
                          {formatCurrency(t.amount, cc)}
                        </span>
                      </button>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}

          {/* First-Two-Digit (10–99) Benford Spike Table */}
          {analysis.benford.twoDigitApplicable && analysis.benford.topTwoDigitSpikes.length > 0 && (
            <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
              <div className="border-b border-slate-200 px-5 py-4">
                <h3 className="text-sm font-semibold text-slate-900">
                  First-Two-Digit (10–99) Benford Spike Screen
                </h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  Detects threshold-hugging prefixes (e.g. 95–99 just below 100k or 48–49 below 50k) that First-Digit tests alone can mask.
                </p>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-medium text-slate-600">
                    <tr>
                      <th className="px-4 py-2.5">2-Digit Prefix</th>
                      <th className="px-4 py-2.5 text-right">Actual Count</th>
                      <th className="px-4 py-2.5 text-right">Actual %</th>
                      <th className="px-4 py-2.5 text-right">Benford Expected %</th>
                      <th className="px-4 py-2.5 text-right">Z-Score</th>
                      <th className="px-4 py-2.5">Indicator</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono tabular-nums">
                    {analysis.benford.topTwoDigitSpikes.map((s) => (
                      <tr key={s.prefix} className="hover:bg-slate-50">
                        <td className="px-4 py-2 font-semibold text-slate-900">{s.prefix}xx</td>
                        <td className="px-4 py-2 text-right text-slate-700">{s.actualCount}</td>
                        <td className="px-4 py-2 text-right text-slate-900">
                          {s.actualPct.toFixed(2)}%
                        </td>
                        <td className="px-4 py-2 text-right text-slate-500">
                          {s.expectedPct.toFixed(2)}%
                        </td>
                        <td className="px-4 py-2 text-right text-rose-700 font-semibold">
                          +{s.zScore.toFixed(2)}
                        </td>
                        <td className="px-4 py-2 font-sans text-xs">
                          {s.isSignificant ? (
                            <span className="font-medium text-rose-700">
                              Elevated Prefix (Z &gt; 1.96)
                            </span>
                          ) : (
                            <span className="text-slate-500">Elevated</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Module F: Advanced Forensics (Fuzzy Vendor, Master Cross-Check, RSF, SSD, Reversal Pairing) */}
      {activeTab === 'advanced_forensics' && (
        <div className="space-y-6">
          <div className="rounded-lg border border-slate-200 bg-white">
            <div className="border-b border-slate-200 px-5 py-4">
              <h2 className="text-base font-semibold text-slate-900">
                Module F: Advanced Forensics (Fuzzy Vendor, Master KYC, RSF, SSD &amp; Reversals)
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Screens for disguised vendor names (similarity &ge;{' '}
                {Math.round(settings.fuzzyVendorThreshold * 100)}%), shared Vendor/Employee bank/PAN/address records, Relative Size Factor (&ge;{' '}
                {settings.rsfThreshold}x), Same-Same-Different invoices, and period-end debit/credit reversals.
              </p>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-medium text-slate-600">
                    <th className="px-4 py-2.5">Priority</th>
                    <th className="px-4 py-2.5">Detector Sub-Type</th>
                    <th className="px-4 py-2.5">Txn ID</th>
                    <th className="px-4 py-2.5">Date</th>
                    <th className="px-4 py-2.5">Vendor &amp; Invoice</th>
                    <th className="px-4 py-2.5 text-right">Amount</th>
                    <th className="px-4 py-2.5">Forensic Explanation</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {moduleFindings.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-10 text-center text-slate-500">
                        No advanced forensic indicators triggered under current rules.
                      </td>
                    </tr>
                  ) : (
                    moduleFindings.map((f) => (
                      <tr
                        key={f.id}
                        onClick={() => onSelectTransaction(f.transactionId)}
                        className="cursor-pointer hover:bg-blue-50/40"
                      >
                        <td className="px-4 py-2.5 whitespace-nowrap">
                          <PriorityText priority={f.priority} />
                        </td>
                        <td className="px-4 py-2.5 font-medium text-slate-900 whitespace-nowrap">
                          <div>{f.subType}</div>
                          <div className="font-mono text-[11px] text-slate-500">{f.metricLabel}</div>
                        </td>
                        <td className="px-4 py-2.5 font-mono text-slate-900 whitespace-nowrap">
                          {f.transactionId}
                        </td>
                        <td className="px-4 py-2.5 font-mono tabular-nums text-slate-600 whitespace-nowrap">
                          {f.dateIso}
                        </td>
                        <td className="px-4 py-2.5 max-w-[200px]">
                          <div className="truncate font-medium text-slate-900">{f.vendorName}</div>
                          <div className="truncate font-mono text-[11px] text-slate-500">
                            {f.invoiceNumber || '—'}
                          </div>
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono font-medium tabular-nums text-slate-900 whitespace-nowrap">
                          {formatCurrency(f.amount, cc)}
                        </td>
                        <td className="px-4 py-2.5 text-slate-600 max-w-md">{f.explanation}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Relative Size Factor (RSF) Table */}
          {analysis.rsfStats.length > 0 && (
            <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
              <div className="border-b border-slate-200 px-5 py-4">
                <h3 className="text-sm font-semibold text-slate-900">
                  Vendor Relative Size Factor (RSF = Largest Txn &divide; Second-Largest Txn)
                </h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  Vendors with 2+ transactions whose largest invoice exceeds their second-largest invoice by &ge; {settings.rsfThreshold}x.
                </p>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-medium text-slate-600">
                    <tr>
                      <th className="px-4 py-2.5">Vendor Name</th>
                      <th className="px-4 py-2.5 text-right">Txns</th>
                      <th className="px-4 py-2.5 text-right">Largest Txn</th>
                      <th className="px-4 py-2.5 text-right">2nd Largest</th>
                      <th className="px-4 py-2.5 text-right">RSF Ratio</th>
                      <th className="px-4 py-2.5">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {analysis.rsfStats.slice(0, 12).map((r) => (
                      <tr
                        key={r.vendorName}
                        onClick={() => onSelectTransaction(r.largestTxnId)}
                        className="cursor-pointer hover:bg-blue-50/40"
                      >
                        <td className="px-4 py-2 font-medium text-slate-900">{r.vendorName}</td>
                        <td className="px-4 py-2 text-right font-mono tabular-nums text-slate-600">
                          {r.transactionCount}
                        </td>
                        <td className="px-4 py-2 text-right font-mono tabular-nums text-slate-900">
                          {formatCurrency(r.largestAmount, cc)} ({r.largestTxnId})
                        </td>
                        <td className="px-4 py-2 text-right font-mono tabular-nums text-slate-600">
                          {formatCurrency(r.secondLargestAmount, cc)}
                        </td>
                        <td className="px-4 py-2 text-right font-mono font-semibold tabular-nums text-slate-900">
                          {r.rsfRatio.toFixed(2)}x
                        </td>
                        <td className="px-4 py-2">
                          {r.flagged ? (
                            <span className="font-medium text-rose-700">Outlier Spike</span>
                          ) : (
                            <span className="text-slate-500">Normal</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
