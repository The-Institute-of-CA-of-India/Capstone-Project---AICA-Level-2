import React, { useMemo, useState } from 'react';
import {
  AlertCircle,
  Check,
  CheckSquare,
  FileText,
  ListPlus,
  Loader2,
  Plus,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react';
import type {
  AIChatMessage,
  AIInvestigationReport,
  AIProcedureRecommendation,
  AuditTaskItem,
  FindingDisposition,
  ForensicAnalysisResult,
  ForensicSettings,
  InvoiceEvidenceCheck,
} from '../types/forensics';
import { PriorityText } from './DashboardView';

interface AIInvestigationViewProps {
  analysis: ForensicAnalysisResult;
  settings: ForensicSettings;
  aiReport: AIInvestigationReport | null;
  dispositions: Record<string, FindingDisposition>;
  evidenceChecks: InvoiceEvidenceCheck[];
  tasks: AuditTaskItem[];
  chatHistory: AIChatMessage[];
  onReportGenerated: (report: AIInvestigationReport) => void;
  onAppendChatMessages: (msgs: AIChatMessage[]) => void;
  onClearChatHistory: () => void;
  onUpsertTask: (task: AuditTaskItem) => void;
}

const SUGGESTED_QUESTIONS = [
  'Which active vendor poses the highest combined risk across modules after cleared items?',
  'Do any uploaded invoice Vision checks show discrepancies we should escalate?',
  'What supporting audit documents should we request for the split-payment clusters?',
  'How should we explain the Benford digit deviations without overstating fraud risk?',
];

function buildTaskTitle(proc: AIProcedureRecommendation): string {
  const prefix = `${proc.targetArea}: `;
  const maxBody = Math.max(20, 280 - prefix.length);
  const body =
    proc.procedure.length > maxBody
      ? `${proc.procedure.slice(0, maxBody - 1).trim()}…`
      : proc.procedure;
  return `${prefix}${body}`;
}

function extractFirstTxnId(text: string, validTxnIds: Set<string>): string {
  const matches = text.match(/\b[A-Z]{2,6}[-_][A-Z0-9-]{2,20}\b/gi) ?? [];
  for (const m of matches) {
    if (validTxnIds.has(m)) return m;
    const upper = m.toUpperCase();
    for (const id of validTxnIds) {
      if (id.toUpperCase() === upper) return id;
    }
  }
  return '';
}

export const AIInvestigationView: React.FC<AIInvestigationViewProps> = ({
  analysis,
  settings,
  aiReport,
  dispositions,
  evidenceChecks,
  tasks,
  chatHistory,
  onReportGenerated,
  onAppendChatMessages,
  onClearChatHistory,
  onUpsertTask,
}) => {
  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [questionInput, setQuestionInput] = useState('');
  const [isAsking, setIsAsking] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);

  const validTxnIds = useMemo(
    () => new Set(analysis.findings.map((f) => f.transactionId)),
    [analysis.findings]
  );

  const existingTaskTitles = useMemo(
    () => new Set(tasks.map((t) => t.title.trim().toLowerCase())),
    [tasks]
  );

  const dispCounts = useMemo(() => {
    const counts = { confirmed: 0, query: 0, cleared: 0 };
    Object.values(dispositions).forEach((d) => {
      if (d.status === 'Confirmed Exception') counts.confirmed += 1;
      else if (d.status === 'Query Raised') counts.query += 1;
      else if (d.status === 'False Positive') counts.cleared += 1;
    });
    return counts;
  }, [dispositions]);

  const discrepancyCheckCount = useMemo(
    () => evidenceChecks.filter((c) => c.verdict === 'Discrepancy Found').length,
    [evidenceChecks]
  );

  const reportIsStale = useMemo(() => {
    if (!aiReport?.generatedAt) return false;
    const reportTs = Date.parse(aiReport.generatedAt);
    if (!Number.isFinite(reportTs)) return false;
    const newerDisp = Object.values(dispositions).some((d) => Date.parse(d.updatedAt) > reportTs);
    const newerCheck = evidenceChecks.some((c) => Date.parse(c.createdAt) > reportTs);
    return newerDisp || newerCheck;
  }, [aiReport, dispositions, evidenceChecks]);

  const runGeminiInvestigation = async () => {
    setIsLoading(true);
    setErrorMsg(null);
    try {
      const resp = await fetch('/api/forensics/investigate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ analysis, settings, dispositions, evidenceChecks }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || `Server returned status ${resp.status}`);
      }
      onReportGenerated(data as AIInvestigationReport);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to run Gemini investigation.');
    } finally {
      setIsLoading(false);
    }
  };

  const askFollowUp = async (promptText: string) => {
    const trimmed = promptText.trim();
    if (!trimmed || isAsking) return;

    setChatError(null);
    const userMsg: AIChatMessage = {
      id: `msg_${Date.now()}_user`,
      role: 'user',
      content: trimmed,
      timestamp: new Date().toISOString(),
    };
    const nextHistory = [...chatHistory, userMsg];
    onAppendChatMessages([userMsg]);
    setQuestionInput('');
    setIsAsking(true);

    try {
      const resp = await fetch('/api/forensics/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question: trimmed,
          analysis,
          settings,
          history: nextHistory,
          dispositions,
          evidenceChecks,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || `Server returned status ${resp.status}`);
      }
      const assistantMsg: AIChatMessage = {
        id: `msg_${Date.now()}_assistant`,
        role: 'assistant',
        content: data.answer,
        timestamp: data.timestamp || new Date().toISOString(),
      };
      onAppendChatMessages([assistantMsg]);
    } catch (err: unknown) {
      setChatError(err instanceof Error ? err.message : 'Failed to get AI response.');
    } finally {
      setIsAsking(false);
    }
  };

  const pushProcedureToTodo = (proc: AIProcedureRecommendation, idx: number) => {
    const title = buildTaskTitle(proc);
    if (existingTaskTitles.has(title.trim().toLowerCase())) return;
    const txnId = extractFirstTxnId(`${proc.targetArea} ${proc.procedure}`, validTxnIds);
    onUpsertTask({
      id: `task-ai-${Date.now()}-${idx}`,
      title,
      txnId,
      status: 'pending',
    });
  };

  const unaddedHighProcs = useMemo(() => {
    if (!aiReport) return [];
    return aiReport.recommendedProcedures
      .map((proc, idx) => ({ proc, idx, title: buildTaskTitle(proc) }))
      .filter(
        ({ proc, title }) =>
          proc.priority === 'High' && !existingTaskTitles.has(title.trim().toLowerCase())
      );
  }, [aiReport, existingTaskTitles]);

  const pushAllHighProcedures = () => {
    unaddedHighProcs.forEach(({ proc, idx }) => pushProcedureToTodo(proc, idx));
  };

  return (
    <div className="space-y-6">
      {/* Control Banner */}
      <div className="rounded-lg border border-slate-200 bg-white p-6 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl">
            <h2 className="text-base font-semibold text-slate-900">
              AI Forensic Investigation &amp; Hypothesis Engine
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-600">
              Synthesizes deterministic ledger findings, working-paper dispositions, and Vision invoice checks using Gemini to separate verified facts from assumptions and hypotheses, and recommend corroborative audit procedures. Never fabricates transactions or declares fraud solely from red flags.
            </p>
          </div>
          <button
            type="button"
            disabled={isLoading || analysis.totalTransactions === 0}
            onClick={runGeminiInvestigation}
            className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-4 py-2.5 text-xs font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50 whitespace-nowrap shrink-0"
          >
            {isLoading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Analysing Findings &amp; Evidence...
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                {aiReport ? 'Regenerate AI Investigation' : 'Run AI Forensic Investigation'}
              </>
            )}
          </button>
        </div>

        {/* Live Working-Paper Context Summary */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-600">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono tabular-nums text-[11px]">
            <span className="font-sans font-medium text-slate-700">Context fed to Gemini:</span>
            <span>{analysis.findings.length} alerts</span>
            <span className="text-slate-300">|</span>
            <span className={dispCounts.confirmed > 0 ? 'text-rose-700 font-medium' : ''}>
              {dispCounts.confirmed} confirmed
            </span>
            <span className={dispCounts.query > 0 ? 'text-amber-700 font-medium' : ''}>
              {dispCounts.query} queries
            </span>
            <span className={dispCounts.cleared > 0 ? 'text-emerald-700 font-medium' : ''}>
              {dispCounts.cleared} cleared FP
            </span>
            <span className="text-slate-300">|</span>
            <span className={discrepancyCheckCount > 0 ? 'text-rose-700 font-medium' : ''}>
              {evidenceChecks.length} Vision check{evidenceChecks.length === 1 ? '' : 's'}
              {discrepancyCheckCount > 0 ? ` (${discrepancyCheckCount} mismatch)` : ''}
            </span>
          </div>
          {reportIsStale && (
            <span className="text-[11px] font-medium text-amber-700">
              New sign-offs or invoice checks saved since last run — regenerate to update narrative.
            </span>
          )}
        </div>

        {errorMsg && (
          <div className="flex items-start gap-2.5 rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
            <span>{errorMsg}</span>
          </div>
        )}
      </div>

      {/* Loading Skeleton */}
      {isLoading && !aiReport && (
        <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-6">
          <div className="h-4 w-48 animate-pulse rounded bg-slate-200" />
          <div className="h-3 w-full animate-pulse rounded bg-slate-100" />
          <div className="h-3 w-5/6 animate-pulse rounded bg-slate-100" />
          <div className="grid grid-cols-1 gap-4 pt-4 md:grid-cols-2">
            <div className="h-36 animate-pulse rounded bg-slate-100" />
            <div className="h-36 animate-pulse rounded bg-slate-100" />
          </div>
        </div>
      )}

      {/* Structured AI Report */}
      {aiReport && (
        <div className="space-y-6">
          {/* Executive Summary */}
          <div className="rounded-lg border border-slate-200 bg-white p-6">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <h3 className="text-sm font-semibold text-slate-900">
                1. Executive Forensic Interpretation
              </h3>
              <span className="text-[11px] font-mono text-slate-500">
                {aiReport.modelUsed} · {new Date(aiReport.generatedAt).toLocaleString()}
              </span>
            </div>
            <p className="mt-4 text-sm leading-relaxed text-slate-700 whitespace-pre-line">
              {aiReport.executiveSummary}
            </p>
          </div>

          {/* Suspicious Patterns: Facts vs Assumptions vs Hypotheses */}
          <div className="rounded-lg border border-slate-200 bg-white p-6">
            <h3 className="text-sm font-semibold text-slate-900 border-b border-slate-100 pb-3">
              2. Suspicious Pattern Analysis (Facts vs. Assumptions vs. Hypotheses)
            </h3>
            <div className="mt-4 space-y-5 divide-y divide-slate-100">
              {aiReport.suspiciousPatterns.map((pat, idx) => (
                <div key={idx} className={idx > 0 ? 'pt-5' : ''}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="text-sm font-semibold text-slate-900">{pat.title}</h4>
                    <PriorityText priority={pat.priority} />
                  </div>
                  <div className="mt-3 grid grid-cols-1 gap-4 md:grid-cols-3 text-xs leading-relaxed">
                    <div className="rounded-md bg-slate-50 p-3.5">
                      <div className="font-semibold text-slate-900">Verified Facts</div>
                      <p className="mt-1.5 text-slate-700">{pat.facts}</p>
                    </div>
                    <div className="rounded-md bg-slate-50 p-3.5">
                      <div className="font-semibold text-slate-900">Analytical Assumptions</div>
                      <p className="mt-1.5 text-slate-700">{pat.assumptions}</p>
                    </div>
                    <div className="rounded-md bg-blue-50/60 p-3.5">
                      <div className="font-semibold text-blue-950">Investigation Hypothesis</div>
                      <p className="mt-1.5 text-slate-700">{pat.hypothesis}</p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Control Weaknesses + Recommended Procedures */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="rounded-lg border border-slate-200 bg-white p-6 lg:col-span-5">
              <h3 className="text-sm font-semibold text-slate-900 border-b border-slate-100 pb-3">
                3. Potential Internal Control Weaknesses
              </h3>
              <div className="mt-4 space-y-4 divide-y divide-slate-100">
                {aiReport.controlWeaknesses.map((cw, i) => (
                  <div key={i} className={i > 0 ? 'pt-4' : ''}>
                    <div className="text-xs font-semibold text-slate-900">{cw.controlArea}</div>
                    <p className="mt-1 text-xs text-slate-600">{cw.observation}</p>
                    <p className="mt-1.5 text-[11px] font-medium text-amber-800">
                      Exposure: {cw.potentialImpact}
                    </p>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-6 lg:col-span-7">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <h3 className="text-sm font-semibold text-slate-900">
                  4. Recommended Forensic Procedures &amp; Supporting Documents
                </h3>
                {unaddedHighProcs.length > 0 && (
                  <button
                    type="button"
                    onClick={pushAllHighProcedures}
                    className="inline-flex items-center gap-1.5 rounded-md bg-blue-50 px-2.5 py-1 text-[11px] font-semibold text-blue-700 hover:bg-blue-100 whitespace-nowrap shrink-0"
                  >
                    <ListPlus className="h-3.5 w-3.5" />
                    Add All High-Priority ({unaddedHighProcs.length})
                  </button>
                )}
              </div>
              <div className="mt-4 space-y-4 divide-y divide-slate-100">
                {aiReport.recommendedProcedures.map((proc, i) => {
                  const candidateTitle = buildTaskTitle(proc);
                  const alreadyAdded = existingTaskTitles.has(
                    candidateTitle.trim().toLowerCase()
                  );
                  return (
                    <div key={i} className={i > 0 ? 'pt-4' : ''}>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-900">
                          <CheckSquare className="h-3.5 w-3.5 text-blue-600 shrink-0" />
                          {proc.targetArea}
                        </span>
                        <div className="flex items-center gap-3">
                          <PriorityText priority={proc.priority} />
                          <button
                            type="button"
                            disabled={alreadyAdded}
                            onClick={() => pushProcedureToTodo(proc, i)}
                            className={`inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium transition-colors whitespace-nowrap shrink-0 ${
                              alreadyAdded
                                ? 'bg-emerald-50 text-emerald-700 cursor-default'
                                : 'border border-slate-200 bg-white text-slate-700 hover:border-blue-600 hover:text-blue-700'
                            }`}
                          >
                            {alreadyAdded ? (
                              <>
                                <Check className="h-3 w-3" />
                                In Audit To-Do
                              </>
                            ) : (
                              <>
                                <Plus className="h-3 w-3" />
                                Add to To-Do
                              </>
                            )}
                          </button>
                        </div>
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-slate-700">
                        {proc.procedure}
                      </p>
                      <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-slate-500">
                        <FileText className="h-3 w-3 text-slate-400" />
                        <span className="font-medium text-slate-700">Evidence to Request:</span>
                        <span>{proc.supportingDocuments.join(' · ')}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Disclaimer */}
          <div className="flex items-start gap-2.5 rounded-lg border border-slate-200 bg-slate-900 px-5 py-4 text-xs text-slate-200">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-blue-400" />
            <div>
              <span className="font-semibold text-white">Professional Audit Standard Notice: </span>
              {aiReport.professionalDisclaimer}
            </div>
          </div>
        </div>
      )}

      {/* Grounded Forensic Copilot Q&A (Persisted per Engagement) */}
      <div className="rounded-lg border border-slate-200 bg-white p-6">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Interactive Forensic Q&amp;A (Grounded in Current Working Papers)
            </h3>
            <p className="mt-0.5 text-xs text-slate-500">
              Thread persists across tabs and syncs to Firestore when your workspace is saved. Incorporates dispositions and Vision invoice checks.
            </p>
          </div>
          {chatHistory.length > 0 && (
            <button
              type="button"
              onClick={onClearChatHistory}
              className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:bg-rose-50 hover:border-rose-200 hover:text-rose-700 whitespace-nowrap shrink-0"
            >
              <Trash2 className="h-3 w-3" />
              Clear Thread
            </button>
          )}
        </div>

        <div className="mt-3 flex flex-wrap gap-2">
          {SUGGESTED_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              disabled={isAsking}
              onClick={() => void askFollowUp(q)}
              className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-left text-[11px] text-slate-700 hover:border-blue-500 hover:bg-blue-50/60"
            >
              {q}
            </button>
          ))}
        </div>

        {chatHistory.length > 0 && (
          <div className="mt-4 max-h-96 space-y-3 overflow-y-auto rounded-md border border-slate-100 bg-slate-50/70 p-4">
            {chatHistory.map((m, idx) => (
              <div
                key={m.id || idx}
                className={`rounded-md px-3.5 py-2.5 text-xs leading-relaxed ${
                  m.role === 'user'
                    ? 'ml-auto max-w-2xl bg-slate-900 text-white'
                    : 'mr-auto max-w-3xl border border-slate-200 bg-white text-slate-800'
                }`}
              >
                <div className="mb-1 flex items-center justify-between gap-4 text-[10px] opacity-70">
                  <span className="font-medium">
                    {m.role === 'user' ? 'Chartered Accountant' : 'Veritas Forensic AI'}
                  </span>
                  <span className="font-mono tabular-nums">
                    {new Date(m.timestamp).toLocaleTimeString([], {
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </span>
                </div>
                <div className="whitespace-pre-line">{m.content}</div>
              </div>
            ))}
            {isAsking && (
              <div className="inline-flex items-center gap-2 text-xs text-slate-500">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Reviewing ledger evidence &amp; working papers...
              </div>
            )}
          </div>
        )}

        {chatError && (
          <div className="mt-3 flex items-center gap-2 text-xs text-rose-700">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            <span>{chatError}</span>
          </div>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void askFollowUp(questionInput);
          }}
          className="mt-4 flex items-center gap-2"
        >
          <input
            type="text"
            value={questionInput}
            onChange={(e) => setQuestionInput(e.target.value)}
            placeholder="Ask about flagged vendors, cleared false positives, Vision discrepancies, or audit steps..."
            className="flex-1 rounded-md border border-slate-200 bg-white px-3.5 py-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
          />
          <button
            type="submit"
            disabled={isAsking || !questionInput.trim()}
            className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap shrink-0"
          >
            <Send className="h-3.5 w-3.5" />
            Ask
          </button>
        </form>
      </div>
    </div>
  );
};
