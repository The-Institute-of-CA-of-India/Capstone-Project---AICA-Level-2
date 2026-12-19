import React from 'react';
import {
  CheckCircle2,
  ClipboardList,
  FileSpreadsheet,
  FileText,
  Info,
} from 'lucide-react';
import { formatCurrency } from '../lib/forensicsEngine';
import {
  exportExcelReport,
  exportPbcClientQuerySheet,
  exportPdfReport,
} from '../lib/reportExport';
import type {
  AIInvestigationReport,
  FindingDisposition,
  ForensicAnalysisResult,
  ForensicSettings,
  TransactionRecord,
} from '../types/forensics';
import { PriorityText } from './DashboardView';

interface ReportsViewProps {
  transactions: TransactionRecord[];
  analysis: ForensicAnalysisResult;
  settings: ForensicSettings;
  aiReport: AIInvestigationReport | null;
  dispositions: Record<string, FindingDisposition>;
  onNavigateToAI: () => void;
}

export const ReportsView: React.FC<ReportsViewProps> = ({
  transactions,
  analysis,
  settings,
  aiReport,
  dispositions,
  onNavigateToAI,
}) => {
  const cc = settings.currencyCode;
  const dispValues = Object.values(dispositions);
  const queryCount = dispValues.filter((d) => d.status === 'Query Raised').length;
  const confirmedCount = dispValues.filter((d) => d.status === 'Confirmed Exception').length;
  const clearedCount = dispValues.filter((d) => d.status === 'False Positive').length;

  return (
    <div className="space-y-6">
      {/* Export Actions Card */}
      <div className="rounded-lg border border-slate-200 bg-white p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl">
            <h2 className="text-base font-semibold text-slate-900">
              Formal Forensic Investigation Reports &amp; Client PBC Workpapers
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-600">
              Generates audit-ready workpapers containing executive summary, embedded Module &amp; Benford charts, auditor dispositions, transaction schedules, risk classifications, and Chartered Accountancy disclaimers.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => exportPdfReport(analysis, settings, aiReport, dispositions)}
              className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2.5 text-xs font-medium text-white hover:bg-slate-800 whitespace-nowrap shrink-0"
            >
              <FileText className="h-4 w-4 text-blue-400" />
              Download PDF Report (with Charts)
            </button>
            <button
              type="button"
              onClick={() =>
                exportExcelReport(transactions, analysis, settings, aiReport, dispositions)
              }
              className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-4 py-2.5 text-xs font-medium text-white hover:bg-blue-700 whitespace-nowrap shrink-0"
            >
              <FileSpreadsheet className="h-4 w-4" />
              Excel Workbook (.xlsx)
            </button>
            <button
              type="button"
              onClick={() => exportPbcClientQuerySheet(analysis, dispositions, settings)}
              className="inline-flex items-center gap-2 rounded-md border border-slate-200 bg-white px-4 py-2.5 text-xs font-medium text-slate-800 hover:bg-slate-50 whitespace-nowrap shrink-0"
            >
              <ClipboardList className="h-4 w-4 text-blue-600" />
              Export PBC Client Query Sheet (.xlsx)
            </button>
          </div>
        </div>

        {/* AI & Disposition Inclusion Status */}
        <div className="mt-5 grid grid-cols-1 gap-3 lg:grid-cols-2">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-xs">
            {aiReport ? (
              <div className="flex items-center gap-2 text-emerald-800">
                <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                <span>
                  Gemini AI Interpretation ({aiReport.suspiciousPatterns.length} patterns,{' '}
                  {aiReport.recommendedProcedures.length} procedures) included.
                </span>
              </div>
            ) : (
              <>
                <div className="flex items-center gap-2 text-slate-700">
                  <Info className="h-4 w-4 text-blue-600 shrink-0" />
                  <span>
                    Run AI Investigation to embed Gemini hypotheses &amp; procedures.
                  </span>
                </div>
                <button
                  type="button"
                  onClick={onNavigateToAI}
                  className="text-xs font-semibold text-blue-700 hover:text-blue-800 whitespace-nowrap shrink-0"
                >
                  Generate AI Section &rarr;
                </button>
              </>
            )}
          </div>

          <div className="flex items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-xs">
            <span className="font-medium text-slate-700">Working-Paper Dispositions:</span>
            <div className="flex items-center gap-3 font-mono tabular-nums">
              <span className="text-rose-700">{confirmedCount} Confirmed</span>
              <span className="text-amber-700">{queryCount} Queries</span>
              <span className="text-emerald-700">{clearedCount} Cleared</span>
            </div>
          </div>
        </div>
      </div>

      {/* On-Screen Executive Report Preview */}
      <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
        <div className="bg-slate-900 px-6 py-5 text-white">
          <div className="text-[11px] font-mono text-blue-300">
            {settings.engagementRef} · {settings.firmName}
          </div>
          <h3 className="mt-1 text-lg font-semibold">
            Forensic Accounting Investigation Summary — {settings.clientEntity}
          </h3>
          <div className="mt-1 text-xs text-slate-300">
            Lead Auditor: {settings.auditorName} · Dataset: {analysis.datasetName} · Analysed:{' '}
            {new Date(analysis.analyzedAt).toLocaleString()}
          </div>
        </div>

        <div className="p-6 space-y-6">
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 border-b border-slate-100 pb-5">
            <div>
              <div className="text-[11px] text-slate-500">Transactions Analysed</div>
              <div className="mt-1 font-mono text-base font-semibold tabular-nums text-slate-900">
                {analysis.totalTransactions}
              </div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Total Ledger Value</div>
              <div className="mt-1 font-mono text-base font-semibold tabular-nums text-slate-900">
                {formatCurrency(analysis.totalValue, cc)}
              </div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Flagged Transactions</div>
              <div className="mt-1 font-mono text-base font-semibold tabular-nums text-rose-700">
                {analysis.suspiciousTransactionCount}
              </div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Flagged Value Exposed</div>
              <div className="mt-1 font-mono text-base font-semibold tabular-nums text-slate-900">
                {formatCurrency(analysis.suspiciousValue, cc)}
              </div>
            </div>
          </div>

          <div>
            <h4 className="text-xs font-semibold text-slate-900">
              Top High &amp; Medium Priority Findings Preview (First 10)
            </h4>
            <div className="mt-3 overflow-x-auto rounded-md border border-slate-200">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-[11px] text-slate-600">
                  <tr>
                    <th className="px-3 py-2">Priority</th>
                    <th className="px-3 py-2">Disposition</th>
                    <th className="px-3 py-2">Txn ID</th>
                    <th className="px-3 py-2">Date</th>
                    <th className="px-3 py-2">Vendor</th>
                    <th className="px-3 py-2 text-right">Amount</th>
                    <th className="px-3 py-2">Module</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {analysis.findings.slice(0, 10).map((f) => (
                    <tr key={f.id}>
                      <td className="px-3 py-2">
                        <PriorityText priority={f.priority} />
                      </td>
                      <td className="px-3 py-2 font-medium text-slate-700">
                        {dispositions[f.id]?.status ?? 'Open'}
                      </td>
                      <td className="px-3 py-2 font-mono text-slate-900">{f.transactionId}</td>
                      <td className="px-3 py-2 font-mono tabular-nums text-slate-600">
                        {f.dateIso}
                      </td>
                      <td className="px-3 py-2 text-slate-900">{f.vendorName}</td>
                      <td className="px-3 py-2 text-right font-mono tabular-nums text-slate-900">
                        {formatCurrency(f.amount, cc)}
                      </td>
                      <td className="px-3 py-2 text-slate-600">{f.moduleLabel}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50 p-4 text-xs leading-relaxed text-slate-600">
            <span className="font-semibold text-slate-900">
              Limitations &amp; Professional Disclaimer:{' '}
            </span>
            Statistical anomalies, Benford deviations, split-payment indicators, and timing flags do not establish fraud. They serve strictly as risk-based audit indicators requiring independent corroborative documentation and inquiry under applicable Forensic Accounting and Investigation Standards.
          </div>
        </div>
      </div>
    </div>
  );
};
