import React, { useState } from 'react';
import { formatCurrency } from '../lib/forensicsEngine';
import type {
  BenfordAnalysisResult,
  CurrencyCode,
  ForensicFinding,
  ForensicModuleId,
  VendorRiskSummary,
} from '../types/forensics';

// ============================================================================
// 1. BENFORD'S LAW INTERACTIVE CHART (Dual Bar + Theoretical Curve)
// ============================================================================
interface BenfordChartProps {
  benford: BenfordAnalysisResult;
  selectedDigit: number | null;
  onSelectDigit: (digit: number | null) => void;
}

export const BenfordChart: React.FC<BenfordChartProps> = ({
  benford,
  selectedDigit,
  onSelectDigit,
}) => {
  const [hoveredDigit, setHoveredDigit] = useState<number | null>(null);

  if (!benford.applicable) {
    return (
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-6 text-center">
        <p className="text-sm font-medium text-slate-900">Benford&apos;s Law Not Applicable</p>
        <p className="mt-1 text-xs text-slate-600">{benford.reasonIfNotApplicable}</p>
      </div>
    );
  }

  const maxPct = Math.max(
    35,
    ...benford.digits.map((d) => Math.max(d.actualPct, d.expectedPct))
  );

  const width = 680;
  const height = 270;
  const padLeft = 44;
  const padRight = 20;
  const padTop = 24;
  const padBottom = 38;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;
  const slotW = plotW / 9;

  const yForPct = (pct: number) => padTop + plotH - (pct / maxPct) * plotH;

  // Theoretical Benford smooth polyline points
  const linePoints = benford.digits
    .map((d, i) => {
      const cx = padLeft + i * slotW + slotW / 2;
      const cy = yForPct(d.expectedPct);
      return `${cx},${cy}`;
    })
    .join(' ');

  const activeStat =
    benford.digits.find((d) => d.digit === (hoveredDigit ?? selectedDigit)) ?? null;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-5 text-xs text-slate-600">
          <span className="inline-flex items-center gap-2">
            <span className="inline-block h-2.5 w-2.5 rounded-sm bg-blue-600" />
            Actual Ledger %
          </span>
          <span className="inline-flex items-center gap-2">
            <span className="inline-block h-2.5 w-2.5 rounded-sm bg-rose-600" />
            Significant Deviation (Z &gt; 1.96)
          </span>
          <span className="inline-flex items-center gap-2">
            <span className="inline-block h-0.5 w-4 bg-slate-900" />
            Benford Theoretical %
          </span>
        </div>
        {activeStat ? (
          <div className="text-xs font-mono tabular-nums text-slate-700">
            Digit {activeStat.digit}: Actual {activeStat.actualPct.toFixed(1)}% ({activeStat.actualCount}) vs Expected{' '}
            {activeStat.expectedPct.toFixed(1)}% · Diff{' '}
            <span className={activeStat.deviationPct > 0 ? 'text-rose-600 font-semibold' : 'text-blue-600 font-semibold'}>
              {activeStat.deviationPct >= 0 ? '+' : ''}
              {activeStat.deviationPct.toFixed(1)}%
            </span>
          </div>
        ) : (
          <span className="text-xs text-slate-500">Click any digit bar to inspect matching transactions</span>
        )}
      </div>

      <div className="w-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="h-auto w-full min-w-[520px] select-none"
          role="img"
          aria-label="Benford's Law First-Digit Distribution Chart"
        >
          {/* Horizontal gridlines */}
          {[0, 10, 20, 30, 40].map((tick) => {
            if (tick > maxPct + 2) return null;
            const y = yForPct(tick);
            return (
              <g key={tick}>
                <line
                  x1={padLeft}
                  y1={y}
                  x2={width - padRight}
                  y2={y}
                  stroke="#e2e8f0"
                  strokeDasharray={tick === 0 ? undefined : '3 3'}
                />
                <text
                  x={padLeft - 8}
                  y={y + 3.5}
                  textAnchor="end"
                  className="fill-slate-500 text-[10px] font-mono"
                >
                  {tick}%
                </text>
              </g>
            );
          })}

          {/* Bars for digits 1..9 */}
          {benford.digits.map((d, i) => {
            const barW = Math.min(34, slotW * 0.56);
            const x = padLeft + i * slotW + (slotW - barW) / 2;
            const y = yForPct(d.actualPct);
            const h = Math.max(2, padTop + plotH - y);
            const isSelected = selectedDigit === d.digit;
            const isHovered = hoveredDigit === d.digit;
            const fill = d.isSignificant
              ? isSelected
                ? '#9f1239'
                : '#e11d48'
              : isSelected
              ? '#1d4ed8'
              : '#2563eb';

            return (
              <g
                key={d.digit}
                className="cursor-pointer"
                onMouseEnter={() => setHoveredDigit(d.digit)}
                onMouseLeave={() => setHoveredDigit(null)}
                onClick={() => onSelectDigit(isSelected ? null : d.digit)}
              >
                {/* Invisible hit area */}
                <rect
                  x={padLeft + i * slotW}
                  y={padTop}
                  width={slotW}
                  height={plotH + padBottom}
                  fill={isHovered || isSelected ? 'rgba(37, 99, 235, 0.05)' : 'transparent'}
                />
                <rect
                  x={x}
                  y={y}
                  width={barW}
                  height={h}
                  rx={3}
                  fill={fill}
                  opacity={selectedDigit && !isSelected ? 0.5 : 0.92}
                />
                <text
                  x={x + barW / 2}
                  y={y - 5}
                  textAnchor="middle"
                  className="fill-slate-700 text-[9.5px] font-mono tabular-nums"
                >
                  {d.actualPct.toFixed(1)}%
                </text>
                <text
                  x={x + barW / 2}
                  y={padTop + plotH + 18}
                  textAnchor="middle"
                  className={`text-[11px] font-mono ${
                    isSelected ? 'fill-blue-700 font-bold' : 'fill-slate-700'
                  }`}
                >
                  {d.digit}
                </text>
              </g>
            );
          })}

          {/* Expected Benford polyline */}
          <polyline
            fill="none"
            stroke="#0f172a"
            strokeWidth="2"
            points={linePoints}
          />
          {benford.digits.map((d, i) => {
            const cx = padLeft + i * slotW + slotW / 2;
            const cy = yForPct(d.expectedPct);
            return (
              <circle
                key={`dot-${d.digit}`}
                cx={cx}
                cy={cy}
                r={3.5}
                fill="#ffffff"
                stroke="#0f172a"
                strokeWidth="2"
              />
            );
          })}

          {/* X-axis label */}
          <text
            x={padLeft + plotW / 2}
            y={height - 4}
            textAnchor="middle"
            className="fill-slate-500 text-[10px]"
          >
            Leading Non-Zero Digit (1–9)
          </text>
        </svg>
      </div>
    </div>
  );
};

// ============================================================================
// 2. VENDOR RISK CONCENTRATION CHART
// ============================================================================
interface VendorRiskChartProps {
  vendors: VendorRiskSummary[];
  currency: CurrencyCode;
  selectedVendor: string;
  onSelectVendor: (vendorName: string) => void;
}

export const VendorRiskChart: React.FC<VendorRiskChartProps> = ({
  vendors,
  currency,
  selectedVendor,
  onSelectVendor,
}) => {
  const topFlagged = vendors.filter((v) => v.flaggedCount > 0).slice(0, 7);

  if (topFlagged.length === 0) {
    return (
      <div className="flex h-52 items-center justify-center text-xs text-slate-500">
        No vendor risk alerts detected under current thresholds.
      </div>
    );
  }

  const maxFlaggedVal = Math.max(...topFlagged.map((v) => v.flaggedValue), 1);

  return (
    <div className="space-y-2.5">
      {topFlagged.map((v) => {
        const widthPct = Math.max(6, (v.flaggedValue / maxFlaggedVal) * 100);
        const isActive = selectedVendor === v.vendorName;
        const barColor =
          v.highestPriority === 'High'
            ? 'bg-rose-600'
            : v.highestPriority === 'Medium'
            ? 'bg-amber-500'
            : 'bg-blue-600';

        return (
          <button
            key={v.vendorName}
            type="button"
            onClick={() => onSelectVendor(isActive ? 'ALL' : v.vendorName)}
            className={`w-full rounded-md border px-3 py-2 text-left transition-colors ${
              isActive
                ? 'border-blue-600 bg-blue-50/70'
                : 'border-slate-100 bg-white hover:border-slate-300 hover:bg-slate-50'
            }`}
          >
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="truncate font-medium text-slate-900">{v.vendorName}</span>
              <span className="shrink-0 font-mono tabular-nums text-slate-700">
                {formatCurrency(v.flaggedValue, currency)}
              </span>
            </div>
            <div className="mt-1.5 flex items-center gap-3">
              <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100">
                <div
                  className={`h-full rounded-full ${barColor}`}
                  style={{ width: `${widthPct}%` }}
                />
              </div>
              <span className="shrink-0 text-[11px] font-mono tabular-nums text-slate-500">
                {v.flaggedCount}/{v.transactionCount} flagged · {v.highestPriority}
              </span>
            </div>
          </button>
        );
      })}
    </div>
  );
};

// ============================================================================
// 3. MODULE BREAKDOWN CHART
// ============================================================================
interface ModuleChartProps {
  findings: ForensicFinding[];
  activeModule: ForensicModuleId | 'ALL';
  onSelectModule: (mod: ForensicModuleId | 'ALL') => void;
}

const MODULE_META: Array<{ id: ForensicModuleId; label: string }> = [
  { id: 'duplicates', label: 'Duplicate Transactions' },
  { id: 'split_transactions', label: 'Split Transactions' },
  { id: 'round_unusual', label: 'Round & Unusual Amounts' },
  { id: 'weekend_date', label: 'Weekend & Date Timing' },
  { id: 'advanced_forensics', label: 'Advanced Forensics (Fuzzy/RSF/SSD)' },
];

export const ModuleBreakdownChart: React.FC<ModuleChartProps> = ({
  findings,
  activeModule,
  onSelectModule,
}) => {
  const counts = MODULE_META.map((m) => {
    const items = findings.filter((f) => f.module === m.id);
    return {
      ...m,
      total: items.length,
      high: items.filter((i) => i.priority === 'High').length,
      medium: items.filter((i) => i.priority === 'Medium').length,
      low: items.filter((i) => i.priority === 'Low').length,
    };
  });

  const maxTotal = Math.max(...counts.map((c) => c.total), 1);

  return (
    <div className="space-y-3">
      {counts.map((c) => {
        const isActive = activeModule === c.id;
        const highW = (c.high / maxTotal) * 100;
        const medW = (c.medium / maxTotal) * 100;
        const lowW = (c.low / maxTotal) * 100;

        return (
          <button
            key={c.id}
            type="button"
            onClick={() => onSelectModule(isActive ? 'ALL' : c.id)}
            className={`w-full rounded-md border px-3 py-2.5 text-left transition-colors ${
              isActive
                ? 'border-blue-600 bg-blue-50/70'
                : 'border-slate-100 bg-white hover:border-slate-300 hover:bg-slate-50'
            }`}
          >
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="font-medium text-slate-900">{c.label}</span>
              <span className="font-mono tabular-nums text-slate-600">
                {c.total} alerts · {c.high}H / {c.medium}M / {c.low}L
              </span>
            </div>
            <div className="mt-2 flex h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
              {c.high > 0 && (
                <div className="h-full bg-rose-600" style={{ width: `${highW}%` }} />
              )}
              {c.medium > 0 && (
                <div className="h-full bg-amber-500" style={{ width: `${medW}%` }} />
              )}
              {c.low > 0 && (
                <div className="h-full bg-blue-600" style={{ width: `${lowW}%` }} />
              )}
            </div>
          </button>
        );
      })}
      <div className="flex items-center gap-4 pt-1 text-[11px] text-slate-500">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-sm bg-rose-600" /> High
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-sm bg-amber-500" /> Medium
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-sm bg-blue-600" /> Low
        </span>
      </div>
    </div>
  );
};

// ============================================================================
// 4. TRANSACTION ANOMALY TIMELINE SCATTER CHART
// ============================================================================
interface TimelineAnomalyChartProps {
  transactions: Array<{
    transactionId: string;
    dateIso: string;
    vendorName: string;
    amount: number;
  }>;
  findings: ForensicFinding[];
  currency: CurrencyCode;
  onSelectTransactionId: (txnId: string) => void;
}

export const TimelineAnomalyChart: React.FC<TimelineAnomalyChartProps> = ({
  transactions,
  findings,
  currency,
  onSelectTransactionId,
}) => {
  const [hoveredTxn, setHoveredTxn] = useState<{
    transactionId: string;
    dateIso: string;
    vendorName: string;
    amount: number;
    priority: string;
  } | null>(null);

  if (transactions.length === 0) {
    return (
      <div className="flex h-48 items-center justify-center text-xs text-slate-500">
        No transactions available for timeline plotting.
      </div>
    );
  }

  const prioByTxn = new Map<string, 'High' | 'Medium' | 'Low'>();
  const rank = { High: 3, Medium: 2, Low: 1 };
  findings.forEach((f) => {
    const existing = prioByTxn.get(f.transactionId);
    if (!existing || rank[f.priority] > rank[existing]) {
      prioByTxn.set(f.transactionId, f.priority);
    }
  });

  const sorted = [...transactions].sort((a, b) => a.dateIso.localeCompare(b.dateIso));
  const minTs = Date.parse(`${sorted[0].dateIso}T00:00:00Z`);
  const maxTs = Math.max(
    minTs + 86400000,
    Date.parse(`${sorted[sorted.length - 1].dateIso}T00:00:00Z`)
  );
  const maxAmt = Math.max(...sorted.map((t) => t.amount), 1);

  const width = 760;
  const height = 220;
  const padL = 62;
  const padR = 20;
  const padT = 18;
  const padB = 30;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const xForDate = (iso: string) => {
    const ts = Date.parse(`${iso}T00:00:00Z`);
    return padL + ((ts - minTs) / (maxTs - minTs)) * plotW;
  };
  const yForAmt = (amt: number) => padT + plotH - (amt / maxAmt) * plotH;

  const yTicks = [0, maxAmt * 0.5, maxAmt];
  const midIso = new Date((minTs + maxTs) / 2).toISOString().slice(0, 10);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex items-center gap-4 text-slate-600">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-slate-300" /> Clear
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-rose-600" /> High Risk
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> Medium Risk
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-blue-600" /> Low Risk
          </span>
        </div>
        <div className="min-h-[18px] text-xs font-mono tabular-nums text-slate-700">
          {hoveredTxn ? (
            <span>
              {hoveredTxn.transactionId} · {hoveredTxn.dateIso} · {hoveredTxn.vendorName} ·{' '}
              {formatCurrency(hoveredTxn.amount, currency)} ({hoveredTxn.priority})
            </span>
          ) : (
            <span className="font-sans text-slate-500">Hover or click any point to inspect</span>
          )}
        </div>
      </div>

      <div className="w-full overflow-x-auto">
        <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full min-w-[560px]">
          {yTicks.map((val, i) => {
            const y = yForAmt(val);
            return (
              <g key={i}>
                <line
                  x1={padL}
                  y1={y}
                  x2={width - padR}
                  y2={y}
                  stroke="#e2e8f0"
                  strokeDasharray={val === 0 ? undefined : '3 3'}
                />
                <text
                  x={padL - 8}
                  y={y + 3.5}
                  textAnchor="end"
                  className="fill-slate-500 text-[9.5px] font-mono tabular-nums"
                >
                  {val >= 1000 ? `${Math.round(val / 1000)}k` : Math.round(val)}
                </text>
              </g>
            );
          })}

          {[sorted[0].dateIso, midIso, sorted[sorted.length - 1].dateIso].map((d, i) => {
            const x = i === 0 ? padL : i === 1 ? padL + plotW / 2 : width - padR;
            return (
              <text
                key={`${d}-${i}`}
                x={x}
                y={height - 8}
                textAnchor={i === 0 ? 'start' : i === 2 ? 'end' : 'middle'}
                className="fill-slate-500 text-[10px] font-mono"
              >
                {d}
              </text>
            );
          })}

          {/* Normal points first, flagged on top */}
          {sorted
            .filter((t) => !prioByTxn.has(t.transactionId))
            .map((t) => (
              <circle
                key={t.transactionId}
                cx={xForDate(t.dateIso)}
                cy={yForAmt(t.amount)}
                r={3}
                fill="#cbd5e1"
                opacity={0.75}
                className="cursor-pointer"
                onMouseEnter={() =>
                  setHoveredTxn({ ...t, priority: 'Clear' })
                }
                onMouseLeave={() => setHoveredTxn(null)}
                onClick={() => onSelectTransactionId(t.transactionId)}
              />
            ))}

          {sorted
            .filter((t) => prioByTxn.has(t.transactionId))
            .map((t) => {
              const prio = prioByTxn.get(t.transactionId)!;
              const fill =
                prio === 'High'
                  ? '#e11d48'
                  : prio === 'Medium'
                  ? '#d97706'
                  : '#2563eb';
              return (
                <circle
                  key={t.transactionId}
                  cx={xForDate(t.dateIso)}
                  cy={yForAmt(t.amount)}
                  r={prio === 'High' ? 5.2 : 4.2}
                  fill={fill}
                  stroke="#ffffff"
                  strokeWidth={1.2}
                  className="cursor-pointer"
                  onMouseEnter={() =>
                    setHoveredTxn({ ...t, priority: prio })
                  }
                  onMouseLeave={() => setHoveredTxn(null)}
                  onClick={() => onSelectTransactionId(t.transactionId)}
                />
              );
            })}
        </svg>
      </div>
    </div>
  );
};

// ============================================================================
// 5. RISK SUMMARY DONUT RING CHART
// ============================================================================
interface RiskDonutChartProps {
  highCount: number;
  mediumCount: number;
  lowCount: number;
  clearCount: number;
  selectedPriority: 'ALL' | 'High' | 'Medium' | 'Low';
  onSelectPriority: (prio: 'ALL' | 'High' | 'Medium' | 'Low') => void;
}

export const RiskDonutChart: React.FC<RiskDonutChartProps> = ({
  highCount,
  mediumCount,
  lowCount,
  clearCount,
  selectedPriority,
  onSelectPriority,
}) => {
  const total = Math.max(1, highCount + mediumCount + lowCount + clearCount);
  const radius = 38;
  const circumference = 2 * Math.PI * radius;

  const segments: Array<{
    key: 'High' | 'Medium' | 'Low' | 'ALL';
    label: string;
    count: number;
    color: string;
  }> = [
    { key: 'ALL', label: 'Clear', count: clearCount, color: '#22c55e' },
    { key: 'Low', label: 'Low', count: lowCount, color: '#2563eb' },
    { key: 'Medium', label: 'Medium', count: mediumCount, color: '#f59e0b' },
    { key: 'High', label: 'High', count: highCount, color: '#e11d48' },
  ];

  let cumulativeOffset = 0;

  return (
    <div className="relative flex items-center justify-center">
      <svg width="112" height="112" viewBox="0 0 112 112" className="-rotate-90">
        <circle
          cx="56"
          cy="56"
          r={radius}
          fill="none"
          stroke="#f1f5f9"
          strokeWidth="12"
        />
        {segments.map((seg) => {
          if (seg.count <= 0) return null;
          const segLen = (seg.count / total) * circumference;
          const dashArray = `${Math.max(0, segLen - 2)} ${circumference}`;
          const dashOffset = -cumulativeOffset;
          cumulativeOffset += segLen;
          const isDimmed =
            selectedPriority !== 'ALL' && seg.key !== selectedPriority;

          return (
            <circle
              key={seg.label}
              cx="56"
              cy="56"
              r={radius}
              fill="none"
              stroke={seg.color}
              strokeWidth="12"
              strokeDasharray={dashArray}
              strokeDashoffset={dashOffset}
              strokeLinecap="butt"
              opacity={isDimmed ? 0.25 : 0.95}
              className="cursor-pointer transition-opacity duration-200"
              onClick={() =>
                onSelectPriority(
                  seg.key === 'ALL' || selectedPriority === seg.key ? 'ALL' : seg.key
                )
              }
            />
          );
        })}
      </svg>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-mono text-sm font-bold tabular-nums text-slate-900">
          {Math.round(((highCount + mediumCount + lowCount) / total) * 100)}%
        </span>
        <span className="text-[10px] text-slate-500">Alerted</span>
      </div>
    </div>
  );
};

// ============================================================================
// 6. PERFORMANCE / ANOMALY SPIKE LINE CHART
// ============================================================================
interface PerformanceTrendChartProps {
  transactions: Array<{
    transactionId: string;
    dateIso: string;
    amount: number;
  }>;
  findings: ForensicFinding[];
  currency: CurrencyCode;
  onSelectDateBucket?: (dateStart: string, dateEnd: string) => void;
}

export const PerformanceTrendChart: React.FC<PerformanceTrendChartProps> = ({
  transactions,
  findings,
  currency,
  onSelectDateBucket,
}) => {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (transactions.length === 0) {
    return (
      <div className="flex h-40 items-center justify-center text-xs text-slate-500">
        No ledger dates available.
      </div>
    );
  }

  const flaggedIds = new Set(findings.map((f) => f.transactionId));
  const sorted = [...transactions].sort((a, b) => a.dateIso.localeCompare(b.dateIso));

  // Bucket into chronological weeks (by YYYY-MM-DD week start Monday)
  const bucketMap = new Map<
    string,
    { label: string; startDate: string; endDate: string; totalAmt: number; flaggedAmt: number; flaggedCount: number; totalCount: number }
  >();

  sorted.forEach((t) => {
    const dt = new Date(`${t.dateIso}T00:00:00Z`);
    const day = dt.getUTCDay();
    const diffToMon = (day + 6) % 7;
    const monday = new Date(dt.getTime() - diffToMon * 86400000);
    const sunday = new Date(monday.getTime() + 6 * 86400000);
    const key = monday.toISOString().slice(0, 10);
    const entry = bucketMap.get(key) ?? {
      label: `${key.slice(5)}`,
      startDate: key,
      endDate: sunday.toISOString().slice(0, 10),
      totalAmt: 0,
      flaggedAmt: 0,
      flaggedCount: 0,
      totalCount: 0,
    };
    entry.totalAmt += t.amount;
    entry.totalCount += 1;
    if (flaggedIds.has(t.transactionId)) {
      entry.flaggedAmt += t.amount;
      entry.flaggedCount += 1;
    }
    bucketMap.set(key, entry);
  });

  const buckets = Array.from(bucketMap.values());
  const maxVal = Math.max(...buckets.map((b) => b.flaggedAmt), 1);

  const width = 620;
  const height = 165;
  const padL = 50;
  const padR = 20;
  const padT = 18;
  const padB = 28;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const xFor = (i: number) =>
    buckets.length === 1 ? padL + plotW / 2 : padL + (i / (buckets.length - 1)) * plotW;
  const yFor = (val: number) => padT + plotH - (val / maxVal) * plotH;

  const points = buckets.map((b, i) => `${xFor(i)},${yFor(b.flaggedAmt)}`).join(' ');
  const areaPoints = `${padL},${padT + plotH} ${points} ${xFor(buckets.length - 1)},${padT + plotH}`;
  const hovered = hoveredIdx !== null ? buckets[hoveredIdx] : null;

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="text-slate-500">
          Weekly Flagged Disbursement Exposure
        </span>
        <span className="font-mono tabular-nums text-slate-700 min-h-[16px]">
          {hovered
            ? `Wk ${hovered.label}: ${formatCurrency(hovered.flaggedAmt, currency)} (${hovered.flaggedCount} flagged / ${hovered.totalCount} txns)`
            : 'Click any node to filter table by week'}
        </span>
      </div>

      <div className="w-full overflow-x-auto">
        <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full min-w-[460px]">
          <defs>
            <linearGradient id="flaggedAreaGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#1d63eb" stopOpacity="0.18" />
              <stop offset="100%" stopColor="#1d63eb" stopOpacity="0.0" />
            </linearGradient>
          </defs>

          {[0, 0.5, 1].map((ratio, idx) => {
            const val = maxVal * ratio;
            const y = yFor(val);
            return (
              <g key={idx}>
                <line
                  x1={padL}
                  y1={y}
                  x2={width - padR}
                  y2={y}
                  stroke="#e2e8f0"
                  strokeDasharray={ratio === 0 ? undefined : '3 3'}
                />
                <text
                  x={padL - 8}
                  y={y + 3.5}
                  textAnchor="end"
                  className="fill-slate-400 text-[9.5px] font-mono tabular-nums"
                >
                  {val >= 100000
                    ? `${(val / 100000).toFixed(1)}L`
                    : val >= 1000
                    ? `${Math.round(val / 1000)}k`
                    : Math.round(val)}
                </text>
              </g>
            );
          })}

          <polygon points={areaPoints} fill="url(#flaggedAreaGrad)" />
          <polyline
            fill="none"
            stroke="#1d63eb"
            strokeWidth="2.2"
            strokeLinejoin="round"
            points={points}
          />

          {buckets.map((b, i) => {
            const cx = xFor(i);
            const cy = yFor(b.flaggedAmt);
            const isHovered = hoveredIdx === i;
            const showLabel =
              buckets.length <= 8 || i === 0 || i === buckets.length - 1 || i % 3 === 0;

            return (
              <g
                key={b.startDate}
                className="cursor-pointer"
                onMouseEnter={() => setHoveredIdx(i)}
                onMouseLeave={() => setHoveredIdx(null)}
                onClick={() => onSelectDateBucket?.(b.startDate, b.endDate)}
              >
                <circle
                  cx={cx}
                  cy={cy}
                  r={isHovered ? 5.5 : 3.8}
                  fill="#ffffff"
                  stroke="#1d63eb"
                  strokeWidth={isHovered ? 2.5 : 2}
                />
                {showLabel && (
                  <text
                    x={cx}
                    y={height - 8}
                    textAnchor="middle"
                    className="fill-slate-400 text-[9.5px] font-mono"
                  >
                    {b.label}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
};


