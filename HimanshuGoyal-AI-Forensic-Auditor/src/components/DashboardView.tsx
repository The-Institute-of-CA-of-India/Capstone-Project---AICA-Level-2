import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowUpDown,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  PauseCircle,
  Play,
  Plus,
  RotateCcw,
  Search,
  ShieldAlert,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { formatCurrency } from '../lib/forensicsEngine';
import type {
  AIInvestigationReport,
  AuditTaskItem,
  CurrencyCode,
  DispositionStatus,
  FindingDisposition,
  ForensicAnalysisResult,
  ForensicModuleId,
  RiskPriority,
  TransactionRecord,
} from '../types/forensics';
import {
  BenfordChart,
  PerformanceTrendChart,
  RiskDonutChart,
  TimelineAnomalyChart,
} from './Charts';

interface DashboardViewProps {
  transactions: TransactionRecord[];
  analysis: ForensicAnalysisResult;
  currency: CurrencyCode;
  aiReport: AIInvestigationReport | null;
  dispositions: Record<string, FindingDisposition>;
  tasks: AuditTaskItem[];
  onUpsertTask: (task: AuditTaskItem) => void;
  onDeleteTask: (taskId: string) => void;
  globalSearch: string;
  onGlobalSearchChange: (q: string) => void;
  onNavigateToAI: () => void;
  onNavigateToUpload: () => void;
  onNavigateToTests: (module?: ForensicModuleId) => void;
  onSelectTransaction: (txnId: string) => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  transactions,
  analysis,
  currency,
  aiReport,
  dispositions,
  tasks,
  onUpsertTask,
  onDeleteTask,
  globalSearch,
  onGlobalSearchChange,
  onNavigateToAI,
  onNavigateToUpload,
  onNavigateToTests,
  onSelectTransaction,
}) => {
  const [selectedVendor, setSelectedVendor] = useState<string>('ALL');
  const [selectedPriority, setSelectedPriority] = useState<RiskPriority | 'ALL'>('ALL');
  const [selectedModule, setSelectedModule] = useState<ForensicModuleId | 'ALL'>('ALL');
  const [selectedDisposition, setSelectedDisposition] = useState<DispositionStatus | 'ALL'>('ALL');
  const [dateFrom, setDateFrom] = useState<string>('');
  const [dateTo, setDateTo] = useState<string>('');
  const [minAmount, setMinAmount] = useState<string>('');
  const [maxAmount, setMaxAmount] = useState<string>('');
  const [sortBy, setSortBy] = useState<'priority' | 'amount' | 'date'>('priority');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');

  // Interactive card state matching Practive-style layout
  const [breakdownMode, setBreakdownMode] = useState<'rules' | 'vendors'>('rules');
  const [expandedKey, setExpandedKey] = useState<string | null>(null);
  const [chartTab, setChartTab] = useState<'trend' | 'timeline' | 'benford'>('trend');
  const [selectedBenfordDigit, setSelectedBenfordDigit] = useState<number | null>(null);

  // Interactive Audit Fieldwork To-Do queue
  const [todoTab, setTodoTab] = useState<'pending' | 'in_review' | 'completed'>('pending');
  const [showAddTask, setShowAddTask] = useState(false);
  const [newTaskTitle, setNewTaskTitle] = useState('');

  const addCustomTask = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = newTaskTitle.trim();
    if (!trimmed) return;
    onUpsertTask({
      id: `task-${Date.now()}`,
      title: trimmed,
      txnId: '',
      status: todoTab,
    });
    setNewTaskTitle('');
    setShowAddTask(false);
  };

  const cycleTaskStatus = (id: string) => {
    const target = tasks.find((t) => t.id === id);
    if (!target) return;
    const nextStatus: AuditTaskItem['status'] =
      target.status === 'pending'
        ? 'in_review'
        : target.status === 'in_review'
        ? 'completed'
        : 'pending';
    onUpsertTask({ ...target, status: nextStatus });
  };

  const toggleCompleteTask = (id: string) => {
    const target = tasks.find((t) => t.id === id);
    if (!target) return;
    onUpsertTask({
      ...target,
      status: target.status === 'completed' ? 'pending' : 'completed',
    });
  };

  const deleteTask = (id: string) => {
    onDeleteTask(id);
  };

  const uniqueVendors = useMemo(() => {
    const set = new Set(analysis.findings.map((f) => f.vendorName));
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [analysis.findings]);

  // Findings filtered by top priority tab + vendor dropdown for the breakdown card
  const cardScopedFindings = useMemo(() => {
    return analysis.findings.filter((f) => {
      if (selectedPriority !== 'ALL' && f.priority !== selectedPriority) return false;
      if (selectedVendor !== 'ALL' && f.vendorName !== selectedVendor) return false;
      return true;
    });
  }, [analysis.findings, selectedPriority, selectedVendor]);

  // Rule-category or Vendor rows for the left breakdown list
  const breakdownRows = useMemo(() => {
    if (breakdownMode === 'rules') {
      const groupMap = new Map<
        string,
        {
          key: string;
          label: string;
          module: ForensicModuleId;
          count: number;
          value: number;
          items: typeof cardScopedFindings;
        }
      >();
      cardScopedFindings.forEach((f) => {
        const key = `${f.module}:${f.subType}`;
        const existing = groupMap.get(key) ?? {
          key,
          label: f.subType,
          module: f.module,
          count: 0,
          value: 0,
          items: [],
        };
        existing.count += 1;
        existing.value += f.amount;
        existing.items.push(f);
        groupMap.set(key, existing);
      });
      return Array.from(groupMap.values()).sort((a, b) => b.count - a.count || b.value - a.value);
    }

    const vMap = new Map<
      string,
      {
        key: string;
        label: string;
        module?: ForensicModuleId;
        count: number;
        value: number;
        items: typeof cardScopedFindings;
      }
    >();
    cardScopedFindings.forEach((f) => {
      const existing = vMap.get(f.vendorName) ?? {
        key: f.vendorName,
        label: f.vendorName,
        count: 0,
        value: 0,
        items: [],
      };
      existing.count += 1;
      existing.value += f.amount;
      existing.items.push(f);
      vMap.set(f.vendorName, existing);
    });
    return Array.from(vMap.values()).sort((a, b) => b.count - a.count || b.value - a.value);
  }, [cardScopedFindings, breakdownMode]);

  const maxBreakdownCount = Math.max(...breakdownRows.map((r) => r.count), 1);

  const netActiveExposure = useMemo(() => {
    const activeTxnIds = new Set<string>();
    analysis.findings.forEach((f) => {
      const status = dispositions[f.id]?.status ?? 'Open';
      if (status !== 'False Positive') {
        activeTxnIds.add(f.transactionId);
      }
    });
    return transactions
      .filter((t) => activeTxnIds.has(t.transactionId))
      .reduce((acc, t) => acc + t.amount, 0);
  }, [analysis.findings, dispositions, transactions]);

  const filteredFindings = useMemo(() => {
    const q = globalSearch.trim().toLowerCase();
    const minVal = minAmount !== '' ? Number(minAmount) : null;
    const maxVal = maxAmount !== '' ? Number(maxAmount) : null;

    const list = analysis.findings.filter((f) => {
      const dispStatus = dispositions[f.id]?.status ?? 'Open';
      if (selectedVendor !== 'ALL' && f.vendorName !== selectedVendor) return false;
      if (selectedPriority !== 'ALL' && f.priority !== selectedPriority) return false;
      if (selectedModule !== 'ALL' && f.module !== selectedModule) return false;
      if (selectedDisposition !== 'ALL' && dispStatus !== selectedDisposition) return false;
      if (dateFrom && f.dateIso < dateFrom) return false;
      if (dateTo && f.dateIso > dateTo) return false;
      if (minVal !== null && Number.isFinite(minVal) && f.amount < minVal) return false;
      if (maxVal !== null && Number.isFinite(maxVal) && f.amount > maxVal) return false;
      if (q) {
        const hay =
          `${f.transactionId} ${f.vendorName} ${f.invoiceNumber} ${f.description} ${f.subType} ${f.explanation}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const prioRank: Record<RiskPriority, number> = { High: 3, Medium: 2, Low: 1 };
    list.sort((a, b) => {
      let cmp = 0;
      if (sortBy === 'priority') {
        cmp = prioRank[a.priority] - prioRank[b.priority];
        if (cmp === 0) cmp = a.amount - b.amount;
      } else if (sortBy === 'amount') {
        cmp = a.amount - b.amount;
      } else {
        cmp = a.dateIso.localeCompare(b.dateIso);
      }
      return sortDir === 'asc' ? cmp : -cmp;
    });

    return list;
  }, [
    analysis.findings,
    dispositions,
    globalSearch,
    selectedVendor,
    selectedPriority,
    selectedModule,
    selectedDisposition,
    dateFrom,
    dateTo,
    minAmount,
    maxAmount,
    sortBy,
    sortDir,
  ]);

  const hasActiveFilters =
    globalSearch !== '' ||
    selectedVendor !== 'ALL' ||
    selectedPriority !== 'ALL' ||
    selectedModule !== 'ALL' ||
    selectedDisposition !== 'ALL' ||
    dateFrom !== '' ||
    dateTo !== '' ||
    minAmount !== '' ||
    maxAmount !== '';

  const resetFilters = () => {
    onGlobalSearchChange('');
    setSelectedVendor('ALL');
    setSelectedPriority('ALL');
    setSelectedModule('ALL');
    setSelectedDisposition('ALL');
    setDateFrom('');
    setDateTo('');
    setMinAmount('');
    setMaxAmount('');
  };

  const toggleSort = (col: 'priority' | 'amount' | 'date') => {
    if (sortBy === col) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortBy(col);
      setSortDir('desc');
    }
  };

  const clearBaselineCount = Math.max(
    0,
    analysis.totalTransactions - analysis.suspiciousTransactionCount
  );
  const visibleTasks = tasks.filter((t) => t.status === todoTab);

  return (
    <div className="space-y-5">
      {/* Page Title & Action Strip */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-xl font-semibold text-slate-900">
            Forensic Dashboard
          </h1>
          <p className="text-xs text-slate-500">
            {analysis.datasetName} · Total Value{' '}
            <span className="font-mono font-medium tabular-nums text-slate-800">
              {formatCurrency(analysis.totalValue, currency)}
            </span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={selectedModule}
            onChange={(e) => setSelectedModule(e.target.value as ForensicModuleId | 'ALL')}
            aria-label="Scope forensic module"
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 focus:border-blue-600 focus:outline-none"
          >
            <option value="ALL">Scope: All Modules</option>
            <option value="duplicates">Duplicates Only</option>
            <option value="split_transactions">Split Clusters Only</option>
            <option value="round_unusual">Round &amp; Outliers Only</option>
            <option value="weekend_date">Weekend &amp; Timing Only</option>
            <option value="advanced_forensics">Advanced (Fuzzy/Master/RSF/SSD)</option>
          </select>

          <button
            type="button"
            onClick={onNavigateToUpload}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-50 px-3.5 py-1.5 text-xs font-semibold text-blue-700 hover:bg-blue-100 transition-colors whitespace-nowrap shrink-0"
          >
            <Plus className="h-3.5 w-3.5" />
            Upload Ledger
          </button>
        </div>
      </div>

      {/* 5-Column Horizontal Unified Summary Strip (Clickable Metrics) */}
      <div className="grid grid-cols-2 divide-y sm:grid-cols-5 sm:divide-y-0 sm:divide-x divide-slate-200 rounded-2xl border border-slate-200/90 bg-white shadow-[0_1px_3px_rgba(15,23,42,0.03)]">
        <button
          type="button"
          onClick={() => {
            setSelectedPriority('ALL');
            setSelectedModule('ALL');
          }}
          className="flex items-center justify-center gap-3 px-4 py-4 text-left transition-colors hover:bg-slate-50/80 first:rounded-tl-2xl sm:first:rounded-l-2xl"
        >
          <span className="font-mono text-2xl font-bold tabular-nums text-amber-500">
            {analysis.suspiciousTransactionCount}
          </span>
          <div className="leading-tight">
            <div className="text-xs font-semibold text-slate-800">Flagged</div>
            <div className="text-[11px] text-slate-500">Transactions</div>
          </div>
        </button>

        <button
          type="button"
          onClick={resetFilters}
          className="flex items-center justify-center gap-3 px-4 py-4 text-left transition-colors hover:bg-slate-50/80"
        >
          <span className="font-mono text-2xl font-bold tabular-nums text-blue-600">
            {analysis.totalTransactions}
          </span>
          <div className="leading-tight">
            <div className="text-xs font-semibold text-slate-800">Analysed</div>
            <div className="text-[11px] text-slate-500">Total Ledger</div>
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigateToTests('benford')}
          className="flex items-center justify-center gap-3 px-4 py-4 text-left transition-colors hover:bg-slate-50/80"
        >
          <span className="font-mono text-2xl font-bold tabular-nums text-emerald-600">
            {clearBaselineCount}
          </span>
          <div className="leading-tight">
            <div className="text-xs font-semibold text-slate-800">Nominal</div>
            <div className="text-[11px] text-slate-500">Clear Items</div>
          </div>
        </button>

        <button
          type="button"
          onClick={() =>
            setSelectedPriority(selectedPriority === 'Medium' ? 'ALL' : 'Medium')
          }
          className={`flex items-center justify-center gap-3 px-4 py-4 text-left transition-colors hover:bg-slate-50/80 ${
            selectedPriority === 'Medium' ? 'bg-amber-50/60' : ''
          }`}
        >
          <span className="font-mono text-2xl font-bold tabular-nums text-orange-500">
            {analysis.priorityCounts.Medium}
          </span>
          <div className="leading-tight">
            <div className="text-xs font-semibold text-slate-800">Medium</div>
            <div className="text-[11px] text-slate-500">Priority Alerts</div>
          </div>
        </button>

        <button
          type="button"
          onClick={() =>
            setSelectedPriority(selectedPriority === 'High' ? 'ALL' : 'High')
          }
          className={`col-span-2 sm:col-span-1 flex items-center justify-center gap-3 px-4 py-4 text-left transition-colors hover:bg-slate-50/80 rounded-b-2xl sm:rounded-b-none sm:rounded-r-2xl ${
            selectedPriority === 'High' ? 'bg-rose-50/60' : ''
          }`}
        >
          <span className="font-mono text-2xl font-bold tabular-nums text-rose-600">
            {analysis.priorityCounts.High}
          </span>
          <div className="leading-tight">
            <div className="text-xs font-semibold text-slate-800">High</div>
            <div className="text-[11px] text-slate-500">Priority Alerts</div>
          </div>
        </button>
      </div>

      {/* Main 8/4 Asymmetric Workbench Grid */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12 items-start">
        {/* LEFT 8 COLUMNS */}
        <div className="space-y-5 lg:col-span-8">
          {/* Interactive Alerts & Summary Card (Modeled after Tasks + Task Summary) */}
          <div className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-[0_1px_3px_rgba(15,23,42,0.03)]">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <h2 className="text-base font-semibold text-slate-900">Alerts</h2>
                <select
                  value={selectedVendor}
                  onChange={(e) => setSelectedVendor(e.target.value)}
                  aria-label="Filter breakdown by vendor"
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 focus:border-blue-600 focus:outline-none"
                >
                  <option value="ALL">All Vendors</option>
                  {uniqueVendors.map((v) => (
                    <option key={v} value={v}>
                      {v}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex items-center gap-2">
                <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-[11px]">
                  <button
                    type="button"
                    onClick={() => {
                      setBreakdownMode('rules');
                      setExpandedKey(null);
                    }}
                    className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                      breakdownMode === 'rules'
                        ? 'bg-white text-slate-900 shadow-xs'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    By Rule
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setBreakdownMode('vendors');
                      setExpandedKey(null);
                    }}
                    className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                      breakdownMode === 'vendors'
                        ? 'bg-white text-slate-900 shadow-xs'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    By Vendor
                  </button>
                </div>

                <button
                  type="button"
                  onClick={() => onNavigateToTests()}
                  title="Open full Forensic Tests workbench"
                  className="inline-flex h-7 w-7 items-center justify-center rounded-lg border border-slate-200 text-blue-600 hover:bg-blue-50"
                >
                  <Plus className="h-4 w-4" />
                </button>
              </div>
            </div>

            {/* Segmented Pill-Rail Tabs (All | High Risk | Medium Risk | Low Risk) */}
            <div className="mt-4 inline-flex w-full sm:w-auto rounded-full bg-slate-100 p-1">
              {(
                [
                  ['ALL', 'All Alerts'],
                  ['High', 'High Risk'],
                  ['Medium', 'Medium Risk'],
                  ['Low', 'Low Risk'],
                ] as const
              ).map(([prio, label]) => {
                const active = selectedPriority === prio;
                return (
                  <button
                    key={prio}
                    type="button"
                    onClick={() => setSelectedPriority(prio)}
                    className={`flex-1 sm:flex-initial rounded-full px-4 py-1.5 text-xs font-medium transition-all whitespace-nowrap shrink-0 ${
                      active
                        ? 'bg-white text-slate-900 shadow-xs'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {label}
                  </button>
                );
              })}
            </div>

            {/* 2-Column Split Inside Card: Expandable Rule List + Alert Summary Donut */}
            <div className="mt-5 grid grid-cols-1 gap-6 md:grid-cols-12">
              {/* Left 7 cols: Interactive Expandable Rows with Blue Counts & Progress Bars */}
              <div className="md:col-span-7 divide-y divide-slate-100 max-h-[310px] overflow-y-auto pr-1">
                {breakdownRows.length === 0 ? (
                  <div className="py-10 text-center text-xs text-slate-500">
                    No alerts match the current priority and vendor filter.
                  </div>
                ) : (
                  breakdownRows.map((row) => {
                    const isExpanded = expandedKey === row.key;
                    const barPct = Math.max(8, (row.count / maxBreakdownCount) * 100);
                    return (
                      <div key={row.key} className="py-2.5">
                        <button
                          type="button"
                          onClick={() => {
                            setExpandedKey(isExpanded ? null : row.key);
                            if (breakdownMode === 'vendors') {
                              setSelectedVendor(
                                selectedVendor === row.label ? 'ALL' : row.label
                              );
                            } else if (row.module) {
                              setSelectedModule(
                                selectedModule === row.module ? 'ALL' : row.module
                              );
                            }
                          }}
                          className="grid w-full grid-cols-12 items-center gap-2 text-left text-xs hover:bg-slate-50/70 rounded px-1 py-1 transition-colors"
                        >
                          <div className="col-span-6 flex items-center gap-1.5 min-w-0">
                            {isExpanded ? (
                              <ChevronDown className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                            ) : (
                              <ChevronRight className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                            )}
                            <span className="truncate font-medium text-slate-800">
                              {row.label}
                            </span>
                          </div>
                          <div className="col-span-2 text-right font-mono font-semibold tabular-nums text-blue-600">
                            {row.count}
                          </div>
                          <div className="col-span-4 pl-2">
                            <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                              <div
                                className="h-full rounded-full bg-blue-600 transition-all duration-300"
                                style={{ width: `${barPct}%` }}
                              />
                            </div>
                          </div>
                        </button>

                        {isExpanded && (
                          <div className="mt-1.5 ml-5 space-y-1 border-l border-slate-200 pl-3">
                            {row.items.slice(0, 4).map((item) => (
                              <button
                                key={item.id}
                                type="button"
                                onClick={() => onSelectTransaction(item.transactionId)}
                                className="flex w-full items-center justify-between gap-2 rounded px-2 py-1 text-left text-[11px] hover:bg-blue-50/60"
                              >
                                <span className="truncate text-slate-600">
                                  <span className="font-mono font-medium text-slate-900">
                                    {item.transactionId}
                                  </span>{' '}
                                  · {item.vendorName}
                                </span>
                                <span className="shrink-0 font-mono tabular-nums text-slate-800">
                                  {formatCurrency(item.amount, currency)}
                                </span>
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>

              {/* Right 5 cols: Alert Summary Breakdown + Donut Ring */}
              <div className="md:col-span-5 flex flex-col justify-between gap-4 md:border-l md:border-slate-100 md:pl-5">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">Alert Summary</h3>
                  <div className="mt-3 flex items-center justify-between gap-3">
                    <div className="space-y-2.5 text-xs">
                      <button
                        type="button"
                        onClick={() =>
                          setSelectedPriority(selectedPriority === 'High' ? 'ALL' : 'High')
                        }
                        className="flex items-center gap-2.5 text-left hover:opacity-80"
                      >
                        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-rose-50 text-rose-600">
                          <ShieldAlert className="h-3.5 w-3.5" />
                        </span>
                        <div>
                          <div className="text-[11px] text-slate-500">High Risk</div>
                          <div className="font-mono font-semibold tabular-nums text-slate-900">
                            {analysis.priorityCounts.High}
                          </div>
                        </div>
                      </button>

                      <button
                        type="button"
                        onClick={() =>
                          setSelectedPriority(
                            selectedPriority === 'Medium' ? 'ALL' : 'Medium'
                          )
                        }
                        className="flex items-center gap-2.5 text-left hover:opacity-80"
                      >
                        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-amber-50 text-amber-600">
                          <PauseCircle className="h-3.5 w-3.5" />
                        </span>
                        <div>
                          <div className="text-[11px] text-slate-500">Medium Risk</div>
                          <div className="font-mono font-semibold tabular-nums text-slate-900">
                            {analysis.priorityCounts.Medium}
                          </div>
                        </div>
                      </button>

                      <button
                        type="button"
                        onClick={() =>
                          setSelectedPriority(selectedPriority === 'Low' ? 'ALL' : 'Low')
                        }
                        className="flex items-center gap-2.5 text-left hover:opacity-80"
                      >
                        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-blue-50 text-blue-600">
                          <Clock className="h-3.5 w-3.5" />
                        </span>
                        <div>
                          <div className="text-[11px] text-slate-500">Low Risk</div>
                          <div className="font-mono font-semibold tabular-nums text-slate-900">
                            {analysis.priorityCounts.Low}
                          </div>
                        </div>
                      </button>

                      <button
                        type="button"
                        onClick={resetFilters}
                        className="flex items-center gap-2.5 text-left hover:opacity-80"
                      >
                        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                        </span>
                        <div>
                          <div className="text-[11px] text-slate-500">Clear Items</div>
                          <div className="font-mono font-semibold tabular-nums text-slate-900">
                            {clearBaselineCount}
                          </div>
                        </div>
                      </button>
                    </div>

                    <RiskDonutChart
                      highCount={analysis.priorityCounts.High}
                      mediumCount={analysis.priorityCounts.Medium}
                      lowCount={analysis.priorityCounts.Low}
                      clearCount={clearBaselineCount}
                      selectedPriority={selectedPriority}
                      onSelectPriority={setSelectedPriority}
                    />
                  </div>
                </div>

                <div className="rounded-xl bg-[#EDF2FA] px-4 py-2.5 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-600">Net Active Exposure</span>
                    <span className="font-mono font-bold tabular-nums text-slate-900">
                      {formatCurrency(netActiveExposure, currency)}
                    </span>
                  </div>
                  {netActiveExposure !== analysis.suspiciousValue && (
                    <div className="flex items-center justify-between text-[11px] text-slate-500">
                      <span>Gross Flagged (before False Positives)</span>
                      <span className="font-mono tabular-nums">
                        {formatCurrency(analysis.suspiciousValue, currency)}
                      </span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Card 2: Performance / Benford / Scatter Interactive Monitor */}
          <div className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-[0_1px_3px_rgba(15,23,42,0.03)]">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-slate-900">
                Anomaly Performance &amp; Distribution
              </h2>
              <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setChartTab('trend')}
                  className={`rounded-md px-3 py-1 font-medium transition-colors ${
                    chartTab === 'trend'
                      ? 'bg-white text-slate-900 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Weekly Exposure
                </button>
                <button
                  type="button"
                  onClick={() => setChartTab('timeline')}
                  className={`rounded-md px-3 py-1 font-medium transition-colors ${
                    chartTab === 'timeline'
                      ? 'bg-white text-slate-900 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Txn Scatter
                </button>
                <button
                  type="button"
                  onClick={() => setChartTab('benford')}
                  className={`rounded-md px-3 py-1 font-medium transition-colors ${
                    chartTab === 'benford'
                      ? 'bg-white text-slate-900 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Benford&apos;s Law
                </button>
              </div>
            </div>

            {chartTab === 'trend' && (
              <PerformanceTrendChart
                transactions={transactions}
                findings={analysis.findings}
                currency={currency}
                onSelectDateBucket={(start, end) => {
                  setDateFrom(start);
                  setDateTo(end);
                }}
              />
            )}

            {chartTab === 'timeline' && (
              <TimelineAnomalyChart
                transactions={transactions}
                findings={analysis.findings}
                currency={currency}
                onSelectTransactionId={onSelectTransaction}
              />
            )}

            {chartTab === 'benford' && (
              <BenfordChart
                benford={analysis.benford}
                selectedDigit={selectedBenfordDigit}
                onSelectDigit={setSelectedBenfordDigit}
              />
            )}
          </div>
        </div>

        {/* RIGHT 4 COLUMNS (Actionable Forensic Rail) */}
        <div className="space-y-5 lg:col-span-4">
          {/* Card 1: AI Investigator Launchpad (Modeled after Attendance Check-In card) */}
          <div className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-[0_1px_3px_rgba(15,23,42,0.03)] space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-900">
                AI Investigator
              </h2>
              <span className="font-mono text-[11px] text-slate-500">
                Gemini Reasoning
              </span>
            </div>

            <div className="rounded-xl bg-[#F2F6FC] p-5 text-center space-y-3">
              <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-white text-blue-600 shadow-xs">
                <Sparkles className="h-5 w-5" />
              </div>
              <p className="text-xs font-medium text-slate-700">
                {aiReport
                  ? `AI report ready · ${aiReport.suspiciousPatterns.length} patterns & ${aiReport.recommendedProcedures.length} audit procedures`
                  : `${analysis.findings.length} deterministic alerts ready for AI hypothesis analysis`}
              </p>
              <button
                type="button"
                onClick={onNavigateToAI}
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-[#1D63EB] px-4 py-2.5 text-xs font-semibold text-white hover:bg-blue-700 transition-colors"
              >
                <Play className="h-3.5 w-3.5 fill-current" />
                {aiReport ? 'Open AI Investigation' : 'Run AI Investigation'}
              </button>
            </div>

            <div>
              <div className="text-xs font-medium text-slate-600">
                Statistical Scope Summary
              </div>
              <div className="mt-2 flex items-center gap-3 rounded-xl bg-[#F6F8FB] p-3.5">
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
                  <CheckCircle2 className="h-4 w-4" />
                </span>
                <div className="min-w-0">
                  <div className="text-[11px] text-slate-500">
                    Split Clusters &amp; Benford MAD
                  </div>
                  <div className="font-mono text-sm font-semibold tabular-nums text-slate-900">
                    {analysis.splitClusters.length} clusters ·{' '}
                    {analysis.benford.applicable
                      ? `MAD ${analysis.benford.mad.toFixed(4)}`
                      : 'N < 30'}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Card 2: Audit Fieldwork To-Do Queue (Interactive with Pending | In Review | Verified) */}
          <div className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-[0_1px_3px_rgba(15,23,42,0.03)]">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-900">
                Audit To-Do
              </h2>
              <button
                type="button"
                onClick={() => setShowAddTask((v) => !v)}
                aria-label="Add audit fieldwork task"
                className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-blue-600 hover:bg-blue-50"
              >
                <Plus className="h-4 w-4" />
              </button>
            </div>

            {showAddTask && (
              <form onSubmit={addCustomTask} className="mt-3 flex items-center gap-2">
                <input
                  type="text"
                  value={newTaskTitle}
                  onChange={(e) => setNewTaskTitle(e.target.value)}
                  placeholder="Add fieldwork check (e.g. Verify UTR...)"
                  className="flex-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
                />
                <button
                  type="submit"
                  className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
                >
                  Add
                </button>
              </form>
            )}

            <div className="mt-3 grid grid-cols-3 border-b border-slate-200 text-xs">
              {(
                [
                  ['pending', 'Pending'],
                  ['in_review', 'In Review'],
                  ['completed', 'Verified'],
                ] as const
              ).map(([tabKey, label]) => {
                const active = todoTab === tabKey;
                const count = tasks.filter((t) => t.status === tabKey).length;
                return (
                  <button
                    key={tabKey}
                    type="button"
                    onClick={() => setTodoTab(tabKey)}
                    className={`border-b-2 pb-2.5 text-center font-medium transition-colors whitespace-nowrap ${
                      active
                        ? 'border-blue-600 text-blue-700'
                        : 'border-transparent text-slate-500 hover:text-slate-800'
                    }`}
                  >
                    {label} ({count})
                  </button>
                );
              })}
            </div>

            <div className="mt-3 max-h-[290px] space-y-2 overflow-y-auto pr-1">
              {visibleTasks.length === 0 ? (
                <div className="py-8 text-center text-xs text-slate-400">
                  No tasks in this queue. Click + to add an audit action.
                </div>
              ) : (
                visibleTasks.map((task) => (
                  <div
                    key={task.id}
                    className="group flex items-start gap-2.5 rounded-xl border border-slate-100 bg-slate-50/60 p-3 hover:border-slate-200 hover:bg-white transition-colors"
                  >
                    <button
                      type="button"
                      onClick={() => toggleCompleteTask(task.id)}
                      aria-label={
                        task.status === 'completed'
                          ? 'Mark task pending'
                          : 'Mark task verified'
                      }
                      className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border transition-colors ${
                        task.status === 'completed'
                          ? 'border-emerald-600 bg-emerald-600 text-white'
                          : 'border-slate-300 bg-white hover:border-blue-600'
                      }`}
                    >
                      {task.status === 'completed' && <Check className="h-3 w-3" />}
                    </button>

                    <div className="min-w-0 flex-1">
                      <p
                        className={`text-xs leading-snug ${
                          task.status === 'completed'
                            ? 'text-slate-400 line-through'
                            : 'text-slate-800'
                        }`}
                      >
                        {task.title}
                      </p>
                      <div className="mt-1.5 flex items-center gap-2 text-[11px]">
                        {task.txnId && (
                          <button
                            type="button"
                            onClick={() => onSelectTransaction(task.txnId!)}
                            className="font-mono font-medium text-blue-600 hover:underline"
                          >
                            {task.txnId}
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => cycleTaskStatus(task.id)}
                          className="text-slate-500 hover:text-slate-800"
                        >
                          Move status &rarr;
                        </button>
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => deleteTask(task.id)}
                      aria-label="Remove task"
                      className="opacity-0 group-hover:opacity-100 text-slate-400 hover:text-rose-600 transition-opacity"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Full Investigation Findings Register Table */}
      <div className="rounded-2xl border border-slate-200/90 bg-white shadow-[0_1px_3px_rgba(15,23,42,0.03)]">
        <div className="border-b border-slate-200 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Investigation Findings Register
              </h2>
              <p className="text-xs text-slate-500">
                Click any row to inspect full transaction metadata and linked anomalies · Showing{' '}
                <span className="font-mono font-medium text-slate-800 tabular-nums">
                  {filteredFindings.length}
                </span>{' '}
                of{' '}
                <span className="font-mono tabular-nums">{analysis.findings.length}</span> alerts
              </p>
            </div>

            {hasActiveFilters && (
              <button
                type="button"
                onClick={resetFilters}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 whitespace-nowrap shrink-0"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Reset Filters
              </button>
            )}
          </div>

          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
            <div className="relative lg:col-span-2">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={globalSearch}
                onChange={(e) => onGlobalSearchChange(e.target.value)}
                placeholder="Filter by Txn ID, invoice, vendor, narration..."
                className="w-full rounded-lg border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
              />
            </div>

            <select
              value={selectedVendor}
              onChange={(e) => setSelectedVendor(e.target.value)}
              aria-label="Table vendor filter"
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-blue-600 focus:outline-none"
            >
              <option value="ALL">All Flagged Vendors</option>
              {uniqueVendors.map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>

            <select
              value={selectedModule}
              onChange={(e) => setSelectedModule(e.target.value as ForensicModuleId | 'ALL')}
              aria-label="Table module filter"
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-blue-600 focus:outline-none"
            >
              <option value="ALL">All Forensic Modules</option>
              <option value="duplicates">Duplicate Transactions</option>
              <option value="split_transactions">Split Transactions</option>
              <option value="round_unusual">Round &amp; Unusual Amounts</option>
              <option value="weekend_date">Weekend &amp; Date Timing</option>
              <option value="advanced_forensics">Advanced (Fuzzy/Master/RSF/SSD)</option>
            </select>

            <select
              value={selectedDisposition}
              onChange={(e) =>
                setSelectedDisposition(e.target.value as DispositionStatus | 'ALL')
              }
              aria-label="Table disposition filter"
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-blue-600 focus:outline-none"
            >
              <option value="ALL">All Dispositions</option>
              <option value="Open">Open</option>
              <option value="Query Raised">Query Raised</option>
              <option value="Confirmed Exception">Confirmed Exception</option>
              <option value="False Positive">False Positive</option>
            </select>

            <div className="flex items-center gap-1.5">
              <input
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                aria-label="From date"
                className="w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs font-mono text-slate-800 focus:border-blue-600 focus:outline-none"
              />
              <span className="text-slate-400 text-xs">-</span>
              <input
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                aria-label="To date"
                className="w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs font-mono text-slate-800 focus:border-blue-600 focus:outline-none"
              />
            </div>

            <div className="flex items-center gap-1.5 lg:col-span-2">
              <input
                type="number"
                value={minAmount}
                onChange={(e) => setMinAmount(e.target.value)}
                placeholder="Min amt"
                aria-label="Minimum amount"
                className="w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs font-mono text-slate-800 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
              />
              <input
                type="number"
                value={maxAmount}
                onChange={(e) => setMaxAmount(e.target.value)}
                placeholder="Max amt"
                aria-label="Maximum amount"
                className="w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs font-mono text-slate-800 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
              />
            </div>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/80 text-[11px] font-medium text-slate-600">
                <th className="px-4 py-2.5 whitespace-nowrap">
                  <button
                    type="button"
                    onClick={() => toggleSort('priority')}
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                  >
                    Priority <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-2.5 whitespace-nowrap">Status</th>
                <th className="px-4 py-2.5 whitespace-nowrap">Txn ID</th>
                <th className="px-4 py-2.5 whitespace-nowrap">
                  <button
                    type="button"
                    onClick={() => toggleSort('date')}
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                  >
                    Date <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-2.5 whitespace-nowrap">Vendor &amp; Invoice</th>
                <th className="px-4 py-2.5 text-right whitespace-nowrap">
                  <button
                    type="button"
                    onClick={() => toggleSort('amount')}
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                  >
                    Amount <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-2.5 whitespace-nowrap">Forensic Module</th>
                <th className="px-4 py-2.5">Analytical Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredFindings.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-500">
                    No forensic alerts match the selected filter criteria.
                  </td>
                </tr>
              ) : (
                filteredFindings.slice(0, 120).map((f) => {
                  const status = dispositions[f.id]?.status ?? 'Open';
                  const statusStyle =
                    status === 'Confirmed Exception'
                      ? 'text-rose-700 font-semibold'
                      : status === 'Query Raised'
                      ? 'text-amber-700 font-semibold'
                      : status === 'False Positive'
                      ? 'text-emerald-700'
                      : 'text-slate-500';
                  return (
                    <tr
                      key={f.id}
                      onClick={() => onSelectTransaction(f.transactionId)}
                      className={`cursor-pointer transition-colors hover:bg-blue-50/40 ${
                        status === 'False Positive' ? 'opacity-65' : ''
                      }`}
                    >
                      <td className="px-4 py-2.5 whitespace-nowrap">
                        <PriorityText priority={f.priority} />
                      </td>
                      <td className={`px-4 py-2.5 whitespace-nowrap text-[11px] ${statusStyle}`}>
                        {status}
                      </td>
                      <td className="px-4 py-2.5 font-mono font-medium text-blue-700 whitespace-nowrap">
                        {f.transactionId}
                      </td>
                      <td className="px-4 py-2.5 font-mono tabular-nums text-slate-600 whitespace-nowrap">
                        {f.dateIso}
                        {f.timestamp ? ` ${f.timestamp.slice(0, 5)}` : ''}
                      </td>
                      <td className="px-4 py-2.5 max-w-[230px]">
                        <div className="truncate font-medium text-slate-900">{f.vendorName}</div>
                        <div className="truncate font-mono text-[11px] text-slate-500">
                          {f.invoiceNumber || 'No Invoice'}
                        </div>
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono font-medium tabular-nums text-slate-900 whitespace-nowrap">
                        {formatCurrency(f.amount, currency)}
                      </td>
                      <td className="px-4 py-2.5 whitespace-nowrap">
                        <div className="font-medium text-slate-800">{f.moduleLabel}</div>
                        <div className="text-[11px] text-slate-500">{f.metricLabel}</div>
                      </td>
                      <td className="px-4 py-2.5 text-slate-600 max-w-md">
                        <p className="line-clamp-2">{f.explanation}</p>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export const PriorityText: React.FC<{ priority: RiskPriority }> = ({ priority }) => {
  if (priority === 'High') {
    return (
      <span className="inline-flex items-center gap-1.5 font-medium text-rose-700">
        <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
        High
      </span>
    );
  }
  if (priority === 'Medium') {
    return (
      <span className="inline-flex items-center gap-1.5 font-medium text-amber-700">
        <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
        Medium
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 font-medium text-blue-700">
      <span className="h-2 w-2 rounded-sm bg-blue-600 shrink-0" />
      Low
    </span>
  );
};
