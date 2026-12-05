/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * React shell: sirf window.opentally.invoke() se baat karta hai — store, SQL ya node kuch nahi.
 * Layout Tally-style hai (user-supplied textual spec); jo screen nahi bani woh disabled dikhti hai,
 * fake behaviour nahi.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import type { ActionInfo } from "../src/index.js";
import type { OpenTallyBridge } from "../src/ipc.js";
import { COPYRIGHT_NOTICE, OWNER } from "../../../packages/core/src/ownership.js";
import { ApprovalDialog } from "./approval.js";
import type { AgentStatus, ChatResult, McpServerStatus } from "../src/agent/types.js";
import { isCompanyMenu, isEscape, isFocusSearch, isFunctionKey, isKey } from "./keys.js";
import { invokeAction, type Invoke } from "./run.js";

declare global {
  interface Window {
    opentally: OpenTallyBridge;
  }
}

interface CompanySummary {
  id: string;
  name: string;
  fyStart: string;
  booksBegin: string;
}

interface Period {
  from: string;
  to: string;
}

interface GroupRow {
  id: string;
  name: string;
}

interface LedgerRow {
  id: string;
  name: string;
  groupId: string;
}

interface VoucherRow {
  date: string;
}

interface DayBookRow {
  voucherId: string;
  date: string;
  type: string;
  number: string;
  amount: number;
  narration: string;
}

interface TrialBalance {
  rows: { name: string; opening: number; dr: number; cr: number; closing: number }[];
  totalDr: number;
  totalCr: number;
  difference: number;
}

interface BalanceSheet {
  asOf: string;
  assets: number;
  liabilities: number;
  netProfit: number;
  difference: number;
}

interface ProfitLoss {
  income: number;
  expenses: number;
  netProfit: number;
}

interface StockRow {
  itemId: string;
  name: string;
  unit: string;
  closingQty: number;
  closingValue: number;
}

interface OutstandingBillRow {
  ledgerId: string;
  ledgerName: string;
  nature: string;
  reference: string;
  billDate: string;
  dueDate?: string;
  original: number;
  settled: number;
  outstanding: number;
  kind: "receivable" | "payable";
  overdueDays: number;
}

interface OutstandingBillsReport {
  company: string;
  asOf: string;
  rows: OutstandingBillRow[];
  totals: {
    receivable: number;
    payable: number;
    overdueReceivable: number;
    overduePayable: number;
    bills: number;
  };
}

interface ReconcileResult {
  file: string;
  company: string;
  identity: string;
  counts: {
    fileVouchers: number;
    matched: number;
    amountDiffers: number;
    missingInCompany: number;
    rejected: number;
    companyOnly: number;
    mastersExisting: number;
    mastersMissing: number;
  };
  vouchers: { key: string; status: string; number: string; date: string | null; fileAmount: number; companyAmount: number | null }[];
}

type ReportKey = "dayBook" | "trialBalance" | "balanceSheet" | "profitAndLoss" | "stockSummary" | "outstandingBills";

type Screen = { kind: "gateway" } | { kind: "chart" } | { kind: "report"; report: ReportKey };

type ReportPayload =
  | { kind: "dayBook"; rows: DayBookRow[] }
  | { kind: "trialBalance"; data: TrialBalance }
  | { kind: "balanceSheet"; data: BalanceSheet }
  | { kind: "profitAndLoss"; data: ProfitLoss }
  | { kind: "stockSummary"; rows: StockRow[] }
  | { kind: "outstandingBills"; data: OutstandingBillsReport };

type Overlay = "company" | "help" | "reports" | "reconcile" | "ai" | null;

interface MenuItem {
  label: string;
  mn?: string;
  enabled: boolean;
  hint?: string;
  run: () => void;
}

interface MenuSection {
  title: string;
  items: MenuItem[];
}

const REPORT_TITLES: Record<ReportKey, string> = {
  dayBook: "Day Book",
  trialBalance: "Trial Balance",
  balanceSheet: "Balance Sheet",
  profitAndLoss: "Profit & Loss A/c",
  stockSummary: "Stock Summary",
  outstandingBills: "Bills Receivable / Payable",
};

const DATE_DEFAULT = "2026-04-01";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const MONEY = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const QTY = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 3 });

function todayIso(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

function asOfWithin(period: Period): string {
  const today = todayIso();
  if (today < period.from) return period.from;
  if (today > period.to) return period.to;
  return today;
}

function shortDate(iso: string): string {
  const date = new Date(`${iso}T00:00:00`);
  return `${date.getDate()}-${MONTHS[date.getMonth()]}-${String(date.getFullYear()).slice(2)}`;
}

function longDate(iso: string): string {
  const date = new Date(`${iso}T00:00:00`);
  return `${WEEKDAYS[date.getDay()]}, ${date.getDate()}-${MONTHS[date.getMonth()]}-${date.getFullYear()}`;
}

function paise(value: number): string {
  return MONEY.format(value / 100);
}

function qty(milli: number): string {
  return QTY.format(milli / 1000);
}

/** Mnemonic: label ka pehla matching character royal blue bold — baaki text jaisa hai. */
function Mn({ text, mn }: { text: string; mn?: string | undefined }): React.ReactElement {
  if (mn === undefined) return <>{text}</>;
  const index = text.toLowerCase().indexOf(mn.toLowerCase());
  if (index < 0) return <>{text}</>;
  return (
    <>
      {text.slice(0, index)}
      <span className="mn">{text[index]}</span>
      {text.slice(index + 1)}
    </>
  );
}

function ReportView({ payload }: { payload: ReportPayload }): React.ReactElement {
  if (payload.kind === "dayBook") {
    return (
      <table className="grid">
        <thead>
          <tr>
            <th>Date</th>
            <th>Voucher type</th>
            <th>No.</th>
            <th className="num">Amount</th>
            <th>Narration</th>
          </tr>
        </thead>
        <tbody>
          {payload.rows.map((row) => (
            <tr key={row.voucherId}>
              <td>{shortDate(row.date)}</td>
              <td>{row.type}</td>
              <td>{row.number}</td>
              <td className="num">{paise(row.amount)}</td>
              <td>{row.narration}</td>
            </tr>
          ))}
          {payload.rows.length === 0 && (
            <tr>
              <td colSpan={5}>No vouchers in this period.</td>
            </tr>
          )}
        </tbody>
      </table>
    );
  }

  if (payload.kind === "trialBalance") {
    const { data } = payload;
    return (
      <table className="grid">
        <thead>
          <tr>
            <th>Ledger</th>
            <th className="num">Opening</th>
            <th className="num">Debit</th>
            <th className="num">Credit</th>
            <th className="num">Closing</th>
          </tr>
        </thead>
        <tbody>
          {data.rows.map((row) => (
            <tr key={row.name}>
              <td>{row.name}</td>
              <td className="num">{paise(row.opening)}</td>
              <td className="num">{paise(row.dr)}</td>
              <td className="num">{paise(row.cr)}</td>
              <td className="num">{paise(row.closing)}</td>
            </tr>
          ))}
          <tr className="totals">
            <td>Total</td>
            <td className="num" />
            <td className="num">{paise(data.totalDr)}</td>
            <td className="num">{paise(data.totalCr)}</td>
            <td className="num">Difference {paise(data.difference)}</td>
          </tr>
        </tbody>
      </table>
    );
  }

  if (payload.kind === "balanceSheet") {
    const { data } = payload;
    return (
      <dl className="figures">
        <dt>As on</dt>
        <dd>{shortDate(data.asOf)}</dd>
        <dt>Assets</dt>
        <dd>{paise(data.assets)}</dd>
        <dt>Liabilities</dt>
        <dd>{paise(data.liabilities)}</dd>
        <dt>Profit &amp; Loss A/c</dt>
        <dd>{paise(data.netProfit)}</dd>
        <dt>Difference</dt>
        <dd>{paise(data.difference)}</dd>
      </dl>
    );
  }

  if (payload.kind === "profitAndLoss") {
    const { data } = payload;
    return (
      <dl className="figures">
        <dt>Income</dt>
        <dd>{paise(data.income)}</dd>
        <dt>Expenses</dt>
        <dd>{paise(data.expenses)}</dd>
        <dt>Net profit</dt>
        <dd>{paise(data.netProfit)}</dd>
      </dl>
    );
  }

  if (payload.kind === "outstandingBills") {
    const { data } = payload;
    return (
      <>
        <table className="grid">
          <thead>
            <tr>
              <th>Party</th>
              <th>Bill</th>
              <th>Date</th>
              <th>Due</th>
              <th className="num">Bill amount</th>
              <th className="num">Settled</th>
              <th className="num">Outstanding</th>
              <th className="num">Overdue days</th>
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row) => (
              <tr key={`${row.ledgerId}-${row.reference}`}>
                <td>
                  {row.ledgerName}
                  <span className="muted-tag"> {row.kind === "receivable" ? "Dr" : "Cr"}</span>
                </td>
                <td>{row.reference}</td>
                <td>{shortDate(row.billDate)}</td>
                <td>{row.dueDate ? shortDate(row.dueDate) : "—"}</td>
                <td className="num">{paise(row.original)}</td>
                <td className="num">{paise(row.settled)}</td>
                <td className="num">{paise(row.outstanding)}</td>
                <td className={`num${row.overdueDays > 0 ? " overdue" : ""}`}>{row.overdueDays || "—"}</td>
              </tr>
            ))}
            {data.rows.length === 0 && (
              <tr>
                <td colSpan={8}>No open bills. Mark a ledger bill-wise, then allocate bills on its vouchers.</td>
              </tr>
            )}
            <tr className="totals">
              <td>Total</td>
              <td colSpan={5} />
              <td className="num">
                Receivable {paise(data.totals.receivable)} · Payable {paise(data.totals.payable)}
              </td>
              <td className="num">{data.totals.bills}</td>
            </tr>
          </tbody>
        </table>
        <p className="help-note">
          As on {shortDate(data.asOf)}. Overdue receivable {paise(data.totals.overdueReceivable)}, overdue payable{" "}
          {paise(data.totals.overduePayable)}.
        </p>
      </>
    );
  }

  return (
    <table className="grid">
      <thead>
        <tr>
          <th>Item</th>
          <th>Unit</th>
          <th className="num">Closing quantity</th>
          <th className="num">Closing value</th>
        </tr>
      </thead>
      <tbody>
        {payload.rows.map((row) => (
          <tr key={row.itemId}>
            <td>{row.name}</td>
            <td>{row.unit}</td>
            <td className="num">{qty(row.closingQty)}</td>
            <td className="num">{paise(row.closingValue)}</td>
          </tr>
        ))}
        {payload.rows.length === 0 && (
          <tr>
            <td colSpan={4}>No stock items yet.</td>
          </tr>
        )}
      </tbody>
    </table>
  );
}

function App(): React.ReactElement {
  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [current, setCurrent] = useState<CompanySummary | null>(null);
  const [groups, setGroups] = useState<GroupRow[]>([]);
  const [ledgers, setLedgers] = useState<LedgerRow[]>([]);
  const [period, setPeriod] = useState<Period | null>(null);
  const [lastEntry, setLastEntry] = useState<string | null>(null);
  const [actions, setActions] = useState<ActionInfo[]>([]);
  const [log, setLog] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [screen, setScreen] = useState<Screen>({ kind: "gateway" });
  const [overlay, setOverlay] = useState<Overlay>(null);
  const [report, setReport] = useState<ReportPayload | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [name, setName] = useState("");
  const [fyStart, setFyStart] = useState(DATE_DEFAULT);
  const [booksBegin, setBooksBegin] = useState(DATE_DEFAULT);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(0);
  const [reconcilePath, setReconcilePath] = useState("");
  const [reconcileIdentity, setReconcileIdentity] = useState<"number-date-type" | "number-date">("number-date-type");
  const [reconcileResult, setReconcileResult] = useState<ReconcileResult | null>(null);
  const [reconcileBusy, setReconcileBusy] = useState(false);
  const [agent, setAgent] = useState<AgentStatus | null>(null);
  const [chatOpen, setChatOpen] = useState(false);
  const [chatInput, setChatInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [chatMessages, setChatMessages] = useState<
    { role: "user" | "assistant"; text: string; mode?: string; traces?: { name: string; ok: boolean; ms: number }[] }[]
  >([]);
  const [aiProvider, setAiProvider] = useState<"openai" | "anthropic">("openai");
  const [aiBase, setAiBase] = useState("https://api.openai.com/v1");
  const [aiKey, setAiKey] = useState("");
  const [aiModels, setAiModels] = useState<string[]>([]);
  const [aiModel, setAiModel] = useState("");
  const [aiStep, setAiStep] = useState<"input" | "tested" | "live">("input");
  const [aiMessage, setAiMessage] = useState<string | null>(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [mcpId, setMcpId] = useState("");
  const [mcpName, setMcpName] = useState("");
  const [mcpCommand, setMcpCommand] = useState("");
  const [mcpArgs, setMcpArgs] = useState("");
  const [mcpMessage, setMcpMessage] = useState<string | null>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const formRef = useRef<HTMLFormElement>(null);

  const pushLog = useCallback((entry: string) => {
    setLog((entries) => [entry, ...entries].slice(0, 8));
  }, []);

  const invoke = useCallback<Invoke>((action, input) => window.opentally.invoke(action, input), []);

  const run = useCallback(
    async <T,>(action: string, input?: unknown): Promise<T | null> => {
      const outcome = await invokeAction<T>(invoke, action, input);
      pushLog(outcome.log);
      if (!outcome.ok) {
        setError(`${outcome.code}: ${outcome.message}`);
        return null;
      }
      setError(null);
      return outcome.data;
    },
    [invoke, pushLog],
  );

  const refresh = useCallback(async () => {
    const list = await run<CompanySummary[]>("company.list");
    if (list) setCompanies(list);
    const open = await run<CompanySummary | null>("company.current");
    setCurrent(open);
    if (!open) {
      setGroups([]);
      setLedgers([]);
      setPeriod(null);
      setLastEntry(null);
      return;
    }
    const [groupList, ledgerList, vouchers, fiscalYear] = await Promise.all([
      run<GroupRow[]>("masters.groups.list"),
      run<LedgerRow[]>("masters.ledgers.list"),
      run<VoucherRow[]>("vouchers.list"),
      run<Period>("reports.fiscalYear"),
    ]);
    if (groupList) setGroups(groupList);
    if (ledgerList) setLedgers(ledgerList);
    if (vouchers) {
      setLastEntry(vouchers.reduce<string | null>((latest, voucher) => (!latest || voucher.date > latest ? voucher.date : latest), null));
    }
    if (fiscalYear) setPeriod(fiscalYear);
  }, [run]);

  useEffect(() => {
    void (async () => {
      try {
        const listed = await window.opentally.list();
        setActions(listed);
        await refresh();
      } catch (launchError) {
        setError(`startup: ${launchError instanceof Error ? launchError.message : String(launchError)}`);
      } finally {
        // Ready hamesha bhejna hai, warna smoke/screenshot launch timeout par fail hota hai.
        window.opentally.ready();
      }
    })();
  }, [refresh]);

  const refreshAgent = useCallback(async () => {
    const env = await window.opentally.agent.status();
    if (env.ok) setAgent(env.data);
    else setAiMessage(`${env.error.code}: ${env.error.message}`);
  }, []);

  useEffect(() => {
    void refreshAgent();
    const off = window.opentally.agent.onNavigate((target) => {
      if (target === "gateway" || target === "chart") {
        setScreen({ kind: target });
        return;
      }
      if (Object.prototype.hasOwnProperty.call(REPORT_TITLES, target)) {
        setScreen({ kind: "report", report: target as ReportKey });
      }
    });
    return off;
  }, [refreshAgent]);

  const gatewayMenu = useMemo<MenuSection[]>(() => {
    const needsCompany = current !== null;
    const goReport = (key: ReportKey): (() => void) => () => setScreen({ kind: "report", report: key });
    // Company ke bina in items ka koi matlab nahi; ek jagah reason, har item par repeat nahi.
    const withCompany = (run: () => void): Pick<MenuItem, "enabled" | "hint" | "run"> => ({
      enabled: needsCompany,
      hint: "open a company first",
      run,
    });
    return [
      {
        title: "Masters",
        items: [
          { label: "Create", enabled: true, run: () => setFormOpen(true) },
          { label: "Alter", enabled: false, hint: "master edit screens are not built yet", run: () => undefined },
          { label: "Chart of Accounts", mn: "a", ...withCompany(() => setScreen({ kind: "chart" })) },
        ],
      },
      {
        title: "Transactions",
        items: [
          { label: "Vouchers", enabled: false, hint: "voucher entry screen is not built yet", run: () => undefined },
          { label: "Day Book", mn: "k", ...withCompany(goReport("dayBook")) },
        ],
      },
      {
        title: "Utilities",
        items: [
          { label: "Banking", mn: "n", enabled: false, hint: "banking screens are not built yet", run: () => undefined },
          { label: "Reconcile Tally XML", ...withCompany(() => setOverlay("reconcile")) },
        ],
      },
      {
        title: "Reports",
        items: [
          { label: "Balance Sheet", ...withCompany(goReport("balanceSheet")) },
          { label: "Profit & Loss A/c", ...withCompany(goReport("profitAndLoss")) },
          { label: "Stock Summary", ...withCompany(goReport("stockSummary")) },
          { label: "Bills Receivable / Payable", ...withCompany(goReport("outstandingBills")) },
          { label: "Ratio Analysis", enabled: false, hint: "not built yet", run: () => undefined },
          { label: "Display More Reports", ...withCompany(() => setOverlay("reports")) },
          { label: "Dashboard", mn: "o", enabled: false, hint: "not built yet", run: () => undefined },
        ],
      },
      {
        title: "",
        items: [{ label: "Quit", enabled: true, run: () => window.close() }],
      },
    ];
  }, [current]);

  const flatMenu = useMemo(() => gatewayMenu.flatMap((section) => section.items), [gatewayMenu]);
  const cursor = Math.min(selected, flatMenu.length - 1);
  const activeItem = flatMenu[cursor];

  const loadReport = useCallback(
    async (key: ReportKey, fiscalYear: Period): Promise<ReportPayload | null> => {
      const asOf = asOfWithin(fiscalYear);
      switch (key) {
        case "dayBook": {
          const rows = await run<DayBookRow[]>("reports.dayBook", fiscalYear);
          return rows ? { kind: "dayBook", rows } : null;
        }
        case "trialBalance": {
          const data = await run<TrialBalance>("reports.trialBalance", fiscalYear);
          return data ? { kind: "trialBalance", data } : null;
        }
        case "balanceSheet": {
          const data = await run<BalanceSheet>("reports.balanceSheet", { asOf });
          return data ? { kind: "balanceSheet", data } : null;
        }
        case "profitAndLoss": {
          const data = await run<ProfitLoss>("reports.profitAndLoss", fiscalYear);
          return data ? { kind: "profitAndLoss", data } : null;
        }
        case "stockSummary": {
          const rows = await run<StockRow[]>("reports.stockSummary", { asOf });
          return rows ? { kind: "stockSummary", rows } : null;
        }
        case "outstandingBills": {
          const data = await run<OutstandingBillsReport>("reports.outstandingBills", { asOf });
          return data ? { kind: "outstandingBills", data } : null;
        }
      }
    },
    [run],
  );

  useEffect(() => {
    if (screen.kind !== "report" || current === null || period === null) {
      setReport(null);
      return;
    }
    let cancelled = false;
    const key = screen.report;
    // Purani report turant clear karo, warna doosri report ka data ek frame dikh jata hai.
    setReport(null);
    void (async () => {
      const payload = await loadReport(key, period);
      if (!cancelled) setReport(payload);
    })();
    return () => {
      cancelled = true;
    };
  }, [screen, current, period, loadReport]);

  const openCompany = async (id: string): Promise<void> => {
    const opened = await run("company.open", { id });
    if (opened) {
      setOverlay(null);
      setScreen({ kind: "gateway" });
    }
    await refresh();
  };

  const closeCompany = async (): Promise<void> => {
    await run("company.close");
    setScreen({ kind: "gateway" });
    await refresh();
  };

  const createCompany = async (event: React.FormEvent): Promise<void> => {
    event.preventDefault();
    const created = await run<CompanySummary>("company.create", { name, fyStart, booksBegin });
    if (created) {
      setName("");
      setFormOpen(false);
    }
    await refresh();
  };

  const runReconcile = async (event: React.FormEvent): Promise<void> => {
    event.preventDefault();
    setReconcileBusy(true);
    try {
      const result = await run<ReconcileResult>("tally.reconcile", { path: reconcilePath, identity: reconcileIdentity });
      if (result) setReconcileResult(result);
    } finally {
      setReconcileBusy(false);
    }
  };

  // ---- AI setup: 1 credentials -> 2 model list -> 3 ping -> 4 connected ----
  const testAi = async (): Promise<void> => {
    setAiBusy(true);
    setAiMessage(null);
    try {
      const env = await window.opentally.agent.discover({ provider: aiProvider, baseUrl: aiBase, apiKey: aiKey });
      if (!env.ok) {
        setAiMessage(`${env.error.code}: ${env.error.message}`);
        setAiStep("input");
        return;
      }
      setAiModels(env.data.models);
      setAiModel(env.data.models[0] ?? "");
      setAgent(env.data.status);
      setAiStep("tested");
      setAiMessage(`Credentials accepted. ${env.data.models.length} model(s) available.`);
    } finally {
      setAiBusy(false);
    }
  };

  const connectAi = async (): Promise<void> => {
    setAiBusy(true);
    setAiMessage(null);
    try {
      const env = await window.opentally.agent.connect(aiModel);
      if (!env.ok) {
        setAiMessage(`${env.error.code}: ${env.error.message}`);
        setAiStep("tested");
        return;
      }
      setAgent(env.data);
      setAiStep("live");
      setAiMessage(`Live: ${env.data.model ?? aiModel} answered in ${env.data.latencyMs ?? 0} ms.`);
    } finally {
      setAiBusy(false);
    }
  };

  const disconnectAi = async (): Promise<void> => {
    const env = await window.opentally.agent.disconnect();
    if (env.ok) {
      setAiStep("input");
      setAiMessage("Disconnected. Local deterministic mode is still available.");
      await refreshAgent();
    }
  };

  const sendChat = async (event: React.FormEvent): Promise<void> => {
    event.preventDefault();
    const prompt = chatInput.trim();
    if (prompt === "") return;
    setChatInput("");
    setChatMessages((messages) => [...messages, { role: "user", text: prompt }]);
    setChatBusy(true);
    try {
      const view = screen.kind === "report" ? screen.report : screen.kind;
      const env = await window.opentally.agent.chat(prompt, view);
      if (!env.ok) {
        setChatMessages((messages) => [...messages, { role: "assistant", text: `${env.error.code}: ${env.error.message}` }]);
        return;
      }
      const data: ChatResult = env.data;
      setChatMessages((messages) => [
        ...messages,
        { role: "assistant", text: data.reply, mode: data.mode, traces: data.traces },
      ]);
      await refreshAgent();
    } finally {
      setChatBusy(false);
    }
  };

  const addMcp = async (event: React.FormEvent): Promise<void> => {
    event.preventDefault();
    setMcpMessage(null);
    const env = await window.opentally.agent.mcpUpsert({
      id: mcpId.trim(),
      name: mcpName.trim() || mcpId.trim(),
      transport: "stdio",
      command: mcpCommand.trim(),
      args: mcpArgs.trim() === "" ? [] : mcpArgs.trim().split(/\s+/),
      enabled: true,
    });
    if (!env.ok) {
      setMcpMessage(`${env.error.code}: ${env.error.message}`);
      return;
    }
    setMcpMessage(`Saved ${env.data.name}. Use Test to start it.`);
    setMcpId("");
    setMcpName("");
    setMcpCommand("");
    setMcpArgs("");
    await refreshAgent();
  };

  const testMcp = async (id: string): Promise<void> => {
    setMcpMessage(null);
    const env = await window.opentally.agent.mcpTest(id);
    setMcpMessage(env.ok ? `${env.data.name}: ${env.data.toolCount} tool(s) discovered.` : `${env.error.code}: ${env.error.message}`);
    await refreshAgent();
  };

  const toggleMcp = async (id: string, enabled: boolean): Promise<void> => {
    const env = await window.opentally.agent.mcpToggle(id, enabled);
    if (!env.ok) setMcpMessage(`${env.error.code}: ${env.error.message}`);
    await refreshAgent();
  };

  const removeMcp = async (id: string): Promise<void> => {
    const env = await window.opentally.agent.mcpRemove(id);
    if (!env.ok) setMcpMessage(`${env.error.code}: ${env.error.message}`);
    await refreshAgent();
  };

  const openAiPanel = (): void => {
    if (agent?.provider) setAiProvider(agent.provider);
    if (agent?.baseUrl) setAiBase(agent.baseUrl);
    else if (agent?.env) setAiBase(agent.env.baseUrl);
    if (agent?.model) setAiModel(agent.model);
    if (agent?.models) setAiModels(agent.models);
    setAiStep(agent?.state === "connected" ? "live" : (agent?.models.length ?? 0) > 0 ? "tested" : "input");
    setOverlay("ai");
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      const typing = event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement;
      if (isEscape(event)) {
        // AI Chat sabse upar hota hai, isliye Esc pehle use band karta hai.
        if (chatOpen) setChatOpen(false);
        else if (overlay !== null) setOverlay(null);
        else if (formOpen) setFormOpen(false);
        else if (screen.kind !== "gateway") setScreen({ kind: "gateway" });
        return;
      }
      if (isFocusSearch(event)) {
        event.preventDefault();
        searchRef.current?.focus();
        return;
      }
      // Alt+C / Alt+F3 global hain: input me type karte waqt bhi company menu khulna chahiye.
      if (isCompanyMenu(event)) {
        event.preventDefault();
        setOverlay(overlay === "company" ? null : "company");
        return;
      }
      if (typing) return;

      if (isFunctionKey(event, "F1")) {
        event.preventDefault();
        setOverlay(overlay === "help" ? null : "help");
        return;
      }
      if (isFunctionKey(event, "F3")) {
        event.preventDefault();
        setOverlay(overlay === "company" ? null : "company");
        return;
      }
      // I sirf tab kaam karta hai jab AI live ho — greyed-out button ka shortcut bhi off rehta hai.
      if (isKey(event, "i") && agent?.state === "connected") {
        setChatOpen(true);
        return;
      }
      if (isKey(event, "k")) {
        setOverlay(overlay === "company" ? null : "company");
        return;
      }
      if (isKey(event, "q")) {
        window.close();
        return;
      }
      if (isKey(event, "c") && !formOpen) {
        setFormOpen(true);
        return;
      }
      if (formOpen && isKey(event, "a")) {
        formRef.current?.requestSubmit();
        return;
      }
      if (screen.kind === "gateway" && overlay === null && !formOpen) {
        if (event.key === "ArrowDown" || event.key === "ArrowUp") {
          event.preventDefault();
          setSelected((index) => {
            const next = event.key === "ArrowDown" ? index + 1 : index - 1;
            return (next + flatMenu.length) % flatMenu.length;
          });
          return;
        }
        if (event.key === "Enter" && activeItem?.enabled) {
          event.preventDefault();
          activeItem.run();
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [overlay, formOpen, screen, flatMenu.length, activeItem, agent, chatOpen]);

  const title =
    screen.kind === "gateway" ? "Gateway of Tally" : screen.kind === "chart" ? "Chart of Accounts" : REPORT_TITLES[screen.report];
  const filtered = companies.filter((company) => company.name.toLowerCase().includes(query.trim().toLowerCase()));
  const groupName = useMemo(() => new Map(groups.map((group) => [group.id, group.name])), [groups]);

  return (
    <div className="shell">
      <header className="navbar">
        <div className="brand">
          <span className="brand-mark">
            Open<small>Tally</small>
          </span>
        </div>
        <button type="button" className={`nav-trigger${overlay === "company" ? " open" : ""}`} onClick={() => setOverlay(overlay === "company" ? null : "company")}>
          <u>K</u>: Company
        </button>
        <button type="button" className="nav-trigger" disabled title="Data menu is not built yet">
          <u>Y</u>: Data
        </button>
        <button type="button" className="nav-trigger" disabled title="Exchange menu is not built yet">
          <u>Z</u>: Exchange
        </button>
        <div className="nav-center">
          <input
            ref={searchRef}
            className="find"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Find company (Alt+F)"
            aria-label="Find company"
          />
          <button type="button" className="goto-trigger" onClick={() => searchRef.current?.focus()}>
            <u>G</u>: Go To
          </button>
        </div>
        <div className="nav-right">
          <button type="button" className="nav-trigger" disabled title="Import is not built yet">
            <u>O</u>: Import
          </button>
          <button type="button" className="nav-trigger" disabled title="Export is not built yet">
            <u>E</u>: Export
          </button>
          <button type="button" className="nav-trigger" disabled title="Share is not built yet">
            <u>M</u>: Share
          </button>
          <button type="button" className="nav-trigger" disabled title="Print is not built yet">
            <u>P</u>: Print
          </button>
          <button type="button" className={`nav-trigger ai-trigger${agent?.state === "connected" ? " live" : ""}`} onClick={openAiPanel} title="AI setup: BYOK provider and MCP servers">
            AI{agent?.state === "connected" ? " ●" : " ○"}: <u>S</u>etup
          </button>
          <button type="button" className="nav-trigger" onClick={() => setOverlay(overlay === "help" ? null : "help")}>
            <u>F1</u>: Help
          </button>
        </div>
      </header>

      <div className="context">
        <span>{title}</span>
        <span>{current ? current.name : ""}</span>
        <button
          type="button"
          className="context-close"
          title="Back (Esc)"
          onClick={() => {
            if (overlay !== null) setOverlay(null);
            else if (screen.kind !== "gateway") setScreen({ kind: "gateway" });
          }}
        >
          ✕
        </button>
      </div>

      <aside className="rail">
        <button type="button" className="rail-cell" disabled title="Period change is not built yet">
          <span>
            F2: Date
          </span>
          <span className="chev">‹</span>
        </button>
        <button type="button" className="rail-cell" onClick={() => setOverlay(overlay === "company" ? null : "company")}>
          <span>F3: Company</span>
          <span className="chev">‹</span>
        </button>
        <div className="rail-gap" />
        <button type="button" className="rail-cell" disabled title="Drill-down is not built yet">
          <span>More Details</span>
          <span className="chev">‹</span>
        </button>
        <button type="button" className="rail-cell" disabled title="View options are not built yet">
          <span>B: Basis of Values</span>
          <span className="chev">‹</span>
        </button>
        <button type="button" className="rail-cell" disabled title="View options are not built yet">
          <span>H: Change View</span>
          <span className="chev">‹</span>
        </button>
        <button type="button" className="rail-cell rail-footer" disabled title="Configure is not built yet">
          <span>F12: Configure</span>
          <span className="chev">‹</span>
        </button>
      </aside>

      <main className="workspace">
        {error && <p className="form-error screen-body">{error}</p>}

        {screen.kind === "gateway" && (
          <div className="gateway">
            <section className="gateway-left">
              <div className="period-head">
                <span>
                  <span className="meta-label">CURRENT PERIOD</span>
                  <span className="meta-value">
                    {period ? `${shortDate(period.from)} to ${shortDate(period.to)}` : "—"}
                  </span>
                </span>
                <span>
                  <span className="meta-label">CURRENT DATE</span>
                  <span className="meta-value">{longDate(todayIso())}</span>
                </span>
              </div>
              <table className="company-table">
                <thead>
                  <tr>
                    <th>NAME OF COMPANY</th>
                    <th>DATE OF LAST ENTRY</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((company) => (
                    <tr
                      key={company.id}
                      className={current?.id === company.id ? "current" : undefined}
                      onClick={() => void openCompany(company.id)}
                    >
                      <td>
                        {company.name}
                        {current?.id === company.id && <span className="backup">(open)</span>}
                      </td>
                      <td>{current?.id === company.id ? (lastEntry ? shortDate(lastEntry) : "—") : "—"}</td>
                    </tr>
                  ))}
                  {filtered.length === 0 && (
                    <tr>
                      <td className="empty-row" colSpan={2}>
                        {companies.length === 0 ? "No companies yet." : "No company matches the search."}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </section>

            <section className="gateway-right">
              <div className="menu-card">
                <div className="menu-head">Gateway of Tally</div>
                <div className="menu-body">
                  {gatewayMenu.map((section, sectionIndex) => (
                    <div key={section.title || sectionIndex}>
                      {section.title && <div className="menu-section">{section.title}</div>}
                      {section.items.map((item) => {
                        const index = flatMenu.indexOf(item);
                        return (
                          <button
                            type="button"
                            key={`${section.title}-${item.label}`}
                            className={`menu-item${item.label === "Quit" ? " menu-quit" : ""}${index === cursor ? " selected" : ""}`}
                            disabled={!item.enabled}
                            title={item.enabled ? undefined : item.hint}
                            onClick={() => {
                              setSelected(index);
                              item.run();
                            }}
                          >
                            <Mn text={item.label} mn={item.mn} />
                          </button>
                        );
                      })}
                    </div>
                  ))}
                </div>
              </div>
            </section>
          </div>
        )}

        {screen.kind === "chart" && (
          <>
            <div className="screen-head">
              <span>Chart of Accounts</span>
              <span>{period ? `For ${shortDate(period.from)}` : ""}</span>
            </div>
            <div className="screen-body chart-columns">
              <div>
                <h3>Groups ({groups.length})</h3>
                <table className="grid">
                  <thead>
                    <tr>
                      <th>Name</th>
                    </tr>
                  </thead>
                  <tbody>
                    {groups.map((group) => (
                      <tr key={group.id}>
                        <td>{group.name}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div>
                <h3>Ledgers ({ledgers.length})</h3>
                <table className="grid">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Under</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ledgers.map((ledger) => (
                      <tr key={ledger.id}>
                        <td>{ledger.name}</td>
                        <td>{groupName.get(ledger.groupId) ?? "—"}</td>
                      </tr>
                    ))}
                    {ledgers.length === 0 && (
                      <tr>
                        <td colSpan={2}>No ledgers yet.</td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}

        {screen.kind === "report" && (
          <>
            <div className="screen-head">
              <span>{REPORT_TITLES[screen.report]}</span>
              <span>
                {period ? `${shortDate(period.from)} to ${shortDate(period.to)}` : ""}
                {report && report.kind === "balanceSheet" ? ` (as on ${shortDate(report.data.asOf)})` : ""}
              </span>
            </div>
            <div className="screen-body">{report ? <ReportView payload={report} /> : <p>Loading…</p>}</div>
          </>
        )}
      </main>

      <ApprovalDialog />

      <div className="watermark">
        {COPYRIGHT_NOTICE} · {OWNER.website}
      </div>

      <footer className="bottom">
        <button type="button" className="bottom-cell" onClick={() => window.close()}>
          <span>
            <u>Q</u>: Quit
          </span>
          <span className="chev">^</span>
        </button>
        <button type="button" className="bottom-cell" disabled title="Alter needs a list screen">
          <span>Enter: Alter</span>
          <span className="chev">^</span>
        </button>
        <button type="button" className="bottom-cell" disabled title="Select needs a list screen">
          <span>Space: Select</span>
          <span className="chev">^</span>
        </button>
        <button
          type="button"
          className="bottom-cell"
          disabled={!formOpen}
          title={formOpen ? undefined : "Accept needs an open form"}
          onClick={() => formRef.current?.requestSubmit()}
        >
          <span>
            <u>A</u>: Accept
          </span>
          <span className="chev">^</span>
        </button>
        <button type="button" className="bottom-cell" disabled={formOpen} onClick={() => setFormOpen(true)}>
          <span>
            <u>C</u>: Create Master
          </span>
          <span className="chev">^</span>
        </button>
        <button type="button" className="bottom-cell" disabled title="Delete needs a list screen">
          <span>
            <u>D</u>: Delete
          </span>
          <span className="chev">^</span>
        </button>
        <button type="button" className="bottom-cell" disabled title="Remove needs a list screen">
          <span>
            <u>R</u>: Remove Line
          </span>
          <span className="chev">^</span>
        </button>
        <button type="button" className="bottom-cell" disabled title="Restore needs a hidden line">
          <span>
            <u>U</u>: Restore Line
          </span>
          <span className="chev">^</span>
        </button>
        <button
          type="button"
          className={`bottom-cell ai-cell${agent?.state === "connected" ? " live" : ""}`}
          disabled={agent?.state !== "connected"}
          title={
            agent?.state === "connected"
              ? `${agent.model ?? "model"} connected${agent.latencyMs !== undefined ? ` · ${agent.latencyMs} ms` : ""}`
              : "Greyed out until an AI is tested and connected (AI Setup)"
          }
          onClick={() => setChatOpen(true)}
        >
          <span>
            <u>I</u>: AI Chat
          </span>
          <span className="chev">^</span>
        </button>
      </footer>

      {overlay === "company" && (
        <>
          <div className="scrim" onClick={() => setOverlay(null)} />
          <div className="popover">
            <div className="popover-head">Company</div>
            <div className="popover-body">
              <button type="button" className="popover-item" onClick={() => { setOverlay(null); setFormOpen(true); }}>
                Create company
              </button>
              <div className="popover-sep" />
              {companies.map((company) => (
                <button type="button" key={company.id} className="popover-item" onClick={() => void openCompany(company.id)}>
                  {company.name}
                  {current?.id === company.id ? " (open)" : ""}
                </button>
              ))}
              {companies.length === 0 && (
                <button type="button" className="popover-item" disabled>
                  No companies yet
                </button>
              )}
              <div className="popover-sep" />
              <button type="button" className="popover-item" disabled={current === null} onClick={() => void closeCompany()}>
                Shut company
              </button>
            </div>
          </div>
        </>
      )}

      {overlay === "reports" && (
        <>
          <div className="scrim" onClick={() => setOverlay(null)} />
          <div className="popover">
            <div className="popover-head">List of Reports</div>
            <div className="popover-body">
              {(Object.keys(REPORT_TITLES) as ReportKey[]).map((key) => (
                <button
                  type="button"
                  key={key}
                  className="popover-item"
                  onClick={() => {
                    setOverlay(null);
                    setScreen({ kind: "report", report: key });
                  }}
                >
                  {REPORT_TITLES[key]}
                </button>
              ))}
            </div>
          </div>
        </>
      )}

      {overlay === "reconcile" && (
        <>
          <div className="scrim" onClick={() => setOverlay(null)} />
          <div className="drawer wide">
            <h2>Reconcile Tally XML</h2>
            <p className="help-note">
              Read-only: compares a Tally export against this company. Nothing is written. A voucher is identified
              by number, date and type (or number and date when the export has no type).
            </p>
            <form onSubmit={(event) => void runReconcile(event)}>
              <div className="field-row">
                <label htmlFor="reconcile-path">XML file</label>
                <input
                  id="reconcile-path"
                  value={reconcilePath}
                  onChange={(event) => setReconcilePath(event.target.value)}
                  placeholder="C:\\exports\\vouchers.xml"
                  required
                />
              </div>
              <div className="field-row">
                <label htmlFor="reconcile-identity">Identity</label>
                <select
                  id="reconcile-identity"
                  value={reconcileIdentity}
                  onChange={(event) => setReconcileIdentity(event.target.value === "number-date" ? "number-date" : "number-date-type")}
                >
                  <option value="number-date-type">Number + date + type</option>
                  <option value="number-date">Number + date</option>
                </select>
              </div>
              <div className="form-actions">
                <button className="button primary" type="submit" disabled={reconcileBusy}>
                  {reconcileBusy ? "Reading…" : "Reconcile"}
                </button>
                <button className="button" type="button" onClick={() => setOverlay(null)}>
                  Close (Esc)
                </button>
              </div>
            </form>

            {reconcileResult && (
              <div className="reconcile-result">
                <dl className="figures">
                  <dt>File</dt>
                  <dd>{reconcileResult.file}</dd>
                  <dt>Vouchers in file</dt>
                  <dd>{reconcileResult.counts.fileVouchers}</dd>
                  <dt>Matched</dt>
                  <dd>{reconcileResult.counts.matched}</dd>
                  <dt>Amount differs</dt>
                  <dd>{reconcileResult.counts.amountDiffers}</dd>
                  <dt>Missing in company</dt>
                  <dd>{reconcileResult.counts.missingInCompany}</dd>
                  <dt>Rejected rows</dt>
                  <dd>{reconcileResult.counts.rejected}</dd>
                  <dt>Company only</dt>
                  <dd>{reconcileResult.counts.companyOnly}</dd>
                  <dt>Masters found / missing</dt>
                  <dd>
                    {reconcileResult.counts.mastersExisting} / {reconcileResult.counts.mastersMissing}
                  </dd>
                </dl>
                <table className="grid">
                  <thead>
                    <tr>
                      <th>No.</th>
                      <th>Date</th>
                      <th>Status</th>
                      <th className="num">File amount</th>
                      <th className="num">Company amount</th>
                    </tr>
                  </thead>
                  <tbody>
                    {reconcileResult.vouchers.map((row) => (
                      <tr key={`${row.key}-${row.status}`}>
                        <td>{row.number}</td>
                        <td>{row.date ? shortDate(row.date) : "—"}</td>
                        <td>{row.status}</td>
                        <td className="num">{paise(row.fileAmount)}</td>
                        <td className="num">{row.companyAmount === null ? "—" : paise(row.companyAmount)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {overlay === "ai" && (
        <>
          <div className="scrim" onClick={() => setOverlay(null)} />
          <div className="drawer wide">
            <h2>AI Setup</h2>
            <div className="ai-steps">
              <span className={aiStep !== "input" ? "done" : "active"}>1 Credentials</span>
              <span className={aiStep === "input" ? "" : aiStep === "tested" ? "active" : "done"}>2 Models</span>
              <span className={aiStep === "live" ? "done" : aiStep === "tested" ? "active" : ""}>3 Ping</span>
              <span className={aiStep === "live" ? "active" : ""}>4 Live</span>
            </div>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                void testAi();
              }}
            >
              <div className="field-row">
                <label htmlFor="ai-provider">API format</label>
                <select
                  id="ai-provider"
                  value={aiProvider}
                  onChange={(event) => {
                    const provider = event.target.value === "anthropic" ? "anthropic" : "openai";
                    setAiProvider(provider);
                    setAiBase(provider === "anthropic" ? "https://api.anthropic.com/v1" : "https://api.openai.com/v1");
                    setAiStep("input");
                    setAiModels([]);
                  }}
                >
                  <option value="openai">OpenAI-compatible</option>
                  <option value="anthropic">Anthropic-compatible</option>
                </select>
              </div>
              <div className="field-row">
                <label htmlFor="ai-base">Base URL</label>
                <input id="ai-base" value={aiBase} onChange={(event) => setAiBase(event.target.value)} required />
              </div>
              <div className="field-row">
                <label htmlFor="ai-key">API key</label>
                <input
                  id="ai-key"
                  type="password"
                  value={aiKey}
                  onChange={(event) => setAiKey(event.target.value)}
                  placeholder={
                    agent?.apiKeySaved
                      ? "saved — leave blank to keep it"
                      : agent?.env && aiBase === agent.env.baseUrl
                        ? "found in .env — leave blank to use it"
                        : "sk-…"
                  }
                />
              </div>
              <div className="form-actions">
                <button className="button primary" type="submit" disabled={aiBusy}>
                  {aiBusy ? "Testing…" : "Test credentials"}
                </button>
                <button className="button" type="button" onClick={() => setOverlay(null)}>
                  Close (Esc)
                </button>
              </div>
            </form>

            {aiModels.length > 0 && (
              <div className="ai-model">
                <div className="field-row">
                  <label htmlFor="ai-model">Model</label>
                  <select
                    id="ai-model"
                    value={aiModel}
                    onChange={(event) => {
                      setAiModel(event.target.value);
                      setAiStep("tested");
                    }}
                  >
                    {aiModels.map((model) => (
                      <option key={model} value={model}>
                        {model}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-actions">
                  <button
                    className="button primary"
                    type="button"
                    disabled={aiBusy || aiModel === ""}
                    onClick={() => void connectAi()}
                  >
                    {aiBusy ? "Pinging…" : "Connect & ping"}
                  </button>
                  {agent?.state === "connected" && (
                    <button className="button" type="button" onClick={() => void disconnectAi()}>
                      Disconnect
                    </button>
                  )}
                </div>
              </div>
            )}

            {aiMessage && <p className="form-error">{aiMessage}</p>}
            {agent?.note && <p className="help-note">{agent.note}</p>}
            <p className="ai-state">
              <strong>Status:</strong>{" "}
              {agent?.state === "connected"
                ? `Connected · ${agent.model ?? ""}${agent.latencyMs !== undefined ? ` · ${agent.latencyMs} ms` : ""}`
                : "Disconnected"}{" "}
              · {agent?.toolCount ?? 0} tools
            </p>

            <div className="popover-sep" />
            <h3>MCP servers</h3>
            {(agent?.mcp ?? []).map((server: McpServerStatus) => (
              <div key={server.id} className="mcp-row">
                <span>
                  {server.name}{" "}
                  <small>
                    {server.transport}
                    {server.connected ? ` · ${server.toolCount} tools` : " · not connected"}
                  </small>
                  {server.error && <em className="mcp-error"> {server.error}</em>}
                </span>
                <span className="mcp-actions">
                  <button className="button" type="button" onClick={() => void testMcp(server.id)}>
                    Test
                  </button>
                  <button className="button" type="button" onClick={() => void toggleMcp(server.id, !server.enabled)}>
                    {server.enabled ? "Disable" : "Enable"}
                  </button>
                  <button className="button" type="button" onClick={() => void removeMcp(server.id)}>
                    Remove
                  </button>
                </span>
              </div>
            ))}
            {(agent?.mcp.length ?? 0) === 0 && <p className="help-note">No MCP servers configured.</p>}

            <form
              onSubmit={(event) => {
                void addMcp(event);
              }}
            >
              <div className="field-row">
                <label htmlFor="mcp-id">Server id</label>
                <input id="mcp-id" value={mcpId} onChange={(event) => setMcpId(event.target.value)} placeholder="files" required />
              </div>
              <div className="field-row">
                <label htmlFor="mcp-name">Name</label>
                <input id="mcp-name" value={mcpName} onChange={(event) => setMcpName(event.target.value)} placeholder="Files" />
              </div>
              <div className="field-row">
                <label htmlFor="mcp-command">Command</label>
                <input id="mcp-command" value={mcpCommand} onChange={(event) => setMcpCommand(event.target.value)} placeholder="npx" required />
              </div>
              <div className="field-row">
                <label htmlFor="mcp-args">Args</label>
                <input id="mcp-args" value={mcpArgs} onChange={(event) => setMcpArgs(event.target.value)} placeholder="-y @modelcontextprotocol/server-filesystem C:\\data" />
              </div>
              <div className="form-actions">
                <button className="button primary" type="submit">
                  Add MCP server
                </button>
              </div>
            </form>
            {mcpMessage && <p className="form-error">{mcpMessage}</p>}
            <p className="help-note">
              Keys use the OS keystore when available. MCP tools are namespaced (mcp__server__tool) so they never shadow app
              actions.
            </p>
          </div>
        </>
      )}

      {overlay === "help" && (
        <>
          <div className="scrim" onClick={() => setOverlay(null)} />
          <div className="help-panel">
            <div className="popover-head">Help</div>
            <table>
              <tbody>
                <tr>
                  <td>Alt+F</td>
                  <td>focus the company search</td>
                </tr>
                <tr>
                  <td>K / F3 / Alt+C / Alt+F3</td>
                  <td>company menu (create, open, shut)</td>
                </tr>
                <tr>
                  <td>C</td>
                  <td>create company</td>
                </tr>
                <tr>
                  <td>A</td>
                  <td>accept the open form</td>
                </tr>
                <tr>
                  <td>↑ / ↓, Enter</td>
                  <td>move the Gateway menu cursor and activate</td>
                </tr>
                <tr>
                  <td>Q</td>
                  <td>quit</td>
                </tr>
                <tr>
                  <td>AI Setup</td>
                  <td>connect a BYOK model or MCP server (navbar)</td>
                </tr>
                <tr>
                  <td>I</td>
                  <td>open AI chat (only when a model is connected)</td>
                </tr>
                <tr>
                  <td>Esc</td>
                  <td>close overlay / go back</td>
                </tr>
              </tbody>
            </table>
            <p className="help-note">
              {COPYRIGHT_NOTICE} Proprietary: no copying or use without written permission.
              <br />
              Author: {OWNER.name} · {OWNER.email}
              <br />
              {OWNER.website} · {OWNER.linkedin}
              <br />
              MRN: {OWNER.mrn || "______________"}
            </p>
            <div className="help-note">
              Voucher entry, master edit, import/export, share, print and the remaining report screens are not built
              yet; entries that need them stay disabled. Tally screen-by-screen parity still needs captured
              screenshots.
            </div>
            <div className="popover-sep" />
            <div className="help-note">
              <strong>Recent actions</strong> ({actions.length} registry actions)
              <ul className="log">
                {log.map((entry, index) => (
                  <li key={`${entry}-${index}`}>{entry}</li>
                ))}
                {log.length === 0 && <li>Nothing invoked yet.</li>}
              </ul>
            </div>
          </div>
        </>
      )}

      {chatOpen && (
        <>
          <div className="scrim" onClick={() => setChatOpen(false)} />
          <div className="drawer wide chat-drawer">
            <div className="chat-head">
              <h2>AI Chat</h2>
              <span>{agent?.state === "connected" ? `${agent.model ?? "model"} · live` : "local deterministic mode"}</span>
            </div>
            <div className="chat-log">
              {chatMessages.length === 0 && (
                <p className="help-note">
                  Ask about bills, trial balance, day book, stock or the balance sheet, or tell me to open a screen. Every answer
                  comes from the open company — nothing is invented.
                </p>
              )}
              {chatMessages.map((message, index) => (
                <div key={`${message.role}-${index}`} className={`chat-msg ${message.role}`}>
                  <div className="chat-text">{message.text}</div>
                  {message.mode && (
                    <div className="chat-meta">
                      {message.mode === "ai" ? "AI" : "local deterministic"}
                      {message.traces && message.traces.length > 0
                        ? ` · ${message.traces.map((trace) => `${trace.name}${trace.ok ? "" : " (failed)"} ${trace.ms}ms`).join(", ")}`
                        : ""}
                    </div>
                  )}
                </div>
              ))}
              {chatBusy && <p className="help-note">Thinking…</p>}
            </div>
            <form className="chat-form" onSubmit={(event) => void sendChat(event)}>
              <input
                value={chatInput}
                onChange={(event) => setChatInput(event.target.value)}
                placeholder="Ask OpenTally…"
                aria-label="Chat message"
              />
              <button className="button primary" type="submit" disabled={chatBusy || chatInput.trim() === ""}>
                Send
              </button>
            </form>
          </div>
        </>
      )}

      {formOpen && (
        <>
          <div className="scrim" onClick={() => setFormOpen(false)} />
          <div className="drawer">
            <h2>Company Creation</h2>
            <form ref={formRef} onSubmit={(event) => void createCompany(event)}>
              <div className="field-row">
                <label htmlFor="company-name">Name</label>
                <input id="company-name" value={name} onChange={(event) => setName(event.target.value)} autoFocus required />
              </div>
              <div className="field-row">
                <label htmlFor="company-fy">Financial year begins</label>
                <input id="company-fy" value={fyStart} onChange={(event) => setFyStart(event.target.value)} required />
              </div>
              <div className="field-row">
                <label htmlFor="company-books">Books begin</label>
                <input id="company-books" value={booksBegin} onChange={(event) => setBooksBegin(event.target.value)} required />
              </div>
              <div className="form-actions">
                <button className="button primary" type="submit">
                  Accept
                </button>
                <button className="button" type="button" onClick={() => setFormOpen(false)}>
                  Quit (Esc)
                </button>
              </div>
            </form>
          </div>
        </>
      )}
    </div>
  );
}

const root = document.getElementById("root");
if (root === null) throw new Error("shell: #root missing");
createRoot(root).render(<App />);
