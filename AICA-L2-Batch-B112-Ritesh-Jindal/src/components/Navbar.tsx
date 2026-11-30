import React, { useState } from 'react';
import {
  FileCheck2,
  PlusCircle,
  Building2,
  Lock,
  Activity,
  CheckCircle2,
  XCircle,
  Loader2,
  X,
  MapPin,
} from 'lucide-react';
import { JobPosting, GeminiConnectionTestResult } from '../types';
import { api } from '../services/api';

interface NavbarProps {
  jobs: JobPosting[];
  activeJob: JobPosting | null;
  onSelectJob: (job: JobPosting | null) => void;
  onOpenNewJobModal: () => void;
  activeTab: 'jobs' | 'intake' | 'results';
  setActiveTab: (tab: 'jobs' | 'intake' | 'results') => void;
  onLogout?: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  jobs,
  activeJob,
  onSelectJob,
  onOpenNewJobModal,
  activeTab,
  setActiveTab,
  onLogout,
}) => {
  const [testingGemini, setTestingGemini] = useState(false);
  const [geminiTestResult, setGeminiTestResult] = useState<GeminiConnectionTestResult | null>(null);
  const [showTestPanel, setShowTestPanel] = useState(false);

  const handleTestGemini = async () => {
    setTestingGemini(true);
    setShowTestPanel(true);
    try {
      const result = await api.testGeminiConnection();
      setGeminiTestResult(result);
    } catch (err: any) {
      setGeminiTestResult({
        ok: false,
        model: 'unknown',
        latencyMs: 0,
        message: err?.message || 'Failed to test Gemini connection.',
      });
    } finally {
      setTestingGemini(false);
    }
  };

  return (
    <header className="sticky top-0 z-40 bg-slate-900 text-white border-b border-slate-800 shadow-md">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16 gap-2">
          {/* Brand */}
          <div className="flex items-center space-x-3 cursor-pointer shrink-0" onClick={() => onSelectJob(null)}>
            <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-indigo-500 to-blue-700 flex items-center justify-center text-white shadow-inner font-bold text-base tracking-wider border border-indigo-400/30">
              IQ
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <span className="font-extrabold text-lg tracking-tight text-white">Okos TalentIQ</span>
                <span className="px-2 py-0.5 text-[10px] font-semibold tracking-wide uppercase bg-indigo-500/20 text-indigo-300 rounded border border-indigo-500/30 hidden sm:inline">
                  Resume Screener
                </span>
              </div>
              <p className="text-xs text-slate-400 hidden lg:block">
                Evidence-Backed Candidate Evaluation
              </p>
            </div>
          </div>

          {/* Active Job Context & Nav Links */}
          <div className="flex items-center space-x-2 sm:space-x-3">
            {activeJob ? (
              <div className="flex items-center bg-slate-800/80 rounded-lg p-1 border border-slate-700">
                <button
                  onClick={() => setActiveTab('intake')}
                  className={`px-3 py-1.5 rounded-md text-xs sm:text-sm font-medium transition-all ${
                    activeTab === 'intake'
                      ? 'bg-indigo-600 text-white shadow-sm'
                      : 'text-slate-300 hover:text-white hover:bg-slate-700/50'
                  }`}
                >
                  2. Intake Resumes
                </button>
                <button
                  onClick={() => setActiveTab('results')}
                  className={`px-3 py-1.5 rounded-md text-xs sm:text-sm font-medium transition-all flex items-center space-x-1.5 ${
                    activeTab === 'results'
                      ? 'bg-indigo-600 text-white shadow-sm'
                      : 'text-slate-300 hover:text-white hover:bg-slate-700/50'
                  }`}
                >
                  <FileCheck2 className="w-4 h-4" />
                  <span>3. Results</span>
                  {activeJob.total_resumes !== undefined && activeJob.total_resumes > 0 && (
                    <span className="ml-1 px-1.5 py-0.2 text-[11px] bg-slate-700 text-indigo-200 rounded-full font-bold">
                      {activeJob.total_resumes}
                    </span>
                  )}
                </button>
              </div>
            ) : null}

            {/* Back to all jobs button */}
            {activeJob && (
              <button
                onClick={() => onSelectJob(null)}
                className="text-xs sm:text-sm text-slate-400 hover:text-white px-2.5 py-1.5 rounded-md hover:bg-slate-800 transition hidden sm:inline-block"
              >
                All Postings
              </button>
            )}

            {/* Job Switcher Dropdown */}
            {jobs.length > 0 && (
              <div className="relative hidden xl:block">
                <select
                  value={activeJob?.id || ''}
                  onChange={(e) => {
                    const found = jobs.find((j) => j.id === e.target.value);
                    onSelectJob(found || null);
                  }}
                  className="bg-slate-800 text-slate-200 text-xs rounded-lg px-3 py-2 border border-slate-700 focus:outline-none focus:ring-1 focus:ring-indigo-500 max-w-[180px] truncate"
                >
                  <option value="">Switch Job Posting...</option>
                  {jobs.map((j) => (
                    <option key={j.id} value={j.id}>
                      {j.title} {j.client_name ? `(${j.client_name})` : ''}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {/* Test Gemini Connection Button + Popover */}
            <div className="relative">
              <button
                type="button"
                onClick={handleTestGemini}
                disabled={testingGemini}
                className={`inline-flex items-center space-x-1.5 text-xs font-semibold px-3 py-2 rounded-lg border transition ${
                  geminiTestResult?.ok
                    ? 'bg-emerald-950/60 text-emerald-300 border-emerald-700/70 hover:bg-emerald-900/60'
                    : geminiTestResult && !geminiTestResult.ok
                    ? 'bg-rose-950/60 text-rose-300 border-rose-700/70 hover:bg-rose-900/60'
                    : 'bg-slate-800 text-slate-200 border-slate-700 hover:bg-slate-700 hover:text-white'
                }`}
                title="Verify server-side Gemini API key, model availability, and structured JSON output"
              >
                {testingGemini ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin text-indigo-400" />
                ) : geminiTestResult?.ok ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                ) : geminiTestResult && !geminiTestResult.ok ? (
                  <XCircle className="w-3.5 h-3.5 text-rose-400" />
                ) : (
                  <Activity className="w-3.5 h-3.5 text-indigo-400" />
                )}
                <span className="hidden md:inline">
                  {testingGemini ? 'Testing...' : 'Test Gemini'}
                </span>
              </button>

              {showTestPanel && (
                <div className="absolute right-0 mt-2 w-80 sm:w-96 bg-white text-slate-900 rounded-xl shadow-2xl border border-slate-200 p-4 z-50">
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <div className="flex items-center space-x-2">
                      {testingGemini ? (
                        <Loader2 className="w-4 h-4 animate-spin text-indigo-600" />
                      ) : geminiTestResult?.ok ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                      ) : (
                        <XCircle className="w-4 h-4 text-rose-600" />
                      )}
                      <h4 className="text-xs font-bold text-slate-900">
                        {testingGemini
                          ? 'Testing Gemini Connection...'
                          : geminiTestResult?.ok
                          ? 'Gemini Connection Verified'
                          : 'Gemini Connection Issue'}
                      </h4>
                    </div>
                    <button
                      type="button"
                      onClick={() => setShowTestPanel(false)}
                      className="text-slate-400 hover:text-slate-700 p-0.5 rounded"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>

                  {testingGemini ? (
                    <p className="text-xs text-slate-600">
                      Sending a synthetic structured-JSON probe to the configured server-side Gemini model...
                    </p>
                  ) : geminiTestResult ? (
                    <div className="space-y-2.5 text-xs">
                      <p
                        className={`p-2.5 rounded-lg border leading-relaxed ${
                          geminiTestResult.ok
                            ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                            : 'bg-rose-50 border-rose-200 text-rose-900'
                        }`}
                      >
                        {geminiTestResult.message}
                      </p>

                      <div className="grid grid-cols-2 gap-2 text-[11px] bg-slate-50 p-2.5 rounded-lg border border-slate-200">
                        <div>
                          <span className="text-slate-400 block">Configured Model</span>
                          <span className="font-mono font-semibold text-slate-800">{geminiTestResult.model}</span>
                        </div>
                        <div>
                          <span className="text-slate-400 block">Latency / JSON Check</span>
                          <span className="font-semibold text-slate-800">
                            {geminiTestResult.latencyMs} ms •{' '}
                            {geminiTestResult.structuredValid ? 'Valid JSON' : 'Not Verified'}
                          </span>
                        </div>
                        {!geminiTestResult.ok && (geminiTestResult.httpStatus || geminiTestResult.errorCode) && (
                          <div className="col-span-2 pt-1.5 border-t border-slate-200 flex items-center justify-between text-[11px]">
                            <span className="text-slate-500">Upstream Status</span>
                            <span className="font-mono font-semibold text-rose-700">
                              {geminiTestResult.httpStatus ? `HTTP ${geminiTestResult.httpStatus}` : ''}
                              {geminiTestResult.httpStatus && geminiTestResult.errorCode ? ' • ' : ''}
                              {geminiTestResult.errorCode || ''}
                            </span>
                          </div>
                        )}
                      </div>

                      {!geminiTestResult.ok && (
                        <p className="text-[11px] text-slate-500">
                          Check <span className="font-semibold text-slate-700">GEMINI_API_KEY</span> in AI Studio Secrets (or server environment) and verify model access.
                        </p>
                      )}

                      <div className="flex justify-end pt-1">
                        <button
                          type="button"
                          onClick={handleTestGemini}
                          className="text-[11px] font-semibold text-indigo-600 hover:text-indigo-800"
                        >
                          Run test again
                        </button>
                      </div>
                    </div>
                  ) : null}
                </div>
              )}
            </div>

            {/* New Job Button */}
            <button
              onClick={onOpenNewJobModal}
              className="inline-flex items-center space-x-1.5 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white text-xs sm:text-sm font-semibold px-3.5 py-2 rounded-lg shadow-sm transition hover:shadow-indigo-500/20 active:scale-95"
            >
              <PlusCircle className="w-4 h-4" />
              <span className="hidden sm:inline">New Posting</span>
              <span className="sm:hidden">New</span>
            </button>

            {/* Lock / Sign Out Gate Button */}
            {onLogout && (
              <button
                onClick={onLogout}
                className="p-2 text-slate-400 hover:text-white hover:bg-slate-800 rounded-lg transition"
                title="Lock Workspace (Shared Password Gate)"
              >
                <Lock className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Active Job Sub-banner */}
      {activeJob && (
        <div className="bg-slate-800/90 border-t border-slate-700/60 px-4 py-2 text-xs text-slate-300">
          <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-slate-400">Current Role:</span>
              <span className="font-semibold text-white">{activeJob.title}</span>
              {activeJob.client_name && (
                <span className="inline-flex items-center text-slate-400 bg-slate-900/60 px-2 py-0.5 rounded border border-slate-700">
                  <Building2 className="w-3 h-3 mr-1 text-slate-400" />
                  {activeJob.client_name}
                </span>
              )}
              {activeJob.location_enabled && activeJob.location_city && (
                <span className="inline-flex items-center text-indigo-300 bg-indigo-950/60 px-2 py-0.5 rounded border border-indigo-800/70">
                  <MapPin className="w-3 h-3 mr-1" />
                  {activeJob.location_city}
                  {activeJob.location_nearby?.length > 0 && ` (+${activeJob.location_nearby.length} nearby)`}
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-4 text-xs">
              <span className="text-slate-400">
                Resumes: <strong className="text-white">{activeJob.total_resumes || 0}</strong>
              </span>
              <span className="text-slate-400">
                Current Scores:{' '}
                <strong className="text-emerald-400">
                  {activeJob.current_screened_resumes ?? activeJob.screened_resumes ?? 0}
                </strong>
              </span>
              {(activeJob.outdated_resumes || 0) > 0 && (
                <span className="text-amber-300">
                  Outdated/Legacy: <strong>{activeJob.outdated_resumes}</strong>
                </span>
              )}
              {(activeJob.failed_resumes || 0) > 0 && (
                <span className="text-rose-300">
                  Failed: <strong>{activeJob.failed_resumes}</strong>
                </span>
              )}
              <span className="text-slate-400">
                Shortlisted: <strong className="text-indigo-400">{activeJob.shortlisted_resumes || 0}</strong>
              </span>
              {activeJob.top_score !== null && activeJob.top_score !== undefined && (
                <span className="text-slate-400">
                  Top Score: <strong className="text-amber-400">{activeJob.top_score}%</strong>
                </span>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  );
};
