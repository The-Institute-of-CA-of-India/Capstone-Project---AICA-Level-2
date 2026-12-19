import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  FileCheck2,
  FileUp,
  Loader2,
  Save,
  ShieldAlert,
  X,
} from 'lucide-react';
import { formatCurrency } from '../lib/forensicsEngine';
import type {
  CurrencyCode,
  DispositionStatus,
  FindingDisposition,
  ForensicFinding,
  InvoiceEvidenceCheck,
  TransactionRecord,
} from '../types/forensics';
import { PriorityText } from './DashboardView';

interface TransactionDrawerProps {
  transaction: TransactionRecord | null;
  findings: ForensicFinding[];
  currency: CurrencyCode;
  auditorName: string;
  dispositions: Record<string, FindingDisposition>;
  evidenceChecks: InvoiceEvidenceCheck[];
  onSaveDisposition: (disposition: FindingDisposition) => void;
  onSaveEvidenceCheck: (check: InvoiceEvidenceCheck) => void;
  onClose: () => void;
  onSelectTransaction: (txnId: string) => void;
}

const DISPOSITION_OPTIONS: DispositionStatus[] = [
  'Open',
  'Query Raised',
  'Confirmed Exception',
  'False Positive',
];

const DISPOSITION_COLORS: Record<DispositionStatus, string> = {
  Open: 'border-slate-200 bg-slate-50 text-slate-700',
  'Query Raised': 'border-amber-200 bg-amber-50 text-amber-800',
  'Confirmed Exception': 'border-rose-200 bg-rose-50 text-rose-800',
  'False Positive': 'border-emerald-200 bg-emerald-50 text-emerald-800',
};

export const TransactionDrawer: React.FC<TransactionDrawerProps> = ({
  transaction,
  findings,
  currency,
  auditorName,
  dispositions,
  evidenceChecks,
  onSaveDisposition,
  onSaveEvidenceCheck,
  onClose,
  onSelectTransaction,
}) => {
  const [drafts, setDrafts] = useState<
    Record<string, { status: DispositionStatus; remark: string; evidenceRef: string }>
  >({});
  const [savedFlagId, setSavedFlagId] = useState<string | null>(null);

  const [verifying, setVerifying] = useState(false);
  const [verifyError, setVerifyError] = useState<string | null>(null);

  useEffect(() => {
    if (!transaction) return;
    const initial: Record<
      string,
      { status: DispositionStatus; remark: string; evidenceRef: string }
    > = {};
    findings
      .filter((f) => f.transactionId === transaction.transactionId)
      .forEach((f) => {
        const existing = dispositions[f.id];
        initial[f.id] = {
          status: existing?.status ?? 'Open',
          remark: existing?.remark ?? '',
          evidenceRef: existing?.evidenceRef ?? '',
        };
      });
    setDrafts(initial);
    setVerifyError(null);
    setSavedFlagId(null);
  }, [transaction, findings, dispositions]);

  if (!transaction) return null;

  const txnFindings = findings.filter(
    (f) => f.transactionId === transaction.transactionId
  );
  const txnChecks = evidenceChecks.filter(
    (c) => c.transactionId === transaction.transactionId
  );

  const handleSave = (f: ForensicFinding) => {
    const d = drafts[f.id] ?? { status: 'Open' as DispositionStatus, remark: '', evidenceRef: '' };
    onSaveDisposition({
      findingId: f.id,
      transactionId: f.transactionId,
      status: d.status,
      remark: d.remark.trim(),
      evidenceRef: d.evidenceRef.trim(),
      updatedByName: auditorName || 'Lead Auditor',
      updatedAt: new Date().toISOString(),
    });
    setSavedFlagId(f.id);
    setTimeout(() => setSavedFlagId((prev) => (prev === f.id ? null : prev)), 2200);
  };

  const handleInvoiceUpload = async (file: File) => {
    setVerifyError(null);
    const allowedTypes = ['image/png', 'image/jpeg', 'image/webp', 'application/pdf'];
    if (!allowedTypes.includes(file.type)) {
      setVerifyError('Unsupported document format. Upload PNG, JPEG, WEBP, or PDF.');
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setVerifyError('Document exceeds 10 MB size limit.');
      return;
    }

    setVerifying(true);
    try {
      const base64Data = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => {
          const res = String(reader.result ?? '');
          const commaIdx = res.indexOf(',');
          resolve(commaIdx >= 0 ? res.slice(commaIdx + 1) : res);
        };
        reader.onerror = () => reject(new Error('Failed to read document file.'));
        reader.readAsDataURL(file);
      });

      const resp = await fetch('/api/forensics/verify-evidence', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          transaction: {
            transactionId: transaction.transactionId,
            dateIso: transaction.dateIso,
            vendorName: transaction.vendorName,
            invoiceNumber: transaction.invoiceNumber,
            amount: transaction.amount,
            description: transaction.description,
          },
          currencyCode: currency,
          fileName: file.name,
          mimeType: file.type,
          base64Data,
        }),
      });

      const payload = await resp.json();
      if (!resp.ok) {
        throw new Error(payload.error || 'Invoice evidence verification failed.');
      }

      onSaveEvidenceCheck(payload.check as InvoiceEvidenceCheck);
    } catch (err: unknown) {
      setVerifyError(
        err instanceof Error ? err.message : 'Unable to verify supporting document.'
      );
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/40 backdrop-blur-[1px]">
      <div className="flex h-full w-full max-w-xl flex-col bg-white shadow-2xl border-l border-slate-200">
        <div className="flex items-center justify-between border-b border-slate-200 bg-slate-900 px-5 py-4 text-white">
          <div>
            <div className="font-mono text-xs text-blue-300">
              {transaction.transactionId} · Row #{transaction.rowIndex}
            </div>
            <h3 className="mt-0.5 text-sm font-semibold truncate max-w-md">
              {transaction.vendorName}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close transaction inspector"
            className="rounded p-1.5 text-slate-300 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          {/* Core Ledger Fields */}
          <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs">
            <div>
              <div className="text-slate-500">Transaction Amount</div>
              <div className="mt-0.5 font-mono text-base font-semibold tabular-nums text-slate-900">
                {formatCurrency(transaction.amount, currency)}
              </div>
            </div>
            <div>
              <div className="text-slate-500">Posting Date &amp; Time</div>
              <div className="mt-0.5 font-mono text-sm font-medium tabular-nums text-slate-900">
                {transaction.dateIso}
                {transaction.timestamp ? ` ${transaction.timestamp}` : ''}
              </div>
            </div>
            <div>
              <div className="text-slate-500">Invoice Number</div>
              <div className="mt-0.5 font-mono font-medium text-slate-900">
                {transaction.invoiceNumber || '—'}
              </div>
            </div>
            <div>
              <div className="text-slate-500">Payment Reference</div>
              <div className="mt-0.5 font-mono font-medium text-slate-900">
                {transaction.paymentReference}
              </div>
            </div>
            {transaction.department && (
              <div>
                <div className="text-slate-500">Department</div>
                <div className="mt-0.5 font-medium text-slate-900">
                  {transaction.department}
                </div>
              </div>
            )}
            {transaction.approvedBy && (
              <div>
                <div className="text-slate-500">Approved By</div>
                <div className="mt-0.5 font-medium text-slate-900">
                  {transaction.approvedBy}
                </div>
              </div>
            )}
            <div className="col-span-2 border-t border-slate-200 pt-2">
              <div className="text-slate-500">Ledger Narration / Description</div>
              <div className="mt-0.5 text-slate-900">{transaction.description}</div>
            </div>
          </div>

          {/* Forensic Alerts Triggered + Working-Paper Disposition */}
          <div>
            <h4 className="text-xs font-semibold text-slate-900">
              Forensic Alerts &amp; Working-Paper Disposition ({txnFindings.length})
            </h4>

            {txnFindings.length === 0 ? (
              <div className="mt-2 rounded-md border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
                No deterministic anomalies triggered for this transaction under active thresholds.
              </div>
            ) : (
              <div className="mt-2.5 space-y-3">
                {txnFindings.map((f) => {
                  const d = drafts[f.id] ?? {
                    status: dispositions[f.id]?.status ?? 'Open',
                    remark: dispositions[f.id]?.remark ?? '',
                    evidenceRef: dispositions[f.id]?.evidenceRef ?? '',
                  };
                  const currentStatus = dispositions[f.id]?.status ?? 'Open';

                  return (
                    <div
                      key={f.id}
                      className="rounded-lg border border-slate-200 bg-white p-4 space-y-3"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <span className="text-xs font-semibold text-slate-900">
                            {f.moduleLabel} — {f.subType}
                          </span>
                          <div className="mt-1 flex items-center gap-2">
                            <PriorityText priority={f.priority} />
                            <span
                              className={`inline-block rounded border px-1.5 py-0.5 text-[10px] font-medium ${DISPOSITION_COLORS[currentStatus]}`}
                            >
                              {currentStatus}
                            </span>
                          </div>
                        </div>
                      </div>

                      <p className="text-xs leading-relaxed text-slate-600">{f.explanation}</p>

                      {f.relatedTransactionIds.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-[11px] text-slate-500">Linked Txns:</span>
                          {f.relatedTransactionIds.map((peerId) => (
                            <button
                              key={peerId}
                              type="button"
                              onClick={() => onSelectTransaction(peerId)}
                              className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[11px] text-blue-700 hover:border-blue-600 hover:bg-blue-50"
                            >
                              {peerId}
                            </button>
                          ))}
                        </div>
                      )}

                      {/* Auditor Working-Paper Sign-off Form */}
                      <div className="rounded-md border border-slate-100 bg-slate-50 p-3 space-y-2.5">
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                          <div>
                            <label className="block text-[10px] font-medium text-slate-600">
                              Audit Disposition
                            </label>
                            <select
                              value={d.status}
                              onChange={(e) =>
                                setDrafts((prev) => ({
                                  ...prev,
                                  [f.id]: {
                                    ...d,
                                    status: e.target.value as DispositionStatus,
                                  },
                                }))
                              }
                              className="mt-1 w-full rounded border border-slate-200 bg-white px-2 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
                            >
                              {DISPOSITION_OPTIONS.map((opt) => (
                                <option key={opt} value={opt}>
                                  {opt}
                                </option>
                              ))}
                            </select>
                          </div>
                          <div>
                            <label className="block text-[10px] font-medium text-slate-600">
                              Working Paper / Evidence Ref
                            </label>
                            <input
                              type="text"
                              value={d.evidenceRef}
                              onChange={(e) =>
                                setDrafts((prev) => ({
                                  ...prev,
                                  [f.id]: { ...d, evidenceRef: e.target.value },
                                }))
                              }
                              placeholder="e.g. WP-AP-14 / GRN-992"
                              className="mt-1 w-full rounded border border-slate-200 bg-white px-2 py-1.5 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
                            />
                          </div>
                        </div>
                        <div>
                          <label className="block text-[10px] font-medium text-slate-600">
                            Auditor Remark / Clearance Rationale
                          </label>
                          <textarea
                            rows={2}
                            value={d.remark}
                            onChange={(e) =>
                              setDrafts((prev) => ({
                                ...prev,
                                [f.id]: { ...d, remark: e.target.value },
                              }))
                            }
                            placeholder="Document verification findings or client query note..."
                            className="mt-1 w-full rounded border border-slate-200 bg-white px-2 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
                          />
                        </div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[10px] text-slate-500">
                            {savedFlagId === f.id ? (
                              <span className="inline-flex items-center gap-1 font-medium text-emerald-700">
                                <CheckCircle2 className="h-3 w-3" />
                                Disposition recorded
                              </span>
                            ) : dispositions[f.id]?.updatedAt ? (
                              `Updated ${new Date(dispositions[f.id].updatedAt).toLocaleDateString()}`
                            ) : (
                              'Not yet signed off'
                            )}
                          </span>
                          <button
                            type="button"
                            onClick={() => handleSave(f)}
                            className="inline-flex items-center gap-1.5 rounded bg-slate-900 px-3 py-1.5 text-[11px] font-medium text-white hover:bg-slate-800 whitespace-nowrap"
                          >
                            <Save className="h-3 w-3" />
                            Save Disposition
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Multimodal Supporting Invoice / Voucher Verification */}
          <div className="rounded-lg border border-slate-200 bg-white p-4 space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h4 className="text-xs font-semibold text-slate-900 flex items-center gap-1.5">
                  <FileCheck2 className="h-3.5 w-3.5 text-blue-600" />
                  Supporting Invoice Evidence Verification (AI Vision)
                </h4>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  Upload a vendor invoice scan or PDF (max 10 MB) to cross-check printed vendor, invoice #, date, and amount against this ledger entry.
                </p>
              </div>
            </div>

            <label className="flex cursor-pointer items-center justify-center gap-2 rounded-md border border-dashed border-slate-300 bg-slate-50 px-4 py-3 text-xs font-medium text-slate-700 hover:border-blue-500 hover:bg-blue-50/40">
              {verifying ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
                  <span>Inspecting supporting document with Gemini Vision...</span>
                </>
              ) : (
                <>
                  <FileUp className="h-4 w-4 text-blue-600" />
                  <span>Upload Invoice Image or PDF (.png, .jpg, .webp, .pdf)</span>
                </>
              )}
              <input
                type="file"
                accept=".png,.jpg,.jpeg,.webp,.pdf"
                disabled={verifying}
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) void handleInvoiceUpload(file);
                  e.target.value = '';
                }}
              />
            </label>

            {verifyError && (
              <div className="rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
                {verifyError}
              </div>
            )}

            {txnChecks.length > 0 && (
              <div className="space-y-2.5 pt-1">
                {txnChecks.map((c) => {
                  const isMatch = c.verdict === 'Consistent';
                  const isBad = c.verdict === 'Discrepancy Found';
                  return (
                    <div
                      key={c.id}
                      className={`rounded-md border p-3 text-xs space-y-2 ${
                        isBad
                          ? 'border-rose-200 bg-rose-50/60'
                          : isMatch
                          ? 'border-emerald-200 bg-emerald-50/60'
                          : 'border-amber-200 bg-amber-50/60'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[11px] font-semibold text-slate-800 truncate">
                          {c.fileName}
                        </span>
                        <span
                          className={`inline-flex items-center gap-1 font-semibold ${
                            isBad
                              ? 'text-rose-700'
                              : isMatch
                              ? 'text-emerald-700'
                              : 'text-amber-700'
                          }`}
                        >
                          {isBad && <ShieldAlert className="h-3.5 w-3.5" />}
                          {c.verdict}
                        </span>
                      </div>

                      <p className="text-slate-700 leading-relaxed">{c.summary}</p>

                      <div className="grid grid-cols-2 gap-2 rounded border border-slate-200/80 bg-white/80 p-2 text-[11px]">
                        <div>
                          <span className="text-slate-500">Extracted Vendor: </span>
                          <span className="font-medium text-slate-900">{c.extractedVendor}</span>
                        </div>
                        <div>
                          <span className="text-slate-500">Extracted Inv #: </span>
                          <span className="font-mono font-medium text-slate-900">
                            {c.extractedInvoiceNo}
                          </span>
                        </div>
                        <div>
                          <span className="text-slate-500">Extracted Amount: </span>
                          <span className="font-mono font-medium text-slate-900">
                            {c.extractedAmount}
                          </span>
                        </div>
                        <div>
                          <span className="text-slate-500">Extracted Date: </span>
                          <span className="font-mono font-medium text-slate-900">
                            {c.extractedDate}
                          </span>
                        </div>
                      </div>

                      {c.discrepancies.length > 0 && (
                        <ul className="list-disc pl-4 space-y-0.5 text-[11px] text-rose-800">
                          {c.discrepancies.map((item, idx) => (
                            <li key={idx}>{item}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
