import React, { useState } from 'react';
import {
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  Star,
  Download,
  Filter,
  Search,
  Sparkles,
  ArrowUpDown,
  Eye,
  Loader2,
  MapPin,
  ShieldCheck,
  ShieldAlert,
  HelpCircle,
  RefreshCw,
  Edit3,
  Clock,
  ScanText,
} from 'lucide-react';
import {
  JobPosting,
  Resume,
  ScreeningProgress,
  MandatoryEligibility,
  LocationMatchStatus,
} from '../types';
import { api } from '../services/api';

export interface QuotaPauseInfo {
  reason: string;
  code: string | null;
  quotaScope: 'temporary' | 'daily_or_zero' | 'unspecified' | null;
  retryAfterSeconds: number | null;
  resumeAt: string | null;
}

interface ScreeningResultsProps {
  job: JobPosting;
  resumes: Resume[];
  onToggleShortlist: (resumeId: string, current: boolean) => Promise<void>;
  onScreenResumes: (options?: { rescreenAll?: boolean; resumeIds?: string[] }) => Promise<void>;
  onRetryOcr?: (resumeId: string) => Promise<void>;
  onInspectResume: (resume: Resume) => void;
  onNavigateToIntake: () => void;
  onEditJob?: () => void;
  isScreening: boolean;
  screeningProgress?: ScreeningProgress | null;
  quotaPause?: QuotaPauseInfo | null;
  onDismissQuotaPause?: () => void;
}

type ScoreBucketId = 'all' | 'below_60' | '60_69' | '70_79' | '80_plus';
type EligibilityFilter = 'all' | MandatoryEligibility;

interface ScoreBucketOption {
  id: ScoreBucketId;
  label: string;
  headerLabel: string;
  matches: (score: number) => boolean;
}

const SCORE_BUCKETS: ScoreBucketOption[] = [
  { id: 'all', label: 'All', headerLabel: 'All Scores', matches: () => true },
  { id: 'below_60', label: '< 60%', headerLabel: 'Below 60%', matches: (s) => s < 60 },
  { id: '60_69', label: '60–69%', headerLabel: '60% – 69%', matches: (s) => s >= 60 && s < 70 },
  { id: '70_79', label: '70–79%', headerLabel: '70% – 79%', matches: (s) => s >= 70 && s < 80 },
  { id: '80_plus', label: '80–100%', headerLabel: '80% – 100%', matches: (s) => s >= 80 },
];

function renderEligibilityBadge(eligibility?: MandatoryEligibility | null) {
  if (!eligibility) return null;
  if (eligibility === 'Meets mandatory criteria') {
    return (
      <span className="inline-flex items-center text-[11px] font-bold bg-emerald-50 text-emerald-800 border border-emerald-200 px-2.5 py-0.5 rounded-full">
        <ShieldCheck className="w-3.5 h-3.5 mr-1 text-emerald-600 shrink-0" />
        Meets mandatory criteria
      </span>
    );
  }
  if (eligibility === 'Mandatory criterion unmet') {
    return (
      <span className="inline-flex items-center text-[11px] font-bold bg-rose-100 text-rose-900 border border-rose-300 px-2.5 py-0.5 rounded-full">
        <ShieldAlert className="w-3.5 h-3.5 mr-1 text-rose-700 shrink-0" />
        Mandatory criterion unmet
      </span>
    );
  }
  if (eligibility === 'Needs verification') {
    return (
      <span className="inline-flex items-center text-[11px] font-bold bg-amber-100 text-amber-900 border border-amber-300 px-2.5 py-0.5 rounded-full">
        <HelpCircle className="w-3.5 h-3.5 mr-1 text-amber-700 shrink-0" />
        Needs verification
      </span>
    );
  }
  return (
    <span className="inline-flex items-center text-[11px] font-medium bg-slate-100 text-slate-600 border border-slate-200 px-2.5 py-0.5 rounded-full">
      No mandatory criteria
    </span>
  );
}

function renderLocationBadge(
  status?: LocationMatchStatus | null,
  detectedCity?: string | null,
  job?: JobPosting
) {
  if (!status || status === 'disabled') return null;

  if (status === 'job_city') {
    return (
      <span className="inline-flex items-center text-[11px] font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200 px-2 py-0.5 rounded-md">
        <MapPin className="w-3 h-3 mr-1 text-emerald-600" />
        {detectedCity || job?.location_city || 'Job city'} (Job city)
      </span>
    );
  }
  if (status === 'nearby_city') {
    return (
      <span className="inline-flex items-center text-[11px] font-semibold bg-teal-50 text-teal-800 border border-teal-200 px-2 py-0.5 rounded-md">
        <MapPin className="w-3 h-3 mr-1 text-teal-600" />
        {detectedCity || 'Nearby'} (Nearby)
      </span>
    );
  }
  if (status === 'other_city') {
    return (
      <span className="inline-flex items-center text-[11px] font-semibold bg-slate-100 text-slate-700 border border-slate-200 px-2 py-0.5 rounded-md">
        <MapPin className="w-3 h-3 mr-1 text-slate-500" />
        {detectedCity || 'Other city'} (Other location)
      </span>
    );
  }
  return (
    <span className="inline-flex items-center text-[11px] font-semibold bg-amber-50 text-amber-900 border border-amber-300 px-2 py-0.5 rounded-md">
      <MapPin className="w-3 h-3 mr-1 text-amber-600" />
      Location unknown
    </span>
  );
}

export const ScreeningResults: React.FC<ScreeningResultsProps> = ({
  job,
  resumes,
  onToggleShortlist,
  onScreenResumes,
  onRetryOcr,
  onInspectResume,
  onNavigateToIntake,
  onEditJob,
  isScreening,
  screeningProgress,
  quotaPause,
  onDismissQuotaPause,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [scoreBucket, setScoreBucket] = useState<ScoreBucketId>('all');
  const [shortlistFilter, setShortlistFilter] = useState<'all' | 'shortlisted'>('all');
  const [eligibilityFilter, setEligibilityFilter] = useState<EligibilityFilter>('all');
  const [sortOrder, setSortOrder] = useState<'score_desc' | 'score_asc' | 'name'>('score_desc');
  const [isDownloadingZip, setIsDownloadingZip] = useState(false);
  const [downloadingResumeId, setDownloadingResumeId] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [retryingOcrId, setRetryingOcrId] = useState<string | null>(null);

  // Partition resumes strictly: only `current` scores appear in current rankings
  const currentResumes = resumes.filter(
    (r) => r.assessment_status === 'current' && r.match_score !== null && r.match_score !== undefined
  );
  const incompleteResumes = resumes.filter((r) => r.assessment_status === 'incomplete');
  const outdatedOrLegacyResumes = resumes.filter(
    (r) => r.assessment_status === 'outdated' || r.assessment_status === 'legacy'
  );
  const failedResumes = resumes.filter(
    (r) => r.assessment_status === 'failed' || r.status === 'error'
  );
  const pendingResumes = resumes.filter(
    (r) => r.assessment_status === 'pending' && r.status === 'pending'
  );

  const shortlistedCount = resumes.filter((r) => r.is_shortlisted).length;
  const activeBucket = SCORE_BUCKETS.find((b) => b.id === scoreBucket) || SCORE_BUCKETS[0];

  // Base pool for bucket counts (only current ranked assessments)
  const basePoolForBuckets = currentResumes.filter((resume) => {
    if (shortlistFilter === 'shortlisted' && !resume.is_shortlisted) return false;
    if (eligibilityFilter !== 'all' && resume.mandatory_eligibility !== eligibilityFilter) return false;
    if (searchTerm.trim()) {
      const q = searchTerm.toLowerCase();
      const matchName = resume.candidate_name.toLowerCase().includes(q);
      const matchSummary = (resume.summary || '').toLowerCase().includes(q);
      const matchCity = (resume.detected_city || '').toLowerCase().includes(q);
      const matchSkills = (resume.matching_skills || []).some((s) => s.toLowerCase().includes(q));
      if (!matchName && !matchSummary && !matchSkills && !matchCity) return false;
    }
    return true;
  });

  const filteredCurrentResumes = basePoolForBuckets.filter((resume) => {
    const score = resume.match_score as number;
    return activeBucket.matches(score);
  });

  filteredCurrentResumes.sort((a, b) => {
    if (sortOrder === 'score_desc') {
      return (b.match_score as number) - (a.match_score as number);
    } else if (sortOrder === 'score_asc') {
      return (a.match_score as number) - (b.match_score as number);
    } else {
      return a.candidate_name.localeCompare(b.candidate_name);
    }
  });

  const handleDownloadShortlistedZip = async () => {
    if (shortlistedCount === 0) return;
    try {
      setIsDownloadingZip(true);
      setDownloadError(null);
      await api.downloadShortlistedZip(job.id, false);
    } catch (err: any) {
      setDownloadError(err?.message || 'Failed to download shortlisted ZIP');
    } finally {
      setIsDownloadingZip(false);
    }
  };

  const handleDownloadSingleResume = async (resume: Resume) => {
    try {
      setDownloadingResumeId(resume.id);
      setDownloadError(null);
      await api.downloadResumeFile(resume.id, resume.file_name || `${resume.candidate_name}.pdf`);
    } catch (err: any) {
      setDownloadError(err?.message || 'Failed to download candidate CV');
    } finally {
      setDownloadingResumeId(null);
    }
  };

  const handleRetryOcrClick = async (resumeId: string) => {
    if (!onRetryOcr) return;
    try {
      setRetryingOcrId(resumeId);
      await onRetryOcr(resumeId);
    } finally {
      setRetryingOcrId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Header & Metrics Bar */}
      <div className="bg-white rounded-2xl p-6 border border-slate-200 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 mb-1">
            <span className="font-semibold uppercase tracking-wider text-indigo-600">
              Screening Results
            </span>
            <span>• Criteria v{job.criteria_version || 1}</span>
            {job.client_name && <span>• {job.client_name}</span>}
          </div>
          <h2 className="text-xl font-bold text-slate-900">{job.title}</h2>
          <div className="flex flex-wrap items-center gap-2.5 mt-2 text-xs text-slate-600">
            <span>
              Current Ranked: <strong className="text-emerald-700">{currentResumes.length}</strong>
            </span>
            <span>•</span>
            <span>
              Shortlisted: <strong className="text-amber-600">{shortlistedCount}</strong>
            </span>
            {outdatedOrLegacyResumes.length > 0 && (
              <>
                <span>•</span>
                <span className="text-amber-900 bg-amber-100 px-2.5 py-0.5 rounded-full font-semibold border border-amber-300">
                  {outdatedOrLegacyResumes.length} outdated / previous
                </span>
              </>
            )}
            {failedResumes.length > 0 && (
              <>
                <span>•</span>
                <span className="text-rose-800 bg-rose-50 px-2.5 py-0.5 rounded-full font-semibold border border-rose-200">
                  {failedResumes.length} failed (unscored)
                </span>
              </>
            )}
            {pendingResumes.length > 0 && (
              <>
                <span>•</span>
                <span className="text-slate-700 bg-slate-100 px-2.5 py-0.5 rounded-full font-medium">
                  {pendingResumes.length} pending
                </span>
              </>
            )}
          </div>
        </div>

        {/* Global Batch Actions */}
        <div className="flex flex-wrap items-center gap-2">
          {onEditJob && (
            <button
              type="button"
              onClick={onEditJob}
              className="inline-flex items-center space-x-1.5 text-xs font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 px-3 py-2 rounded-xl border border-slate-200 transition"
            >
              <Edit3 className="w-3.5 h-3.5" />
              <span>Edit Criteria</span>
            </button>
          )}

          {failedResumes.length > 0 && (
            <button
              onClick={() => onScreenResumes({ resumeIds: failedResumes.map((r) => r.id) })}
              disabled={isScreening}
              className="inline-flex items-center space-x-1.5 bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold px-3 py-2 rounded-xl shadow-xs transition disabled:opacity-50"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Retry Failed ({failedResumes.length})</span>
            </button>
          )}

          {outdatedOrLegacyResumes.length > 0 && (
            <button
              onClick={() => onScreenResumes({ resumeIds: outdatedOrLegacyResumes.map((r) => r.id) })}
              disabled={isScreening}
              className="inline-flex items-center space-x-1.5 bg-amber-500 hover:bg-amber-600 text-slate-950 text-xs font-bold px-3 py-2 rounded-xl shadow-xs transition disabled:opacity-50"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Re-screen Outdated/Previous ({outdatedOrLegacyResumes.length})</span>
            </button>
          )}

          {pendingResumes.length > 0 && (
            <button
              onClick={() => onScreenResumes({ resumeIds: pendingResumes.map((r) => r.id) })}
              disabled={isScreening}
              className="inline-flex items-center space-x-1.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold px-3.5 py-2 rounded-xl shadow-xs transition disabled:opacity-50"
            >
              {isScreening ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Screening...</span>
                </>
              ) : (
                <>
                  <Sparkles className="w-4 h-4" />
                  <span>Screen Pending ({pendingResumes.length})</span>
                </>
              )}
            </button>
          )}

          <button
            onClick={handleDownloadShortlistedZip}
            disabled={isDownloadingZip || shortlistedCount === 0}
            className={`inline-flex items-center space-x-2 text-xs font-bold px-4 py-2 rounded-xl shadow-sm transition ${
              shortlistedCount > 0
                ? 'bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-600 hover:to-amber-700 text-slate-950'
                : 'bg-slate-100 text-slate-400 cursor-not-allowed border border-slate-200'
            }`}
            title={
              shortlistedCount === 0
                ? 'Shortlist candidates below first'
                : 'Download ZIP of all shortlisted CVs and summary CSV'
            }
          >
            {isDownloadingZip ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
            <span>Shortlisted ZIP ({shortlistedCount})</span>
          </button>

          <button
            onClick={() => onScreenResumes({ rescreenAll: true })}
            disabled={isScreening || resumes.length === 0}
            className="text-xs text-slate-600 hover:text-slate-900 hover:bg-slate-100 px-3 py-2 rounded-xl transition border border-slate-200 disabled:opacity-50"
          >
            Re-Screen All
          </button>
        </div>
      </div>

      {/* Live Screening Progress Bar */}
      {isScreening && screeningProgress && (
        <div className="bg-gradient-to-r from-emerald-950 via-slate-900 to-teal-950 text-white rounded-2xl p-5 shadow-lg border border-emerald-800/60">
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center space-x-2">
              <Loader2 className="w-4 h-4 text-emerald-400 animate-spin" />
              <span className="font-bold text-sm text-emerald-300">
                Evaluating Evidence with Gemini &amp; Computing Deterministic Scores
              </span>
            </div>
            <span className="text-xs font-mono font-bold text-emerald-300 bg-emerald-900/50 px-2.5 py-0.5 rounded-full border border-emerald-700/60">
              {screeningProgress.screened} of {screeningProgress.total} processed
            </span>
          </div>

          <div className="w-full bg-slate-800 rounded-full h-3 overflow-hidden border border-slate-700/80 p-0.5">
            <div
              className="bg-gradient-to-r from-emerald-500 to-teal-400 h-full rounded-full transition-all duration-300 ease-out"
              style={{
                width: `${Math.max(
                  5,
                  Math.round((screeningProgress.screened / Math.max(1, screeningProgress.total)) * 100)
                )}%`,
              }}
            />
          </div>

          <div className="flex flex-wrap items-center justify-between text-xs text-slate-300 mt-2">
            <span>
              {screeningProgress.candidateName
                ? `Evaluating: ${screeningProgress.candidateName}`
                : 'Processing...'}
            </span>
            <span>
              Succeeded: <strong className="text-emerald-400">{screeningProgress.succeeded ?? 0}</strong>
              {(screeningProgress.failed ?? 0) > 0 && (
                <>
                  {' '}• Failed: <strong className="text-rose-400">{screeningProgress.failed}</strong>
                </>
              )}
            </span>
          </div>
        </div>
      )}

      {/* Quota / Rate-Limit Pause Banner */}
      {quotaPause && (
        <div
          className={`rounded-2xl border-2 p-4 sm:p-5 text-xs space-y-2 ${
            quotaPause.quotaScope === 'daily_or_zero'
              ? 'bg-rose-50 border-rose-300 text-rose-950'
              : 'bg-amber-50 border-amber-300 text-amber-950'
          }`}
        >
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-start space-x-2.5">
              <AlertTriangle
                className={`w-4 h-4 shrink-0 mt-0.5 ${
                  quotaPause.quotaScope === 'daily_or_zero' ? 'text-rose-600' : 'text-amber-600'
                }`}
              />
              <div className="space-y-1">
                <h4 className="font-bold text-sm">
                  {quotaPause.quotaScope === 'daily_or_zero'
                    ? 'Screening Stopped — Daily Quota Exhausted or Zero Allocation'
                    : quotaPause.quotaScope === 'temporary'
                    ? 'Screening Paused — Temporary Gemini Rate Limit (429)'
                    : 'Screening Paused — Gemini Quota Limit (429)'}
                </h4>
                <p className="leading-relaxed">{quotaPause.reason}</p>
                {quotaPause.resumeAt && quotaPause.quotaScope !== 'daily_or_zero' && (
                  <p className="font-semibold">
                    Suggested earliest resume time:{' '}
                    {new Date(quotaPause.resumeAt).toLocaleTimeString()}
                    {quotaPause.retryAfterSeconds ? ` (~${quotaPause.retryAfterSeconds}s)` : ''}
                  </p>
                )}
                <p className="text-[11px] opacity-85">
                  Completed scores and shortlists remain intact. Untouched candidates stay pending and were never given fallback or zero scores.
                </p>
              </div>
            </div>
            {onDismissQuotaPause && (
              <button
                type="button"
                onClick={onDismissQuotaPause}
                className="text-xs font-semibold px-2.5 py-1 rounded-lg bg-white border border-slate-300 text-slate-700 hover:bg-slate-50 shrink-0"
              >
                Dismiss
              </button>
            )}
          </div>
        </div>
      )}

      {downloadError && (
        <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-800 flex items-center justify-between">
          <span>{downloadError}</span>
          <button
            type="button"
            onClick={() => setDownloadError(null)}
            className="text-rose-600 font-semibold ml-3"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Filter & Score Bucket Controls */}
      <div className="bg-white rounded-2xl p-4 sm:p-5 border border-slate-200 shadow-xs space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-3 items-end">
          {/* Search */}
          <div className="relative lg:col-span-3">
            <label className="block text-xs font-semibold text-slate-700 mb-1">Search</label>
            <div className="relative">
              <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Candidate, skill, city..."
                className="w-full pl-9 pr-3 py-2 text-xs border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </div>

          {/* Score Bucket Filter */}
          <div className="lg:col-span-4">
            <div className="flex items-center justify-between text-xs font-semibold text-slate-700 mb-1">
              <span>Score Bucket:</span>
              <span className="font-bold text-indigo-600">{activeBucket.headerLabel}</span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {SCORE_BUCKETS.map((bucket) => {
                const count = basePoolForBuckets.filter((r) =>
                  bucket.matches(r.match_score as number)
                ).length;
                const isSelected = scoreBucket === bucket.id;
                return (
                  <button
                    key={bucket.id}
                    onClick={() => setScoreBucket(bucket.id)}
                    className={`inline-flex items-center space-x-1 text-[11px] px-2.5 py-1.5 rounded-lg font-medium transition ${
                      isSelected
                        ? 'bg-indigo-600 text-white shadow-xs'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                    }`}
                  >
                    <span>{bucket.label}</span>
                    <span
                      className={`text-[10px] px-1.5 py-0.5 rounded font-bold leading-none ${
                        isSelected ? 'bg-indigo-500/80 text-white' : 'bg-white/80 text-slate-500'
                      }`}
                    >
                      {count}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Mandatory Eligibility Filter */}
          <div className="lg:col-span-3">
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Mandatory Eligibility
            </label>
            <select
              value={eligibilityFilter}
              onChange={(e) => setEligibilityFilter(e.target.value as EligibilityFilter)}
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-xl bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="all">All Eligibility States</option>
              <option value="Meets mandatory criteria">Meets mandatory criteria</option>
              <option value="Mandatory criterion unmet">Mandatory criterion unmet</option>
              <option value="Needs verification">Needs verification</option>
              <option value="No mandatory criteria">No mandatory criteria</option>
            </select>
          </div>

          {/* Sort By */}
          <div className="lg:col-span-2">
            <label className="block text-xs font-semibold text-slate-700 mb-1 flex items-center">
              <ArrowUpDown className="w-3.5 h-3.5 mr-1 text-slate-400" />
              Sort By
            </label>
            <select
              value={sortOrder}
              onChange={(e) => setSortOrder(e.target.value as any)}
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-xl bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="score_desc">Score (Highest First)</option>
              <option value="score_asc">Score (Lowest First)</option>
              <option value="name">Candidate Name (A - Z)</option>
            </select>
          </div>
        </div>

        {/* Shortlist quick toggle */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-slate-100 text-xs">
          <div className="flex items-center space-x-2">
            <button
              onClick={() => setShortlistFilter('all')}
              className={`px-3 py-1 rounded-lg font-semibold transition ${
                shortlistFilter === 'all'
                  ? 'bg-slate-900 text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              All Current ({currentResumes.length})
            </button>
            <button
              onClick={() => setShortlistFilter('shortlisted')}
              className={`inline-flex items-center space-x-1 px-3 py-1 rounded-lg font-semibold transition ${
                shortlistFilter === 'shortlisted'
                  ? 'bg-amber-400 text-slate-950'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              <Star className="w-3 h-3 fill-current" />
              <span>Shortlisted ({currentResumes.filter((r) => r.is_shortlisted).length})</span>
            </button>
          </div>

          <span className="text-[11px] text-slate-500">
            Evidence-backed scores reflect candidate-reported resume content; shortlist decisions remain with the recruiter.
          </span>
        </div>
      </div>

      {/* SECTION A: CURRENT RANKED CANDIDATES */}
      {filteredCurrentResumes.length === 0 ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center max-w-xl mx-auto">
          <div className="w-12 h-12 bg-slate-100 text-slate-400 rounded-xl flex items-center justify-center mx-auto mb-3">
            <Filter className="w-6 h-6" />
          </div>
          <h3 className="text-sm font-bold text-slate-800">
            {currentResumes.length === 0
              ? 'No Current Ranked Assessments Yet'
              : 'No Current Candidates Match Active Filters'}
          </h3>
          <p className="text-xs text-slate-500 mt-1 mb-4">
            {currentResumes.length === 0
              ? outdatedOrLegacyResumes.length > 0 || failedResumes.length > 0
                ? 'Existing outdated, previous, or failed candidates are listed below and excluded from current rankings until re-screened.'
                : 'Upload or paste resumes and click Screen to generate evidence-backed match scores.'
              : 'Try resetting your score bucket, eligibility filter, or search query.'}
          </p>
          {currentResumes.length === 0 ? (
            <button
              onClick={onNavigateToIntake}
              className="text-xs bg-indigo-600 text-white font-semibold px-4 py-2 rounded-lg hover:bg-indigo-700"
            >
              Go to Resume Intake
            </button>
          ) : (
            <button
              onClick={() => {
                setSearchTerm('');
                setScoreBucket('all');
                setShortlistFilter('all');
                setEligibilityFilter('all');
              }}
              className="text-xs text-indigo-600 font-semibold hover:underline"
            >
              Reset all filters
            </button>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          {filteredCurrentResumes.map((resume) => {
            const score = resume.match_score as number;
            const isTopTier = score >= 80;
            const isGood = score >= 65 && score < 80;
            const isModerate = score >= 45 && score < 65;

            const scoreBg = isTopTier
              ? 'bg-emerald-50 text-emerald-700 border-emerald-300'
              : isGood
              ? 'bg-teal-50 text-teal-700 border-teal-300'
              : isModerate
              ? 'bg-amber-50 text-amber-700 border-amber-300'
              : 'bg-rose-50 text-rose-700 border-rose-300';

            return (
              <div
                key={resume.id}
                className={`bg-white rounded-2xl border transition shadow-xs hover:shadow-md overflow-hidden ${
                  resume.is_shortlisted
                    ? 'border-amber-300 ring-1 ring-amber-300/60 bg-amber-50/15'
                    : resume.mandatory_eligibility === 'Mandatory criterion unmet'
                    ? 'border-rose-200'
                    : 'border-slate-200'
                }`}
              >
                <div className="p-5 sm:p-6 flex flex-col md:flex-row md:items-start justify-between gap-5">
                  {/* Left: Score + Candidate Info */}
                  <div className="flex items-start space-x-4 min-w-0 flex-1">
                    {/* Score Badge (preserves genuine 0 cleanly!) */}
                    <div className="flex flex-col items-center shrink-0">
                      <div
                        className={`w-16 h-16 rounded-2xl flex flex-col items-center justify-center border-2 font-extrabold shadow-xs ${scoreBg}`}
                      >
                        <span className="text-xl leading-none">{score}</span>
                        <span className="text-[9px] uppercase font-bold tracking-wider mt-0.5">
                          / 100
                        </span>
                      </div>
                      {resume.is_provisional && (resume.unconfirmed_points || 0) > 0 && (
                        <span
                          className="mt-1.5 text-[10px] font-bold bg-amber-100 text-amber-900 border border-amber-300 px-1.5 py-0.5 rounded text-center leading-tight"
                          title={`Provisional score: ${resume.unconfirmed_points} point(s) unconfirmed due to missing or ambiguous information`}
                        >
                          Provisional
                          <br />+{resume.unconfirmed_points} unconf.
                        </span>
                      )}
                    </div>

                    <div className="min-w-0 flex-1">
                      {/* Top row: Name + Fit Label + Mandatory Eligibility (ALWAYS separate!) */}
                      <div className="flex flex-wrap items-center gap-2">
                        <h3
                          onClick={() => onInspectResume(resume)}
                          className="font-bold text-base sm:text-lg text-slate-900 hover:text-indigo-600 cursor-pointer transition truncate"
                        >
                          {resume.candidate_name}
                        </h3>

                        {resume.recommendation && (
                          <span
                            className={`text-[11px] font-extrabold px-2.5 py-0.5 rounded-full ${
                              isTopTier
                                ? 'bg-emerald-100 text-emerald-800'
                                : isGood
                                ? 'bg-teal-100 text-teal-800'
                                : isModerate
                                ? 'bg-amber-100 text-amber-800'
                                : 'bg-rose-100 text-rose-800'
                            }`}
                          >
                            {resume.recommendation}
                          </span>
                        )}

                        {/* Separate Mandatory Eligibility Pill */}
                        {renderEligibilityBadge(resume.mandatory_eligibility)}

                        {resume.is_shortlisted && (
                          <span className="inline-flex items-center text-[10px] font-bold bg-amber-300 text-slate-950 px-2 py-0.5 rounded-full">
                            <Star className="w-3 h-3 mr-1 fill-current" />
                            Shortlisted
                          </span>
                        )}
                      </div>

                      {/* Location, Credentials, Extraction Status Row */}
                      <div className="flex flex-wrap items-center gap-2 mt-2 text-xs text-slate-500">
                        {renderLocationBadge(resume.location_status, resume.detected_city, job)}

                        {resume.willingness_to_relocate && (
                          <span className="text-[11px] bg-indigo-50 text-indigo-700 border border-indigo-100 px-2 py-0.5 rounded-md font-medium">
                            Relocation: {resume.willingness_to_relocate}
                          </span>
                        )}

                        {resume.qualifications_detected && (
                          <span className="text-[11px] bg-slate-100 text-slate-700 px-2 py-0.5 rounded font-medium">
                            {resume.qualifications_detected}
                          </span>
                        )}

                        {resume.experience_detected && (
                          <span className="text-[11px] bg-slate-100 text-slate-700 px-2 py-0.5 rounded font-medium">
                            {resume.experience_detected}
                          </span>
                        )}

                        {resume.extraction_status === 'ocr_applied' && (
                          <span className="inline-flex items-center text-[10px] font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200 px-1.5 py-0.5 rounded">
                            <ScanText className="w-3 h-3 mr-0.5" /> OCR
                          </span>
                        )}
                        {(resume.extraction_status === 'incomplete' ||
                          resume.extraction_status === 'partial_ocr') && (
                          <span className="inline-flex items-center text-[10px] font-semibold bg-amber-50 text-amber-900 border border-amber-300 px-1.5 py-0.5 rounded">
                            <AlertTriangle className="w-3 h-3 mr-0.5" /> Incomplete Extraction
                          </span>
                        )}

                        <span className="text-[11px] text-slate-400">
                          Status: Current (v{resume.criteria_version || job.criteria_version || 1})
                        </span>
                      </div>

                      {/* Compact Category Mini-Breakdown */}
                      {resume.assessment_json?.categories && (
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mt-3 text-[11px]">
                          {[
                            resume.assessment_json.categories.skills,
                            resume.assessment_json.categories.responsibilitiesExperience,
                            resume.assessment_json.categories.qualifications,
                            resume.assessment_json.categories.location,
                          ].map((cat) => (
                            <div
                              key={cat.key}
                              className={`px-2.5 py-1.5 rounded-lg border ${
                                cat.active
                                  ? 'bg-slate-50 border-slate-200 text-slate-700'
                                  : 'bg-slate-50/40 border-slate-100 text-slate-400'
                              }`}
                            >
                              <span className="block text-[10px] truncate">{cat.label}</span>
                              {cat.active ? (
                                <span className="font-bold text-slate-900">
                                  {cat.pointsEarned} / {cat.effectiveWeight}
                                  {cat.unconfirmedPoints > 0 && (
                                    <span className="text-amber-700 font-semibold ml-1">
                                      (+{cat.unconfirmedPoints}?)
                                    </span>
                                  )}
                                </span>
                              ) : (
                                <span className="italic text-[10px]">Inactive</span>
                              )}
                            </div>
                          ))}
                        </div>
                      )}

                      {/* Summary */}
                      {resume.summary && (
                        <p className="mt-3 text-xs sm:text-sm text-slate-700 leading-relaxed bg-slate-50/70 p-3 rounded-xl border border-slate-200/60">
                          {resume.summary}
                        </p>
                      )}

                      {/* Matching vs Gaps */}
                      <div className="mt-3 space-y-1.5">
                        {resume.matching_skills && resume.matching_skills.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-[11px] font-bold text-emerald-800 flex items-center mr-1">
                              <CheckCircle2 className="w-3.5 h-3.5 mr-1 text-emerald-600" />
                              Matched:
                            </span>
                            {resume.matching_skills.slice(0, 8).map((skill, i) => (
                              <span
                                key={i}
                                className="text-[11px] bg-emerald-50 text-emerald-800 border border-emerald-200 px-2 py-0.5 rounded-md font-medium"
                              >
                                {skill}
                              </span>
                            ))}
                          </div>
                        )}

                        {resume.missing_skills && resume.missing_skills.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-[11px] font-bold text-rose-800 flex items-center mr-1">
                              <AlertTriangle className="w-3.5 h-3.5 mr-1 text-rose-600" />
                              Gaps / Unverified:
                            </span>
                            {resume.missing_skills.slice(0, 8).map((gap, i) => (
                              <span
                                key={i}
                                className="text-[11px] bg-rose-50 text-rose-800 border border-rose-200 px-2 py-0.5 rounded-md font-medium"
                              >
                                {gap}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Right Column: Actions */}
                  <div className="flex md:flex-col items-center md:items-end justify-between md:justify-start gap-2 pt-3 md:pt-0 border-t md:border-t-0 border-slate-100 shrink-0">
                    <button
                      onClick={() => onToggleShortlist(resume.id, resume.is_shortlisted)}
                      className={`inline-flex items-center space-x-2 px-3.5 py-2 rounded-xl text-xs font-bold transition shadow-xs ${
                        resume.is_shortlisted
                          ? 'bg-amber-400 text-slate-950 hover:bg-amber-300'
                          : 'bg-slate-100 text-slate-700 hover:bg-slate-200 border border-slate-200'
                      }`}
                    >
                      <Star className={`w-4 h-4 ${resume.is_shortlisted ? 'fill-current' : ''}`} />
                      <span>{resume.is_shortlisted ? 'Shortlisted' : 'Shortlist'}</span>
                    </button>

                    <button
                      onClick={() => onInspectResume(resume)}
                      className="inline-flex items-center space-x-1.5 text-xs text-indigo-600 hover:text-indigo-800 font-semibold px-3 py-1.5 rounded-lg hover:bg-indigo-50 transition"
                    >
                      <Eye className="w-3.5 h-3.5" />
                      <span>Evidence Breakdown</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => handleDownloadSingleResume(resume)}
                      disabled={downloadingResumeId === resume.id}
                      className="inline-flex items-center space-x-1 text-xs text-slate-500 hover:text-slate-800 px-3 py-1.5 rounded-lg hover:bg-slate-100 transition disabled:opacity-50"
                    >
                      {downloadingResumeId === resume.id ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <Download className="w-3.5 h-3.5" />
                      )}
                      <span>CV File</span>
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* SECTION B: EXCLUDED FROM CURRENT RANKINGS (INCOMPLETE / FAILED / OUTDATED / LEGACY) */}
      {(incompleteResumes.length > 0 || failedResumes.length > 0 || outdatedOrLegacyResumes.length > 0) && (
        <div className="bg-slate-50 rounded-2xl border border-slate-300 p-5 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-slate-900 flex items-center">
                <Clock className="w-4 h-4 mr-1.5 text-amber-600" />
                Excluded from Current Rankings (
                {incompleteResumes.length + failedResumes.length + outdatedOrLegacyResumes.length})
              </h3>
              <p className="text-xs text-slate-600 mt-0.5">
                Incomplete-extraction, failed, outdated, and previous-version candidates are kept accessible here but excluded from current rankings and dashboard Top Score until resolved and screened.
              </p>
            </div>
          </div>

          <div className="space-y-3">
            {/* Incomplete Document Extraction Resumes */}
            {incompleteResumes.map((resume) => (
              <div
                key={resume.id}
                className="bg-white rounded-xl border border-amber-300 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div className="flex items-start space-x-3.5 min-w-0">
                  <div className="w-14 h-14 rounded-xl bg-amber-50 border-2 border-dashed border-amber-400 flex flex-col items-center justify-center shrink-0 text-amber-800">
                    <ScanText className="w-4 h-4" />
                    <span className="text-[9px] uppercase font-bold mt-0.5">Missing Pg</span>
                  </div>

                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h4
                        onClick={() => onInspectResume(resume)}
                        className="font-bold text-sm text-slate-900 hover:text-indigo-600 cursor-pointer"
                      >
                        {resume.candidate_name}
                      </h4>
                      <span className="inline-flex items-center text-[10px] font-bold bg-amber-100 text-amber-900 border border-amber-300 px-2 py-0.5 rounded-full">
                        Incomplete Extraction
                        {resume.missing_pages && resume.missing_pages.length > 0
                          ? ` — Page(s) ${resume.missing_pages.join(', ')}`
                          : ''}
                      </span>
                    </div>
                    <p className="text-xs text-amber-900 mt-1.5 leading-relaxed">
                      {resume.screening_notes ||
                        (resume.extraction_warnings && resume.extraction_warnings.join(' ')) ||
                        'One or more pages lacked readable text. Retry OCR or supply replacement text before ranking.'}
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2 shrink-0 self-end sm:self-center">
                  {onRetryOcr && resume.source_type === 'file' && (
                    <button
                      type="button"
                      onClick={() => handleRetryOcrClick(resume.id)}
                      disabled={retryingOcrId === resume.id || isScreening}
                      className="inline-flex items-center space-x-1.5 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold px-3 py-2 rounded-lg transition disabled:opacity-50"
                    >
                      {retryingOcrId === resume.id ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <ScanText className="w-3.5 h-3.5" />
                      )}
                      <span>Retry OCR</span>
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => onInspectResume(resume)}
                    className="text-xs font-semibold text-amber-900 bg-amber-50 hover:bg-amber-100 px-3 py-2 rounded-lg border border-amber-300"
                  >
                    Replace Text / Inspect
                  </button>
                </div>
              </div>
            ))}

            {/* Failed / Unscored Resumes */}
            {failedResumes.map((resume) => (
              <div
                key={resume.id}
                className="bg-white rounded-xl border border-rose-300 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div className="flex items-start space-x-3.5 min-w-0">
                  <div className="w-14 h-14 rounded-xl bg-rose-50 border-2 border-dashed border-rose-300 flex flex-col items-center justify-center shrink-0 text-rose-700">
                    <span className="text-lg font-extrabold leading-none">—</span>
                    <span className="text-[9px] uppercase font-bold mt-0.5">Unscored</span>
                  </div>

                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h4
                        onClick={() => onInspectResume(resume)}
                        className="font-bold text-sm text-slate-900 hover:text-indigo-600 cursor-pointer"
                      >
                        {resume.candidate_name}
                      </h4>
                      <span className="inline-flex items-center text-[10px] font-bold bg-rose-100 text-rose-800 border border-rose-200 px-2 py-0.5 rounded-full">
                        <AlertCircle className="w-3 h-3 mr-1" />
                        Screening Failed — Unscored
                      </span>
                      {resume.is_shortlisted && (
                        <span className="text-[10px] font-bold bg-amber-200 text-slate-900 px-2 py-0.5 rounded-full">
                          Shortlisted
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-rose-800 mt-1.5 leading-relaxed">
                      {resume.screening_notes ||
                        'Gemini screening did not complete. No fallback score was substituted.'}
                    </p>
                  </div>
                </div>

                <div className="flex items-center space-x-2 shrink-0 self-end sm:self-center">
                  <button
                    type="button"
                    onClick={() => onScreenResumes({ resumeIds: [resume.id] })}
                    disabled={isScreening}
                    className="inline-flex items-center space-x-1.5 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold px-3.5 py-2 rounded-lg transition disabled:opacity-50"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    <span>Retry</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onInspectResume(resume)}
                    className="text-xs font-semibold text-slate-600 hover:text-slate-900 px-2.5 py-2 rounded-lg border border-slate-200 hover:bg-slate-50"
                  >
                    Inspect
                  </button>
                </div>
              </div>
            ))}

            {/* Outdated & Previous/Legacy Assessments */}
            {outdatedOrLegacyResumes.map((resume) => (
              <div
                key={resume.id}
                className="bg-white rounded-xl border border-amber-300 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div className="flex items-start space-x-3.5 min-w-0">
                  <div className="w-14 h-14 rounded-xl bg-amber-50 border border-amber-300 flex flex-col items-center justify-center shrink-0 text-amber-800">
                    <span className="text-base font-bold leading-none">
                      {resume.match_score !== null && resume.match_score !== undefined
                        ? resume.match_score
                        : '—'}
                    </span>
                    <span className="text-[9px] uppercase font-bold mt-0.5">
                      {resume.assessment_status === 'legacy' ? 'Prior' : 'Stale'}
                    </span>
                  </div>

                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h4
                        onClick={() => onInspectResume(resume)}
                        className="font-bold text-sm text-slate-900 hover:text-indigo-600 cursor-pointer"
                      >
                        {resume.candidate_name}
                      </h4>
                      <span className="inline-flex items-center text-[10px] font-bold bg-amber-100 text-amber-900 border border-amber-300 px-2 py-0.5 rounded-full">
                        {resume.assessment_status === 'legacy'
                          ? 'Previous Assessment (Pre-upgrade)'
                          : 'Outdated — Job Criteria Changed'}
                      </span>
                      {resume.is_shortlisted && (
                        <span className="text-[10px] font-bold bg-amber-300 text-slate-950 px-2 py-0.5 rounded-full">
                          Shortlisted
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-600 mt-1">
                      {resume.assessment_status === 'legacy'
                        ? 'Recorded under an earlier scoring engine. Re-screen with Gemini to obtain evidence-backed scoring.'
                        : `Scored against Criteria v${resume.criteria_version || 1}. Re-screen to evaluate against current Criteria v${job.criteria_version || 1}.`}
                    </p>
                  </div>
                </div>

                <div className="flex items-center space-x-2 shrink-0 self-end sm:self-center">
                  <button
                    type="button"
                    onClick={() => onScreenResumes({ resumeIds: [resume.id] })}
                    disabled={isScreening}
                    className="inline-flex items-center space-x-1.5 bg-amber-500 hover:bg-amber-600 text-slate-950 text-xs font-bold px-3.5 py-2 rounded-lg transition disabled:opacity-50"
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>Re-screen</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onInspectResume(resume)}
                    className="text-xs font-semibold text-slate-600 hover:text-slate-900 px-2.5 py-2 rounded-lg border border-slate-200 hover:bg-slate-50"
                  >
                    View Dossier
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
