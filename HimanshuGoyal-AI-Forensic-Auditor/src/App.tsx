import React, { Component, useEffect, useMemo, useState } from 'react';
import type { User } from 'firebase/auth';
import {
  BrainCircuit,
  CheckCircle2,
  Cloud,
  CloudOff,
  FileBarChart2,
  FileSpreadsheet,
  FolderOpen,
  LayoutDashboard,
  Loader2,
  LogIn,
  LogOut,
  Menu,
  Save,
  Search,
  SearchCheck,
  Settings,
  Shield,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import {
  clearChatMessagesInFirestore,
  deleteAuditTaskFromFirestore,
  deleteEngagementWorkspace,
  listUserEngagements,
  loadEngagementWorkspace,
  saveChatMessageToFirestore,
  saveDispositionToFirestore,
  saveEngagementWorkspace,
  saveEvidenceCheckToFirestore,
  upsertAuditTaskToFirestore,
} from './lib/engagementStore';
import {
  auth,
  onAuthStateChanged,
  signInWithGoogle,
  signOutUser,
  testConnection,
} from './lib/firebase';
import { formatCurrency, runDeterministicForensics } from './lib/forensicsEngine';
import { getDemoLedgerData } from './lib/sampleLedger';
import type {
  AIChatMessage,
  AIInvestigationReport,
  AuditTaskItem,
  EngagementSummaryDoc,
  FindingDisposition,
  ForensicAnalysisResult,
  ForensicModuleId,
  ForensicSettings,
  InvoiceEvidenceCheck,
  MasterEntityRecord,
  TransactionRecord,
} from './types/forensics';
import { DEFAULT_FORENSIC_SETTINGS } from './types/forensics';
import { AIInvestigationView } from './components/AIInvestigationView';
import { DashboardView } from './components/DashboardView';
import { ForensicTestsView } from './components/ForensicTestsView';
import { ReportsView } from './components/ReportsView';
import { SettingsView } from './components/SettingsView';
import { TransactionDrawer } from './components/TransactionDrawer';
import { UploadView } from './components/UploadView';

type NavSection =
  | 'dashboard'
  | 'upload'
  | 'tests'
  | 'ai'
  | 'reports'
  | 'settings';

const NAV_ITEMS: Array<{
  id: NavSection;
  label: string;
  icon: typeof LayoutDashboard;
}> = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'upload', label: 'Upload Transactions', icon: Upload },
  { id: 'tests', label: 'Forensic Tests', icon: SearchCheck },
  { id: 'ai', label: 'AI Investigation', icon: BrainCircuit },
  { id: 'reports', label: 'Investigation Reports', icon: FileBarChart2 },
  { id: 'settings', label: 'Settings', icon: Settings },
];

class ErrorBoundary extends Component<
  { children: React.ReactNode },
  { hasError: boolean; message: string }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error.message || 'Unexpected application error.' };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-screen items-center justify-center bg-[#f3f6fa] p-6">
          <div className="max-w-md rounded-xl border border-rose-200 bg-white p-6 shadow-sm space-y-3">
            <h2 className="text-base font-semibold text-slate-900">
              Workspace Synchronization Notice
            </h2>
            <p className="text-xs leading-relaxed text-slate-600">{this.state.message}</p>
            <button
              type="button"
              onClick={() => this.setState({ hasError: false, message: '' })}
              className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
            >
              Return to Workbench
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

function buildSeedTasks(
  analysis: ForensicAnalysisResult,
  currency: ForensicSettings['currencyCode']
): AuditTaskItem[] {
  const tasks: AuditTaskItem[] = [];
  const seen = new Set<string>();

  analysis.findings
    .filter((f) => f.priority === 'High')
    .slice(0, 4)
    .forEach((f, idx) => {
      const key = `${f.module}-${f.vendorName}`;
      if (seen.has(key)) return;
      seen.add(key);
      tasks.push({
        id: `task-seed-${idx}-${f.transactionId}`,
        title:
          f.module === 'duplicates'
            ? `Verify duplicate invoice ${f.invoiceNumber || f.transactionId} (${f.vendorName})`
            : f.module === 'split_transactions'
            ? `Review split-payment cluster for ${f.vendorName} (${formatCurrency(
                f.clusterTotal ?? f.amount,
                currency
              )})`
            : `Inspect ${f.subType.toLowerCase()} — ${f.vendorName}`,
        txnId: f.transactionId,
        status: idx === 0 ? 'in_review' : 'pending',
      });
    });

  if (analysis.benford.applicable) {
    tasks.push({
      id: 'task-seed-benford',
      title: `Document Benford MAD (${analysis.benford.mad.toFixed(4)}) sampling rationale`,
      txnId: '',
      status: 'pending',
    });
  }

  return tasks;
}

const DEMO_DATASET_NAME = 'Apex_Manufacturing_AP_Ledger_FY26_Demo.csv';

function VeritasApp() {
  const initialDemo = useMemo(() => getDemoLedgerData(), []);

  const [activeSection, setActiveSection] = useState<NavSection>('dashboard');
  const [testsInitialTab, setTestsInitialTab] = useState<ForensicModuleId>('duplicates');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [globalSearch, setGlobalSearch] = useState('');
  const [searchFocused, setSearchFocused] = useState(false);

  const [settings, setSettings] = useState<ForensicSettings>(DEFAULT_FORENSIC_SETTINGS);
  const [transactions, setTransactions] = useState<TransactionRecord[]>(
    initialDemo.transactions
  );
  const [creditReversals, setCreditReversals] = useState<TransactionRecord[]>(
    initialDemo.creditReversals
  );
  const [masterRecords, setMasterRecords] = useState<MasterEntityRecord[]>(
    initialDemo.masterRecords
  );
  const [datasetName, setDatasetName] = useState<string>(DEMO_DATASET_NAME);
  const [aiReport, setAiReport] = useState<AIInvestigationReport | null>(null);
  const [inspectedTxnId, setInspectedTxnId] = useState<string | null>(null);

  // Firebase Auth & Cloud Engagement Persistence
  const [user, setUser] = useState<User | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [activeEngagementId, setActiveEngagementId] = useState<string | null>(null);
  const [savedEngagements, setSavedEngagements] = useState<EngagementSummaryDoc[]>([]);
  const [workspacesOpen, setWorkspacesOpen] = useState(false);
  const [cloudBusy, setCloudBusy] = useState(false);
  const [cloudFeedback, setCloudFeedback] = useState<{
    type: 'ok' | 'err';
    msg: string;
  } | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const analysis = useMemo(
    () =>
      runDeterministicForensics(
        transactions,
        settings,
        datasetName,
        creditReversals,
        masterRecords
      ),
    [transactions, settings, datasetName, creditReversals, masterRecords]
  );

  // Dispositions, Audit To-Do, Evidence Checks (synced to localStorage + Firestore when signed in)
  const [dispositions, setDispositions] = useState<Record<string, FindingDisposition>>(() => {
    try {
      const saved = localStorage.getItem(`veritas_disp_${DEMO_DATASET_NAME}`);
      return saved ? (JSON.parse(saved) as Record<string, FindingDisposition>) : {};
    } catch {
      return {};
    }
  });

  const [tasks, setTasks] = useState<AuditTaskItem[]>(() => {
    try {
      const saved = localStorage.getItem(`veritas_todo_${DEMO_DATASET_NAME}`);
      if (saved) return JSON.parse(saved) as AuditTaskItem[];
    } catch {
      // ignore
    }
    return buildSeedTasks(analysis, settings.currencyCode);
  });

  const [evidenceChecks, setEvidenceChecks] = useState<InvoiceEvidenceCheck[]>(() => {
    try {
      const saved = localStorage.getItem(`veritas_ev_${DEMO_DATASET_NAME}`);
      return saved ? (JSON.parse(saved) as InvoiceEvidenceCheck[]) : [];
    } catch {
      return [];
    }
  });

  const [chatHistory, setChatHistory] = useState<AIChatMessage[]>(() => {
    try {
      const saved = localStorage.getItem(`veritas_chat_${DEMO_DATASET_NAME}`);
      return saved ? (JSON.parse(saved) as AIChatMessage[]) : [];
    } catch {
      return [];
    }
  });

  useEffect(() => {
    void testConnection();
    const unsub = onAuthStateChanged(auth, async (u) => {
      setUser(u);
      setAuthReady(true);
      if (u && u.emailVerified) {
        try {
          const list = await listUserEngagements(u.uid);
          setSavedEngagements(list);
        } catch (err) {
          console.error(err);
        }
      } else {
        setSavedEngagements([]);
      }
    });
    return () => unsub();
  }, []);

  const flashCloud = (type: 'ok' | 'err', msg: string) => {
    setCloudFeedback({ type, msg });
    setTimeout(() => setCloudFeedback(null), 3500);
  };

  const inspectedTransaction = useMemo(
    () => transactions.find((t) => t.transactionId === inspectedTxnId) ?? null,
    [transactions, inspectedTxnId]
  );

  const quickSearchMatches = useMemo(() => {
    const q = globalSearch.trim().toLowerCase();
    if (!q) return [];
    return transactions
      .filter(
        (t) =>
          t.transactionId.toLowerCase().includes(q) ||
          t.vendorName.toLowerCase().includes(q) ||
          t.invoiceNumber.toLowerCase().includes(q)
      )
      .slice(0, 6);
  }, [transactions, globalSearch]);

  const handleApplyLedger = (
    nextTxns: TransactionRecord[],
    nextName: string,
    nextCredits: TransactionRecord[],
    nextMaster: MasterEntityRecord[]
  ) => {
    setTransactions(nextTxns);
    setCreditReversals(nextCredits);
    setMasterRecords(nextMaster);
    setDatasetName(nextName);
    setAiReport(null);
    setActiveEngagementId(null);
    setDispositions({});
    setEvidenceChecks([]);
    setChatHistory([]);
    const nextAnalysis = runDeterministicForensics(
      nextTxns,
      settings,
      nextName,
      nextCredits,
      nextMaster
    );
    setTasks(buildSeedTasks(nextAnalysis, settings.currencyCode));
    setActiveSection('dashboard');
  };

  const handleLoadDemo = () => {
    const demo = getDemoLedgerData();
    setTransactions(demo.transactions);
    setCreditReversals(demo.creditReversals);
    setMasterRecords(demo.masterRecords);
    setDatasetName(DEMO_DATASET_NAME);
    setAiReport(null);
    setActiveEngagementId(null);
    setDispositions({});
    setEvidenceChecks([]);
    setChatHistory([]);
    const nextAnalysis = runDeterministicForensics(
      demo.transactions,
      settings,
      DEMO_DATASET_NAME,
      demo.creditReversals,
      demo.masterRecords
    );
    setTasks(buildSeedTasks(nextAnalysis, settings.currencyCode));
    setActiveSection('dashboard');
  };

  const handleSaveSettings = (nextSettings: ForensicSettings) => {
    setSettings(nextSettings);
    setAiReport(null);
  };

  const navigateToTests = (mod?: ForensicModuleId) => {
    if (mod) setTestsInitialTab(mod);
    setActiveSection('tests');
  };

  // Persistence Handlers
  const handleSaveDisposition = async (disp: FindingDisposition) => {
    const next = { ...dispositions, [disp.findingId]: disp };
    setDispositions(next);
    try {
      localStorage.setItem(`veritas_disp_${datasetName}`, JSON.stringify(next));
    } catch {
      // ignore storage quota
    }
    if (user && user.emailVerified && activeEngagementId) {
      try {
        await saveDispositionToFirestore(user.uid, activeEngagementId, disp);
      } catch (err) {
        flashCloud(
          'err',
          err instanceof Error ? 'Failed to sync disposition to cloud.' : 'Cloud sync error.'
        );
      }
    }
  };

  const handleUpsertTask = async (task: AuditTaskItem) => {
    const exists = tasks.some((t) => t.id === task.id);
    const next = exists ? tasks.map((t) => (t.id === task.id ? task : t)) : [task, ...tasks];
    setTasks(next);
    try {
      localStorage.setItem(`veritas_todo_${datasetName}`, JSON.stringify(next));
    } catch {
      // ignore
    }
    if (user && user.emailVerified && activeEngagementId) {
      try {
        await upsertAuditTaskToFirestore(user.uid, activeEngagementId, task);
      } catch (err) {
        console.error(err);
      }
    }
  };

  const handleDeleteTask = async (taskId: string) => {
    const next = tasks.filter((t) => t.id !== taskId);
    setTasks(next);
    try {
      localStorage.setItem(`veritas_todo_${datasetName}`, JSON.stringify(next));
    } catch {
      // ignore
    }
    if (user && user.emailVerified && activeEngagementId) {
      try {
        await deleteAuditTaskFromFirestore(activeEngagementId, taskId);
      } catch (err) {
        console.error(err);
      }
    }
  };

  const handleSaveEvidenceCheck = async (check: InvoiceEvidenceCheck) => {
    const next = [check, ...evidenceChecks];
    setEvidenceChecks(next);
    try {
      localStorage.setItem(`veritas_ev_${datasetName}`, JSON.stringify(next));
    } catch {
      // ignore
    }
    if (user && user.emailVerified && activeEngagementId) {
      try {
        await saveEvidenceCheckToFirestore(user.uid, activeEngagementId, check);
      } catch (err) {
        console.error(err);
      }
    }
  };

  const handleAppendChatMessages = async (msgs: AIChatMessage[]) => {
    if (msgs.length === 0) return;
    setChatHistory((prev) => {
      const next = [...prev, ...msgs];
      try {
        localStorage.setItem(`veritas_chat_${datasetName}`, JSON.stringify(next));
      } catch {
        // ignore storage quota
      }
      return next;
    });
    if (user && user.emailVerified && activeEngagementId) {
      try {
        await Promise.all(
          msgs.map((m) => saveChatMessageToFirestore(user.uid, activeEngagementId, m))
        );
      } catch (err) {
        console.error(err);
      }
    }
  };

  const handleClearChatHistory = async () => {
    setChatHistory([]);
    try {
      localStorage.removeItem(`veritas_chat_${datasetName}`);
    } catch {
      // ignore
    }
    if (user && user.emailVerified && activeEngagementId) {
      try {
        await clearChatMessagesInFirestore(user.uid, activeEngagementId);
      } catch (err) {
        console.error(err);
      }
    }
  };

  const handleSignIn = async () => {
    try {
      const signedUser = await signInWithGoogle();
      if (signedUser.emailVerified) {
        const list = await listUserEngagements(signedUser.uid);
        setSavedEngagements(list);
      }
      flashCloud('ok', `Signed in as ${signedUser.displayName || signedUser.email}`);
    } catch (err: unknown) {
      flashCloud('err', err instanceof Error ? err.message : 'Google Sign-In failed.');
    }
  };

  const handleSignOut = async () => {
    await signOutUser();
    setActiveEngagementId(null);
    setSavedEngagements([]);
    flashCloud('ok', 'Signed out of cloud workspace.');
  };

  const handleSaveCloudWorkspace = async (asNew = false) => {
    if (!user || !user.emailVerified) {
      flashCloud('err', 'Sign in with a verified Google account to save workspaces.');
      return;
    }
    setCloudBusy(true);
    try {
      const engId = await saveEngagementWorkspace({
        uid: user.uid,
        engagementId: asNew ? undefined : activeEngagementId ?? undefined,
        settings,
        analysis,
        transactions,
        creditReversals,
        masterRecords,
        aiReport,
      });
      setActiveEngagementId(engId);

      // Sync dispositions, tasks, evidence checks, and AI Q&A thread into the saved engagement
      await Promise.all([
        ...Object.values(dispositions).map((d) =>
          saveDispositionToFirestore(user.uid, engId, d)
        ),
        ...tasks.map((t) => upsertAuditTaskToFirestore(user.uid, engId, t)),
        ...evidenceChecks.map((c) => saveEvidenceCheckToFirestore(user.uid, engId, c)),
        ...chatHistory.map((m) => saveChatMessageToFirestore(user.uid, engId, m)),
      ]);

      const refreshed = await listUserEngagements(user.uid);
      setSavedEngagements(refreshed);
      flashCloud('ok', 'Workspace, Master KYC, reversals, and Q&A synced to Firestore.');
    } catch (err: unknown) {
      flashCloud('err', err instanceof Error ? err.message : 'Failed to save workspace.');
    } finally {
      setCloudBusy(false);
    }
  };

  const handleLoadCloudWorkspace = async (engagementId: string) => {
    if (!user) return;
    setCloudBusy(true);
    try {
      const loaded = await loadEngagementWorkspace(user.uid, engagementId);
      setSettings({ ...DEFAULT_FORENSIC_SETTINGS, ...loaded.summary.settings });
      setTransactions(loaded.transactions);
      setCreditReversals(loaded.creditReversals);
      setMasterRecords(loaded.masterRecords);
      setDatasetName(loaded.summary.datasetName);
      setAiReport(loaded.summary.aiReport ?? null);
      setDispositions(loaded.dispositions);
      setChatHistory(loaded.chatHistory);
      try {
        localStorage.setItem(
          `veritas_chat_${loaded.summary.datasetName}`,
          JSON.stringify(loaded.chatHistory)
        );
      } catch {
        // ignore storage quota
      }
      setTasks(
        loaded.tasks.length > 0
          ? loaded.tasks
          : buildSeedTasks(
              runDeterministicForensics(
                loaded.transactions,
                loaded.summary.settings,
                loaded.summary.datasetName,
                loaded.creditReversals,
                loaded.masterRecords
              ),
              loaded.summary.currencyCode
            )
      );
      setEvidenceChecks(loaded.evidenceChecks);
      setActiveEngagementId(engagementId);
      setWorkspacesOpen(false);
      setActiveSection('dashboard');
      flashCloud(
        'ok',
        `Loaded "${loaded.summary.clientEntity}" (${loaded.masterRecords.length} KYC, ${loaded.creditReversals.length} reversals)`
      );
    } catch (err: unknown) {
      flashCloud('err', err instanceof Error ? err.message : 'Failed to load workspace.');
    } finally {
      setCloudBusy(false);
    }
  };

  const handleDeleteCloudWorkspace = async (engagementId: string) => {
    if (!user) return;
    setCloudBusy(true);
    try {
      await deleteEngagementWorkspace(user.uid, engagementId);
      if (activeEngagementId === engagementId) {
        setActiveEngagementId(null);
      }
      setConfirmDeleteId(null);
      const refreshed = await listUserEngagements(user.uid);
      setSavedEngagements(refreshed);
      flashCloud('ok', 'Deleted cloud engagement workspace.');
    } catch (err: unknown) {
      flashCloud('err', err instanceof Error ? err.message : 'Failed to delete workspace.');
    } finally {
      setCloudBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-[#f3f6fa] text-slate-900">
      {/* Full-Width Top Navigation Bar */}
      <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 lg:px-6">
        {/* Left: Sidebar Toggle + Brand Logo */}
        <div className="flex items-center gap-3 shrink-0">
          <button
            type="button"
            onClick={() => {
              if (window.innerWidth < 1024) {
                setMobileMenuOpen(true);
              } else {
                setSidebarCollapsed((c) => !c);
              }
            }}
            aria-label="Toggle navigation sidebar"
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
          >
            <Menu className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={() => setActiveSection('dashboard')}
            className="flex items-center gap-2 text-left whitespace-nowrap shrink-0"
          >
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#1D63EB] text-white">
              <Shield className="h-4 w-4" />
            </span>
            <span className="font-display text-lg font-bold tracking-tight text-slate-900">
              Veritas
            </span>
          </button>
        </div>

        {/* Center: Global Search Input */}
        <div className="relative hidden md:block w-full max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={globalSearch}
            onFocus={() => setSearchFocused(true)}
            onBlur={() => setTimeout(() => setSearchFocused(false), 180)}
            onChange={(e) => {
              setGlobalSearch(e.target.value);
              if (activeSection !== 'dashboard' && e.target.value.trim().length > 0) {
                setSearchFocused(true);
              }
            }}
            placeholder="Search Vendors, Txn IDs, or Invoices"
            className="w-full rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-8 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
          />
          {globalSearch && (
            <button
              type="button"
              onClick={() => setGlobalSearch('')}
              aria-label="Clear search"
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}

          {searchFocused && quickSearchMatches.length > 0 && (
            <div className="absolute left-0 right-0 top-full z-40 mt-1.5 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-lg">
              <div className="border-b border-slate-100 px-3 py-1.5 text-[10px] font-medium text-slate-500">
                Matching Ledger Entries (Click to inspect)
              </div>
              {quickSearchMatches.map((m) => (
                <button
                  key={m.transactionId}
                  type="button"
                  onMouseDown={() => {
                    setInspectedTxnId(m.transactionId);
                    setSearchFocused(false);
                  }}
                  className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs hover:bg-blue-50/60"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium text-slate-900">{m.vendorName}</div>
                    <div className="font-mono text-[11px] text-slate-500">
                      {m.transactionId} · {m.invoiceNumber || m.dateIso}
                    </div>
                  </div>
                  <span className="shrink-0 font-mono tabular-nums text-slate-800">
                    {formatCurrency(m.amount, settings.currencyCode)}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Right: Workspaces, Google Auth, Import & Export */}
        <div className="flex items-center gap-2.5 shrink-0">
          {authReady && user ? (
            <>
              <button
                type="button"
                onClick={() => setWorkspacesOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 whitespace-nowrap shrink-0"
              >
                <FolderOpen className="h-3.5 w-3.5 text-blue-600" />
                Workspaces ({savedEngagements.length})
              </button>
              <button
                type="button"
                disabled={cloudBusy}
                onClick={() => void handleSaveCloudWorkspace(false)}
                className="hidden sm:inline-flex items-center gap-1.5 rounded-lg bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700 hover:bg-emerald-100 disabled:opacity-50 whitespace-nowrap shrink-0"
              >
                {cloudBusy ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Save className="h-3.5 w-3.5" />
                )}
                {activeEngagementId ? 'Sync Cloud' : 'Save Workspace'}
              </button>
              <button
                type="button"
                onClick={() => void handleSignOut()}
                title={`Signed in as ${user.email ?? 'Auditor'}`}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-600 hover:bg-slate-50 whitespace-nowrap shrink-0"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden xl:inline max-w-[110px] truncate">
                  {user.displayName?.split(' ')[0] || 'Sign Out'}
                </span>
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={() => void handleSignIn()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 whitespace-nowrap shrink-0"
            >
              <LogIn className="h-3.5 w-3.5 text-blue-600" />
              Sign In
            </button>
          )}

          <button
            type="button"
            onClick={() => setActiveSection('upload')}
            className="hidden sm:inline-flex items-center gap-1.5 rounded-lg bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-700 hover:bg-blue-100 whitespace-nowrap shrink-0"
          >
            <FileSpreadsheet className="h-3.5 w-3.5" />
            Import
          </button>
          <button
            type="button"
            onClick={() => setActiveSection('reports')}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#0F172A] px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800 whitespace-nowrap shrink-0"
          >
            Export Report
          </button>
        </div>
      </header>

      {cloudFeedback && (
        <div
          className={`flex items-center justify-center gap-2 border-b px-4 py-2 text-xs font-medium ${
            cloudFeedback.type === 'ok'
              ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
              : 'border-rose-200 bg-rose-50 text-rose-800'
          }`}
        >
          {cloudFeedback.type === 'ok' ? (
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
          ) : (
            <CloudOff className="h-3.5 w-3.5 shrink-0" />
          )}
          <span>{cloudFeedback.msg}</span>
        </div>
      )}

      <div className="flex flex-1 min-h-0">
        {/* Desktop Collapsible White Sidebar */}
        <aside
          className={`hidden lg:flex flex-col shrink-0 border-r border-slate-200 bg-white transition-all duration-200 ${
            sidebarCollapsed ? 'w-[72px]' : 'w-60'
          }`}
        >
          <nav className="flex-1 space-y-1 p-3" aria-label="Main navigation">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = activeSection === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  title={sidebarCollapsed ? item.label : undefined}
                  onClick={() => setActiveSection(item.id)}
                  className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-xs font-medium transition-colors whitespace-nowrap ${
                    isActive
                      ? 'bg-[#EAF1FD] text-[#1D63EB] font-semibold'
                      : 'text-slate-600 hover:bg-slate-100/80 hover:text-slate-900'
                  } ${sidebarCollapsed ? 'justify-center px-0' : ''}`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  {!sidebarCollapsed && <span>{item.label}</span>}
                </button>
              );
            })}
          </nav>

          {!sidebarCollapsed && (
            <div className="border-t border-slate-100 p-4 text-[11px] text-slate-500 space-y-1">
              <div className="font-semibold text-slate-800 truncate">
                {settings.clientEntity}
              </div>
              <div className="font-mono text-slate-400 truncate">
                {settings.engagementRef}
              </div>
              <div className="truncate">{settings.auditorName}</div>
              <div className="pt-1 flex items-center gap-1.5 text-[10px]">
                {activeEngagementId ? (
                  <>
                    <Cloud className="h-3 w-3 text-emerald-600" />
                    <span className="text-emerald-700 font-medium">Cloud Synced</span>
                  </>
                ) : (
                  <span className="text-slate-400">Local Session</span>
                )}
              </div>
            </div>
          )}
        </aside>

        {/* Mobile Sidebar Drawer */}
        {mobileMenuOpen && (
          <div className="fixed inset-0 z-50 flex lg:hidden">
            <div
              className="fixed inset-0 bg-slate-950/50"
              onClick={() => setMobileMenuOpen(false)}
            />
            <aside className="relative z-10 flex w-64 flex-col bg-white text-slate-900 shadow-xl">
              <div className="flex h-16 items-center justify-between border-b border-slate-200 px-5">
                <div className="flex items-center gap-2">
                  <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#1D63EB] text-white">
                    <Shield className="h-4 w-4" />
                  </span>
                  <span className="font-display text-base font-bold text-slate-900">
                    Veritas
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setMobileMenuOpen(false)}
                  aria-label="Close navigation menu"
                  className="rounded p-1 text-slate-400 hover:text-slate-700"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
              <nav className="flex-1 space-y-1 p-3">
                {NAV_ITEMS.map((item) => {
                  const Icon = item.icon;
                  const isActive = activeSection === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => {
                        setActiveSection(item.id);
                        setMobileMenuOpen(false);
                      }}
                      className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-xs font-medium ${
                        isActive
                          ? 'bg-[#EAF1FD] text-[#1D63EB] font-semibold'
                          : 'text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      <span>{item.label}</span>
                    </button>
                  );
                })}
              </nav>
            </aside>
          </div>
        )}

        {/* Main Content Viewport */}
        <main className="min-w-0 flex-1 p-5 lg:p-6 max-w-[1440px] w-full mx-auto">
          {activeSection === 'dashboard' && (
            <DashboardView
              transactions={transactions}
              analysis={analysis}
              currency={settings.currencyCode}
              aiReport={aiReport}
              dispositions={dispositions}
              tasks={tasks}
              onUpsertTask={handleUpsertTask}
              onDeleteTask={handleDeleteTask}
              globalSearch={globalSearch}
              onGlobalSearchChange={setGlobalSearch}
              onNavigateToAI={() => setActiveSection('ai')}
              onNavigateToUpload={() => setActiveSection('upload')}
              onNavigateToTests={navigateToTests}
              onSelectTransaction={setInspectedTxnId}
            />
          )}

          {activeSection === 'upload' && (
            <UploadView
              activeTransactions={transactions}
              activeCreditReversals={creditReversals}
              activeMasterRecords={masterRecords}
              activeDatasetName={datasetName}
              currency={settings.currencyCode}
              onApplyLedger={handleApplyLedger}
              onLoadDemo={handleLoadDemo}
            />
          )}

          {activeSection === 'tests' && (
            <ForensicTestsView
              key={testsInitialTab}
              transactions={transactions}
              analysis={analysis}
              settings={settings}
              initialTab={testsInitialTab}
              onSelectTransaction={setInspectedTxnId}
            />
          )}

          {activeSection === 'ai' && (
            <AIInvestigationView
              analysis={analysis}
              settings={settings}
              aiReport={aiReport}
              dispositions={dispositions}
              evidenceChecks={evidenceChecks}
              tasks={tasks}
              chatHistory={chatHistory}
              onReportGenerated={setAiReport}
              onAppendChatMessages={handleAppendChatMessages}
              onClearChatHistory={handleClearChatHistory}
              onUpsertTask={handleUpsertTask}
            />
          )}

          {activeSection === 'reports' && (
            <ReportsView
              transactions={transactions}
              analysis={analysis}
              settings={settings}
              aiReport={aiReport}
              dispositions={dispositions}
              onNavigateToAI={() => setActiveSection('ai')}
            />
          )}

          {activeSection === 'settings' && (
            <SettingsView
              settings={settings}
              onSaveSettings={handleSaveSettings}
            />
          )}
        </main>
      </div>

      {/* Saved Engagements Cloud Workspaces Modal */}
      {workspacesOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/45 p-4 backdrop-blur-[1px]">
          <div className="w-full max-w-2xl rounded-2xl border border-slate-200 bg-white shadow-2xl overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-200 bg-slate-900 px-5 py-4 text-white">
              <div>
                <h3 className="text-sm font-semibold">Saved Forensic Audit Engagements</h3>
                <p className="text-[11px] text-slate-300">
                  Signed in as {user?.email} · Persist ledgers, dispositions, AI findings &amp; To-Do queues
                </p>
              </div>
              <button
                type="button"
                onClick={() => setWorkspacesOpen(false)}
                className="rounded p-1 text-slate-300 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                <div>
                  <div className="font-semibold text-slate-900">Current Active Session</div>
                  <div className="text-slate-600">
                    {settings.clientEntity} ({settings.engagementRef}) · {transactions.length} txns
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={cloudBusy}
                    onClick={() => void handleSaveCloudWorkspace(true)}
                    className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                  >
                    <Save className="h-3.5 w-3.5" />
                    Save As New Engagement
                  </button>
                </div>
              </div>

              <div className="max-h-72 overflow-y-auto divide-y divide-slate-100 rounded-lg border border-slate-200">
                {savedEngagements.length === 0 ? (
                  <div className="p-8 text-center text-xs text-slate-500">
                    No saved engagements found in Firestore yet. Click &ldquo;Save As New Engagement&rdquo; above to persist your current audit file.
                  </div>
                ) : (
                  savedEngagements.map((eng) => {
                    const isCurrent = eng.id === activeEngagementId;
                    return (
                      <div
                        key={eng.id}
                        className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs hover:bg-slate-50"
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <span className="font-semibold text-slate-900 truncate">
                              {eng.clientEntity}
                            </span>
                            {isCurrent && (
                              <span className="font-mono text-[10px] font-semibold text-emerald-700">
                                Active
                              </span>
                            )}
                          </div>
                          <div className="mt-0.5 font-mono text-[11px] text-slate-500 truncate">
                            {eng.engagementRef} · {eng.datasetName} · {eng.totalTransactions} txns ·{' '}
                            {eng.suspiciousTransactionCount} flagged
                          </div>
                        </div>

                        <div className="flex items-center gap-2 shrink-0">
                          <button
                            type="button"
                            disabled={cloudBusy}
                            onClick={() => void handleLoadCloudWorkspace(eng.id)}
                            className="rounded border border-slate-200 bg-white px-3 py-1 font-medium text-slate-800 hover:border-blue-600 hover:text-blue-700"
                          >
                            Load
                          </button>
                          {confirmDeleteId === eng.id ? (
                            <button
                              type="button"
                              disabled={cloudBusy}
                              onClick={() => void handleDeleteCloudWorkspace(eng.id)}
                              className="rounded bg-rose-600 px-2.5 py-1 font-medium text-white hover:bg-rose-700"
                            >
                              Confirm Delete
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteId(eng.id)}
                              aria-label="Delete workspace"
                              className="rounded p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Transaction Inspection Slide-Over */}
      <TransactionDrawer
        transaction={inspectedTransaction}
        findings={analysis.findings}
        currency={settings.currencyCode}
        auditorName={settings.auditorName}
        dispositions={dispositions}
        evidenceChecks={evidenceChecks}
        onSaveDisposition={handleSaveDisposition}
        onSaveEvidenceCheck={handleSaveEvidenceCheck}
        onClose={() => setInspectedTxnId(null)}
        onSelectTransaction={setInspectedTxnId}
      />
    </div>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <VeritasApp />
    </ErrorBoundary>
  );
}
