import React, { useState } from 'react';
import { Check, RotateCcw } from 'lucide-react';
import {
  CurrencyCode,
  DEFAULT_FORENSIC_SETTINGS,
  ForensicSettings,
} from '../types/forensics';

interface SettingsViewProps {
  settings: ForensicSettings;
  onSaveSettings: (next: ForensicSettings) => void;
}

export const SettingsView: React.FC<SettingsViewProps> = ({
  settings,
  onSaveSettings,
}) => {
  const [draft, setDraft] = useState<ForensicSettings>(settings);
  const [savedToast, setSavedToast] = useState(false);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onSaveSettings(draft);
    setSavedToast(true);
    setTimeout(() => setSavedToast(false), 2500);
  };

  const handleReset = () => {
    setDraft(DEFAULT_FORENSIC_SETTINGS);
    onSaveSettings(DEFAULT_FORENSIC_SETTINGS);
    setSavedToast(true);
    setTimeout(() => setSavedToast(false), 2500);
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-6">
      {/* Engagement & Reporting Metadata */}
      <div className="rounded-lg border border-slate-200 bg-white p-6 space-y-5">
        <div className="border-b border-slate-100 pb-3">
          <h2 className="text-base font-semibold text-slate-900">
            Engagement Metadata &amp; Currency
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Appears on PDF and Excel investigation workpapers and configures display currency formatting.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-slate-700">Audit Firm Name</label>
            <input
              type="text"
              value={draft.firmName}
              onChange={(e) => setDraft({ ...draft, firmName: e.target.value })}
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Lead Forensic Auditor</label>
            <input
              type="text"
              value={draft.auditorName}
              onChange={(e) => setDraft({ ...draft, auditorName: e.target.value })}
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Engagement Reference</label>
            <input
              type="text"
              value={draft.engagementRef}
              onChange={(e) => setDraft({ ...draft, engagementRef: e.target.value })}
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="block text-xs font-medium text-slate-700">Client Entity Name</label>
            <input
              type="text"
              value={draft.clientEntity}
              onChange={(e) => setDraft({ ...draft, clientEntity: e.target.value })}
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Ledger Currency</label>
            <select
              value={draft.currencyCode}
              onChange={(e) =>
                setDraft({ ...draft, currencyCode: e.target.value as CurrencyCode })
              }
              className="mt-1.5 w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            >
              <option value="INR">INR (₹)</option>
              <option value="USD">USD ($)</option>
              <option value="EUR">EUR (€)</option>
              <option value="GBP">GBP (£)</option>
            </select>
          </div>
        </div>
      </div>

      {/* Deterministic Thresholds */}
      <div className="rounded-lg border border-slate-200 bg-white p-6 space-y-5">
        <div className="border-b border-slate-100 pb-3">
          <h2 className="text-base font-semibold text-slate-900">
            Deterministic Forensic Rule Thresholds
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Adjust sensitivity parameters for Modules A–D. Applying settings immediately recalculates all deterministic findings.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-slate-700">
              Duplicate Payment Window (Days)
            </label>
            <input
              type="number"
              min={1}
              max={90}
              value={draft.duplicateDayWindow}
              onChange={(e) =>
                setDraft({ ...draft, duplicateDayWindow: Math.max(1, Number(e.target.value)) })
              }
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Round Figure Multiple
            </label>
            <input
              type="number"
              min={100}
              step={500}
              value={draft.roundMultiple}
              onChange={(e) =>
                setDraft({ ...draft, roundMultiple: Math.max(100, Number(e.target.value)) })
              }
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Minimum Round Amount Threshold
            </label>
            <input
              type="number"
              min={1000}
              step={1000}
              value={draft.minRoundAmount}
              onChange={(e) =>
                setDraft({ ...draft, minRoundAmount: Math.max(1000, Number(e.target.value)) })
              }
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Vendor Historical Outlier Multiplier (x Median)
            </label>
            <input
              type="number"
              min={1.5}
              max={20}
              step={0.5}
              value={draft.vendorOutlierMultiplier}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  vendorOutlierMultiplier: Math.max(1.5, Number(e.target.value)),
                })
              }
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Global Statistical Outlier Z-Score
            </label>
            <input
              type="number"
              min={1.5}
              max={6}
              step={0.1}
              value={draft.globalZScoreThreshold}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  globalZScoreThreshold: Math.max(1.5, Number(e.target.value)),
                })
              }
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Approval Threshold Limit (Split Test)
            </label>
            <input
              type="number"
              min={5000}
              step={5000}
              value={draft.approvalThreshold}
              onChange={(e) =>
                setDraft({ ...draft, approvalThreshold: Math.max(5000, Number(e.target.value)) })
              }
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Split Window (Rolling Days)
            </label>
            <input
              type="number"
              min={1}
              max={30}
              value={draft.splitWindowDays}
              onChange={(e) =>
                setDraft({ ...draft, splitWindowDays: Math.max(1, Number(e.target.value)) })
              }
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Near-Threshold Proximity (%)
            </label>
            <input
              type="number"
              min={50}
              max={99}
              value={Math.round(draft.nearThresholdPct * 100)}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  nearThresholdPct: Math.min(0.99, Math.max(0.5, Number(e.target.value) / 100)),
                })
              }
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Workday Start (Hr)
              </label>
              <input
                type="number"
                min={0}
                max={12}
                value={draft.businessHoursStart}
                onChange={(e) =>
                  setDraft({ ...draft, businessHoursStart: Number(e.target.value) })
                }
                className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Workday End (Hr)
              </label>
              <input
                type="number"
                min={13}
                max={23}
                value={draft.businessHoursEnd}
                onChange={(e) =>
                  setDraft({ ...draft, businessHoursEnd: Number(e.target.value) })
                }
                className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Fuzzy Vendor Similarity (%)
            </label>
            <input
              type="number"
              min={50}
              max={99}
              value={Math.round(draft.fuzzyVendorThreshold * 100)}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  fuzzyVendorThreshold: Math.min(0.99, Math.max(0.5, Number(e.target.value) / 100)),
                })
              }
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Relative Size Factor (RSF x)
            </label>
            <input
              type="number"
              min={1.5}
              max={20}
              step={0.5}
              value={draft.rsfThreshold}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  rsfThreshold: Math.max(1.5, Number(e.target.value)),
                })
              }
              className="mt-1.5 w-full rounded-md border border-slate-200 px-3 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
          <button
            type="button"
            onClick={handleReset}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset to CA Defaults
          </button>

          <div className="flex items-center gap-3">
            {savedToast && (
              <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700">
                <Check className="h-3.5 w-3.5" />
                Settings applied and ledger re-scanned
              </span>
            )}
            <button
              type="submit"
              className="rounded-md bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700 whitespace-nowrap shrink-0"
            >
              Apply &amp; Re-run Forensic Scan
            </button>
          </div>
        </div>
      </div>
    </form>
  );
};
