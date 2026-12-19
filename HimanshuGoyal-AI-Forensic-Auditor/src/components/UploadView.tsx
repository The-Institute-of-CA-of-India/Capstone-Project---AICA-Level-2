import React, { useEffect, useMemo, useRef, useState } from 'react';
import * as XLSX from 'xlsx';
import {
  AlertCircle,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Play,
  ShieldCheck,
  UploadCloud,
} from 'lucide-react';
import { formatCurrency } from '../lib/forensicsEngine';
import {
  extractSheetRows,
  parseMasterSheetRows,
  readWorkbookInfo,
  validateAndTransformRows,
} from '../lib/ledgerParser';
import { exportDemoCsv } from '../lib/reportExport';
import { getDemoLedgerData } from '../lib/sampleLedger';
import type {
  ColumnMapping,
  CurrencyCode,
  MasterEntityRecord,
  ParsedLedgerResult,
  TransactionRecord,
} from '../types/forensics';

interface UploadViewProps {
  activeTransactions: TransactionRecord[];
  activeCreditReversals: TransactionRecord[];
  activeMasterRecords: MasterEntityRecord[];
  activeDatasetName: string;
  currency: CurrencyCode;
  onApplyLedger: (
    txns: TransactionRecord[],
    datasetName: string,
    creditReversals: TransactionRecord[],
    masterRecords: MasterEntityRecord[]
  ) => void;
  onLoadDemo: () => void;
}

export const UploadView: React.FC<UploadViewProps> = ({
  activeTransactions,
  activeCreditReversals,
  activeMasterRecords,
  activeDatasetName,
  currency,
  onApplyLedger,
  onLoadDemo,
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const masterInputRef = useRef<HTMLInputElement | null>(null);

  const [isDragging, setIsDragging] = useState(false);
  const [parseError, setParseError] = useState<string | null>(null);

  const [stagedWorkbook, setStagedWorkbook] = useState<{
    fileName: string;
    workbook: XLSX.WorkBook;
    sheetNames: string[];
    selectedSheet: string;
    headers: string[];
    rows: Record<string, unknown>[];
  } | null>(null);

  const [mapping, setMapping] = useState<ColumnMapping | null>(null);
  const [stagedMasterRecords, setStagedMasterRecords] = useState<MasterEntityRecord[]>(
    activeMasterRecords
  );
  const [masterSourceLabel, setMasterSourceLabel] = useState<string>(
    activeMasterRecords.length > 0
      ? `Active Master Directory (${activeMasterRecords.length} records)`
      : 'None loaded'
  );
  const [previewPage, setPreviewPage] = useState(1);

  useEffect(() => {
    if (!stagedWorkbook) {
      setStagedMasterRecords(activeMasterRecords);
      setMasterSourceLabel(
        activeMasterRecords.length > 0
          ? `Active Master Directory (${activeMasterRecords.length} records)`
          : 'None loaded'
      );
    }
  }, [activeMasterRecords, stagedWorkbook]);

  const demoSnapshot = useMemo(() => getDemoLedgerData(), []);

  const parsedResult: ParsedLedgerResult | null = useMemo(() => {
    if (!stagedWorkbook || !mapping) return null;
    return validateAndTransformRows(
      stagedWorkbook.fileName,
      stagedWorkbook.selectedSheet,
      stagedWorkbook.sheetNames,
      stagedWorkbook.headers,
      stagedWorkbook.rows,
      mapping
    );
  }, [stagedWorkbook, mapping]);

  const handleFile = async (file: File) => {
    setParseError(null);
    const ext = file.name.split('.').pop()?.toLowerCase() ?? '';
    if (!['csv', 'xlsx', 'xls'].includes(ext)) {
      setParseError('Unsupported file format. Please upload a .csv, .xlsx, or .xls file.');
      return;
    }
    if (file.size > 20 * 1024 * 1024) {
      setParseError('File size exceeds 20 MB limit.');
      return;
    }

    try {
      const buffer = await file.arrayBuffer();
      const { workbook, sheetNames } = readWorkbookInfo(buffer);
      const primarySheet = sheetNames[0];
      const { headers, rows, suggestedMapping } = extractSheetRows(workbook, primarySheet);
      setStagedWorkbook({
        fileName: file.name,
        workbook,
        sheetNames,
        selectedSheet: primarySheet,
        headers,
        rows,
      });
      setMapping(suggestedMapping);
      setPreviewPage(1);

      // Auto-detect secondary Master sheet in Excel workbooks if present
      const masterSheet = sheetNames.find((s) =>
        /master|vendor|employee|kyc|party/i.test(s) && s !== primarySheet
      );
      if (masterSheet) {
        const masterRaw = XLSX.utils.sheet_to_json<Record<string, unknown>>(
          workbook.Sheets[masterSheet],
          { defval: '', raw: true }
        );
        const parsedMaster = parseMasterSheetRows(masterRaw);
        if (parsedMaster.length > 0) {
          setStagedMasterRecords(parsedMaster);
          setMasterSourceLabel(`Sheet "${masterSheet}" (${parsedMaster.length} entities)`);
        }
      }
    } catch (err: unknown) {
      setParseError(err instanceof Error ? err.message : 'Unable to parse spreadsheet.');
    }
  };

  const handleSheetChange = (sheetName: string) => {
    if (!stagedWorkbook) return;
    setParseError(null);
    try {
      const { headers, rows, suggestedMapping } = extractSheetRows(
        stagedWorkbook.workbook,
        sheetName
      );
      setStagedWorkbook({
        ...stagedWorkbook,
        selectedSheet: sheetName,
        headers,
        rows,
      });
      setMapping(suggestedMapping);
      setPreviewPage(1);
    } catch (err: unknown) {
      setParseError(err instanceof Error ? err.message : 'Unable to switch worksheet.');
    }
  };

  const handleMasterFileUpload = async (file: File) => {
    setParseError(null);
    try {
      const buffer = await file.arrayBuffer();
      const { workbook, sheetNames } = readWorkbookInfo(buffer);
      const firstSheet = sheetNames[0];
      const rawRows = XLSX.utils.sheet_to_json<Record<string, unknown>>(
        workbook.Sheets[firstSheet],
        { defval: '', raw: true }
      );
      const parsed = parseMasterSheetRows(rawRows);
      if (parsed.length === 0) {
        setParseError(
          'Master file could not be parsed. Ensure it includes a Vendor/Employee Name column.'
        );
        return;
      }
      setStagedMasterRecords(parsed);
      setMasterSourceLabel(`${file.name} (${parsed.length} entities)`);
    } catch (err: unknown) {
      setParseError(err instanceof Error ? err.message : 'Unable to read Master file.');
    }
  };

  const handleUseSheetAsMaster = (sheetName: string) => {
    if (!stagedWorkbook) return;
    const rawRows = XLSX.utils.sheet_to_json<Record<string, unknown>>(
      stagedWorkbook.workbook.Sheets[sheetName],
      { defval: '', raw: true }
    );
    const parsed = parseMasterSheetRows(rawRows);
    if (parsed.length === 0) {
      setParseError(`Sheet "${sheetName}" does not contain recognizable Vendor/Employee columns.`);
      return;
    }
    setStagedMasterRecords(parsed);
    setMasterSourceLabel(`Workbook sheet "${sheetName}" (${parsed.length} entities)`);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) void handleFile(file);
  };

  const displayTxns = parsedResult ? parsedResult.validTransactions : activeTransactions;
  const displayCredits = parsedResult ? parsedResult.creditReversals : activeCreditReversals;
  const pageSize = 15;
  const totalPages = Math.max(1, Math.ceil(displayTxns.length / pageSize));
  const pagedTxns = displayTxns.slice((previewPage - 1) * pageSize, previewPage * pageSize);

  const updateMappingField = (field: keyof ColumnMapping, headerName: string) => {
    if (!mapping) return;
    setMapping({ ...mapping, [field]: headerName });
  };

  const requiredFieldsMapped =
    mapping && mapping.date && mapping.vendorName && mapping.amount;

  return (
    <div className="space-y-6">
      {/* Upload Dropzone & Demo Actions */}
      <div className="rounded-lg border border-slate-200 bg-white p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Upload General Ledger, Credit Notes &amp; Master Directory
            </h2>
            <p className="mt-1 text-xs text-slate-500">
              Supports multi-sheet Excel (.xlsx, .xls) and CSV (.csv). Validates dates, captures negative credit/reversal entries for period-end pairing, and optionally cross-checks Vendor &amp; Employee KYC fields.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => exportDemoCsv(demoSnapshot.transactions)}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 whitespace-nowrap shrink-0"
            >
              <Download className="h-3.5 w-3.5" />
              Download Sample CSV
            </button>
            <button
              type="button"
              onClick={() => {
                setStagedWorkbook(null);
                setMapping(null);
                setParseError(null);
                setStagedMasterRecords(demoSnapshot.masterRecords);
                setMasterSourceLabel(
                  `Demo Master Directory (${demoSnapshot.masterRecords.length} entities)`
                );
                setPreviewPage(1);
                onLoadDemo();
              }}
              className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3 py-2 text-xs font-medium text-white hover:bg-slate-800 whitespace-nowrap shrink-0"
            >
              <FileSpreadsheet className="h-3.5 w-3.5 text-blue-400" />
              Load AICA Demo Ledger ({demoSnapshot.transactions.length} Txns)
            </button>
          </div>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`mt-5 flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-9 text-center transition-colors ${
            isDragging
              ? 'border-blue-600 bg-blue-50/50'
              : 'border-slate-300 bg-slate-50/60 hover:border-blue-500 hover:bg-slate-50'
          }`}
        >
          <UploadCloud className="h-8 w-8 text-blue-600" />
          <p className="mt-3 text-sm font-medium text-slate-900">
            Drop your Excel (.xlsx / .xls) or CSV ledger file here, or click to browse
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Expected fields: Transaction ID, Transaction Date, Vendor Name, Invoice Number, Description, Transaction Amount, Payment Reference
          </p>
          <input
            ref={fileInputRef}
            type="file"
            accept=".csv,.xlsx,.xls"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void handleFile(file);
              e.target.value = '';
            }}
          />
        </div>

        {/* Optional Vendor & Employee Master KYC Attachment Bar */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs">
          <div className="flex items-center gap-2 text-slate-700">
            <ShieldCheck className="h-4 w-4 text-blue-600 shrink-0" />
            <div>
              <span className="font-semibold text-slate-900">
                Vendor &amp; Employee Master KYC Cross-Check:{' '}
              </span>
              <span className="font-mono text-slate-600">{masterSourceLabel}</span>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {stagedWorkbook && stagedWorkbook.sheetNames.length > 1 && (
              <select
                value=""
                onChange={(e) => {
                  if (e.target.value) handleUseSheetAsMaster(e.target.value);
                }}
                aria-label="Pick Master worksheet"
                className="rounded border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-700"
              >
                <option value="">Use Workbook Sheet as Master...</option>
                {stagedWorkbook.sheetNames.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              onClick={() => masterInputRef.current?.click()}
              className="rounded border border-slate-200 bg-white px-3 py-1 font-medium text-slate-700 hover:bg-slate-100"
            >
              Upload Master File (.xlsx / .csv)
            </button>
            <input
              ref={masterInputRef}
              type="file"
              accept=".csv,.xlsx,.xls"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) void handleMasterFileUpload(file);
                e.target.value = '';
              }}
            />
          </div>
        </div>

        {parseError && (
          <div className="mt-4 flex items-start gap-2.5 rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
            <span>{parseError}</span>
          </div>
        )}
      </div>

      {/* Column Mapping & Validation Panel (shown when a file is staged) */}
      {parsedResult && stagedWorkbook && mapping && (
        <div className="rounded-lg border border-slate-200 bg-white p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 pb-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Worksheet Selection, Column Mapping &amp; Validation — {parsedResult.fileName}
              </h3>
              <p className="mt-0.5 text-xs text-slate-500 font-mono tabular-nums">
                {parsedResult.totalRawRows} raw rows · {parsedResult.validTransactions.length} valid debits ·{' '}
                {parsedResult.creditReversals.length} credit reversals ·{' '}
                {parsedResult.validationIssues.filter((i) => i.severity === 'error').length} fatal errors
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              {stagedWorkbook.sheetNames.length > 1 && (
                <div className="flex items-center gap-2">
                  <label className="text-xs font-medium text-slate-600">Worksheet:</label>
                  <select
                    value={stagedWorkbook.selectedSheet}
                    onChange={(e) => handleSheetChange(e.target.value)}
                    className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-900 focus:border-blue-600 focus:outline-none"
                  >
                    {stagedWorkbook.sheetNames.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <button
                type="button"
                disabled={!requiredFieldsMapped || parsedResult.validTransactions.length === 0}
                onClick={() =>
                  onApplyLedger(
                    parsedResult.validTransactions,
                    `${parsedResult.fileName} (${parsedResult.sheetName})`,
                    parsedResult.creditReversals,
                    stagedMasterRecords
                  )
                }
                className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50 whitespace-nowrap shrink-0"
              >
                <Play className="h-3.5 w-3.5" />
                Run Forensic Analysis on {parsedResult.validTransactions.length} Rows
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {(
              [
                ['transactionId', 'Transaction ID'],
                ['date', 'Transaction Date *'],
                ['vendorName', 'Vendor Name *'],
                ['invoiceNumber', 'Invoice Number'],
                ['amount', 'Amount *'],
                ['description', 'Description'],
                ['paymentReference', 'Payment Ref'],
                ['department', 'Department'],
                ['approvedBy', 'Approved By'],
              ] as Array<[keyof ColumnMapping, string]>
            ).map(([field, label]) => (
              <div key={field}>
                <label className="block text-[11px] font-medium text-slate-600">
                  {label}
                </label>
                <select
                  value={mapping[field]}
                  onChange={(e) => updateMappingField(field, e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
                >
                  <option value="">-- Not Mapped --</option>
                  {stagedWorkbook.headers.map((h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>

          {/* Validation Issues Table */}
          {parsedResult.validationIssues.length > 0 ? (
            <div className="space-y-2">
              <h4 className="text-xs font-semibold text-slate-800">
                Data Validation Log ({parsedResult.validationIssues.length} items)
              </h4>
              <div className="max-h-52 overflow-y-auto rounded-md border border-slate-200">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="sticky top-0 bg-slate-50 text-[11px] text-slate-600 border-b border-slate-200">
                    <tr>
                      <th className="px-3 py-2">Row</th>
                      <th className="px-3 py-2">Severity</th>
                      <th className="px-3 py-2">Field</th>
                      <th className="px-3 py-2">Raw Value</th>
                      <th className="px-3 py-2">Validation Message</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {parsedResult.validationIssues.slice(0, 100).map((issue, idx) => (
                      <tr key={idx}>
                        <td className="px-3 py-1.5 font-mono tabular-nums text-slate-700">
                          {issue.rowIndex}
                        </td>
                        <td className="px-3 py-1.5 font-medium">
                          <span
                            className={
                              issue.severity === 'error'
                                ? 'text-rose-700'
                                : 'text-amber-700'
                            }
                          >
                            {issue.severity === 'error' ? 'Error' : 'Warning'}
                          </span>
                        </td>
                        <td className="px-3 py-1.5 text-slate-800">{issue.field}</td>
                        <td className="px-3 py-1.5 font-mono text-slate-500 max-w-[140px] truncate">
                          {issue.rawValue || '—'}
                        </td>
                        <td className="px-3 py-1.5 text-slate-700">{issue.message}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <div className="flex items-center gap-2 text-xs text-emerald-700">
              <CheckCircle2 className="h-4 w-4" />
              All {parsedResult.validTransactions.length} rows passed schema, date, and numeric amount validation cleanly.
            </div>
          )}
        </div>
      )}

      {/* Ledger Data Preview Table */}
      <div className="rounded-lg border border-slate-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              {parsedResult
                ? `Staged File Preview: ${parsedResult.fileName}`
                : `Active Ledger Preview: ${activeDatasetName}`}
            </h3>
            <p className="text-xs text-slate-500 font-mono tabular-nums">
              {displayTxns.length} debit entries · {displayCredits.length} credit/reversal rows · Page{' '}
              {previewPage} of {totalPages}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={previewPage <= 1}
              onClick={() => setPreviewPage((p) => Math.max(1, p - 1))}
              className="rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={previewPage >= totalPages}
              onClick={() => setPreviewPage((p) => Math.min(totalPages, p + 1))}
              className="rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-medium text-slate-600">
                <th className="px-4 py-2.5">Txn ID</th>
                <th className="px-4 py-2.5">Date</th>
                <th className="px-4 py-2.5">Vendor Name</th>
                <th className="px-4 py-2.5">Invoice No</th>
                <th className="px-4 py-2.5">Description</th>
                <th className="px-4 py-2.5 text-right">Amount</th>
                <th className="px-4 py-2.5">Payment Ref</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {pagedTxns.map((t) => (
                <tr key={`${t.rowIndex}-${t.transactionId}`} className="hover:bg-slate-50">
                  <td className="px-4 py-2 font-mono font-medium text-slate-900 whitespace-nowrap">
                    {t.transactionId}
                  </td>
                  <td className="px-4 py-2 font-mono tabular-nums text-slate-600 whitespace-nowrap">
                    {t.dateIso}
                    {t.timestamp ? ` ${t.timestamp}` : ''}
                  </td>
                  <td className="px-4 py-2 font-medium text-slate-900 max-w-[200px] truncate">
                    {t.vendorName}
                  </td>
                  <td className="px-4 py-2 font-mono text-slate-600 whitespace-nowrap">
                    {t.invoiceNumber || '—'}
                  </td>
                  <td className="px-4 py-2 text-slate-600 max-w-[260px] truncate">
                    {t.description}
                  </td>
                  <td className="px-4 py-2 text-right font-mono font-medium tabular-nums text-slate-900 whitespace-nowrap">
                    {formatCurrency(t.amount, currency)}
                  </td>
                  <td className="px-4 py-2 font-mono text-slate-500 whitespace-nowrap">
                    {t.paymentReference}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
