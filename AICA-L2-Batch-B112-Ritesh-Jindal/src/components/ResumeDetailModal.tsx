import React, { useState, useEffect } from 'react';
import {
  X,
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  Award,
  Download,
  Star,
  FileText,
  Clock,
  MapPin,
  ShieldCheck,
  ShieldAlert,
  HelpCircle,
  RefreshCw,
  Quote,
  Info,
  ScanText,
  Loader2,
  History,
  Save,
} from 'lucide-react';
import {
  Resume,
  JobPosting,
  CriterionEvidenceResult,
  QualificationEvidenceResult,
  EvidenceMatchLevel,
  QualificationOutcome,
} from '../types';
import { api } from '../services/api';

interface ResumeDetailModalProps {
  resume: Resume | null;
  job: JobPosting;
  onClose: () => void;
  onToggleShortlist: (resumeId: string, current: boolean) => Promise<void>;
  onRetryResume?: (resumeId: string) => Promise<void>;
  onRetryOcr?: (resumeId: string) => Promise<void>;
  onReplaceText?: (resumeId: string, text: string) => Promise<void>;
  isScreening?: boolean;
}

function matchLevelStyle(level: EvidenceMatchLevel): { label: string; className: string } {
  switch (level) {
    case 'demonstrated':
      return {
        label: 'Demonstrated (100%)',
        className: 'bg-emerald-100 text-emerald-800 border-emerald-200',
      };
    case 'partial':
      return {
        label: 'Partial / Transferable (60%)',
        className: 'bg-teal-100 text-teal-800 border-teal-200',
      };
    case 'bare_mention':
      return {
        label: 'Bare Mention (25%)',
        className: 'bg-amber-100 text-amber-900 border-amber-200',
      };
    case 'needs_verification':
      return {
        label: 'Needs Verification',
        className: 'bg-amber-50 text-amber-900 border-amber-300',
      };
    default:
      return {
        label: 'No Evidence (0%)',
        className: 'bg-rose-50 text-rose-800 border-rose-200',
      };
  }
}

function qualOutcomeStyle(outcome: QualificationOutcome): { label: string; className: string } {
  switch (outcome) {
    case 'met':
      return { label: 'Met', className: 'bg-emerald-100 text-emerald-800 border-emerald-200' };
    case 'partial':
      return { label: 'Partial', className: 'bg-teal-100 text-teal-800 border-teal-200' };
    case 'needs_verification':
      return {
        label: 'Needs Verification',
        className: 'bg-amber-100 text-amber-900 border-amber-300',
      };
    default:
      return { label: 'Unmet', className: 'bg-rose-100 text-rose-800 border-rose-200' };
  }
}

function CriterionRow({ item }: { item: CriterionEvidenceResult }) {
  const badge = matchLevelStyle(item.matchLevel);
  return (
    <div className="p-3 rounded-xl bg-white border border-slate-200 space-y-1.5 text-xs">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5 min-w-0">
          <span className="font-bold text-slate-900">{item.label}</span>
          <span
            className={`text-[10px] font-bold uppercase px-1.5 py-0.5 rounded ${
              item.priority === 'required'
                ? 'bg-indigo-100 text-indigo-800'
                : 'bg-slate-100 text-slate-600'
            }`}
          >
            {item.priority}
          </span>
          <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${badge.className}`}>
            {badge.label}
          </span>
        </div>
        <span className="font-mono font-bold text-slate-800 shrink-0">
          {item.pointsEarned} / {item.pointsAvailable} pts
          {item.unconfirmedPoints > 0 && (
            <span className="text-amber-700 ml-1">(+{item.unconfirmedPoints}?)</span>
          )}
        </span>
      </div>

      <p className="text-slate-600 leading-relaxed">{item.explanation}</p>

      {item.excerpt && (
        <div className="bg-slate-50 border-l-2 border-indigo-400 pl-2.5 pr-2 py-1.5 rounded-r text-[11px] text-slate-700">
          <div className="flex items-start space-x-1.5">
            <Quote className="w-3 h-3 text-indigo-400 shrink-0 mt-0.5" />
            <span className="italic">&ldquo;{item.excerpt}&rdquo;</span>
          </div>
          {item.locationRef && (
            <span className="block text-[10px] text-slate-400 mt-0.5 pl-4">
              Ref: {item.locationRef}
            </span>
          )}
        </div>
      )}

      {item.verificationNote && (
        <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded px-2 py-1">
          {item.verificationNote}
        </p>
      )}
    </div>
  );
}

function QualificationRow({ item }: { item: QualificationEvidenceResult }) {
  const badge = qualOutcomeStyle(item.outcome);
  return (
    <div className="p-3 rounded-xl bg-white border border-slate-200 space-y-1.5 text-xs">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="font-bold text-slate-900">{item.label}</span>
          <span
            className={`text-[10px] font-bold uppercase px-1.5 py-0.5 rounded ${
              item.requirementType === 'mandatory'
                ? 'bg-rose-100 text-rose-800'
                : 'bg-slate-100 text-slate-600'
            }`}
          >
            {item.requirementType}
          </span>
          <span className="text-[10px] text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded">
            {item.matchMode === 'all_of' ? 'All of' : 'Any one of'}
          </span>
          <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${badge.className}`}>
            {badge.label}
          </span>
        </div>
        <span className="font-mono font-bold text-slate-800 shrink-0">
          {item.pointsEarned} / {item.pointsAvailable} pts
          {item.unconfirmedPoints > 0 && (
            <span className="text-amber-700 ml-1">(+{item.unconfirmedPoints}?)</span>
          )}
        </span>
      </div>

      <p className="text-slate-600 leading-relaxed">{item.explanation}</p>

      {item.detectedCredentials && item.detectedCredentials.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {item.detectedCredentials.map((cred, idx) => (
            <span
              key={idx}
              className="text-[10px] bg-indigo-50 text-indigo-800 border border-indigo-100 px-2 py-0.5 rounded font-medium"
            >
              {cred}
            </span>
          ))}
        </div>
      )}

      {item.excerpt && (
        <div className="bg-slate-50 border-l-2 border-indigo-400 pl-2.5 pr-2 py-1.5 rounded-r text-[11px] text-slate-700">
          <div className="flex items-start space-x-1.5">
            <Quote className="w-3 h-3 text-indigo-400 shrink-0 mt-0.5" />
            <span className="italic">&ldquo;{item.excerpt}&rdquo;</span>
          </div>
          {item.locationRef && (
            <span className="block text-[10px] text-slate-400 mt-0.5 pl-4">
              Ref: {item.locationRef}
            </span>
          )}
        </div>
      )}

      {item.verificationNote && (
        <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded px-2 py-1">
          {item.verificationNote}
        </p>
      )}
    </div>
  );
}

export const ResumeDetailModal: React.FC<ResumeDetailModalProps> = ({
  resume,
  job,
  onClose,
  onToggleShortlist,
  onRetryResume,
  onRetryOcr,
  onReplaceText,
  isScreening,
}) => {
  const [isDownloading, setIsDownloading] = useState(false);
  const [isRetryingOcr, setIsRetryingOcr] = useState(false);
  const [showReplaceEditor, setShowReplaceEditor] = useState(false);
  const [replacementText, setReplacementText] = useState('');
  const [isSavingText, setIsSavingText] = useState(false);
  const [modalActionError, setModalActionError] = useState<string | null>(null);

  useEffect(() => {
    if (resume) {
      setReplacementText(resume.pasted_text || resume.extracted_text || '');
      setShowReplaceEditor(false);
      setModalActionError(null);
    }
  }, [resume?.id]);

  if (!resume) return null;

  const hasScore = resume.match_score !== null && resume.match_score !== undefined;
  const score = hasScore ? (resume.match_score as number) : null;
  const breakdown = resume.assessment_json || null;
  const isFailed = resume.assessment_status === 'failed' || resume.status === 'error';
  const isIncomplete =
    resume.assessment_status === 'incomplete' ||
    (resume.missing_pages && resume.missing_pages.length > 0 && !resume.pasted_text?.trim());
  const isOutdatedOrLegacy =
    resume.assessment_status === 'outdated' || resume.assessment_status === 'legacy';

  const handleDownloadCv = async () => {
    try {
      setIsDownloading(true);
      setModalActionError(null);
      await api.downloadResumeFile(resume.id, resume.file_name || `${resume.candidate_name}.pdf`);
    } catch (err: any) {
      setModalActionError(err?.message || 'Failed to download CV file.');
    } finally {
      setIsDownloading(false);
    }
  };

  const handleRetryOcr = async () => {
    if (!onRetryOcr) return;
    try {
      setIsRetryingOcr(true);
      setModalActionError(null);
      await onRetryOcr(resume.id);
    } catch (err: any) {
      setModalActionError(err?.message || 'OCR retry failed.');
    } finally {
      setIsRetryingOcr(false);
    }
  };

  const handleSaveReplacementText = async () => {
    if (!onReplaceText || !replacementText.trim()) return;
    try {
      setIsSavingText(true);
      setModalActionError(null);
      await onReplaceText(resume.id, replacementText.trim());
      setShowReplaceEditor(false);
    } catch (err: any) {
      setModalActionError(err?.message || 'Failed to save replacement text.');
    } finally {
      setIsSavingText(false);
    }
  };

  const scoreBoxClass =
    score === null
      ? 'bg-rose-500/20 text-rose-200 border-rose-500/40'
      : score >= 80
      ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
      : score >= 65
      ? 'bg-teal-500/20 text-teal-300 border-teal-500/40'
      : score >= 45
      ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
      : 'bg-rose-500/20 text-rose-300 border-rose-500/40';

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-5 bg-slate-950/75 backdrop-blur-xs overflow-y-auto">
      <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-6xl my-auto overflow-hidden flex flex-col max-h-[94vh]">
        {/* Top Header */}
        <div className="px-6 py-4 bg-slate-900 text-white flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div className="flex items-center space-x-3.5 min-w-0">
            <div
              className={`w-14 h-14 rounded-xl flex flex-col items-center justify-center font-extrabold border shrink-0 ${scoreBoxClass}`}
            >
              <span className="text-lg leading-none">{score !== null ? score : '—'}</span>
              <span className="text-[9px] uppercase font-bold mt-0.5">
                {score !== null ? '/ 100' : 'Unscored'}
              </span>
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-bold text-white truncate">{resume.candidate_name}</h2>
                {resume.is_shortlisted && (
                  <span className="text-[11px] font-bold bg-amber-400 text-slate-950 px-2 py-0.5 rounded-full">
                    Shortlisted
                  </span>
                )}
                {resume.is_provisional && (resume.unconfirmed_points || 0) > 0 && (
                  <span className="text-[11px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40 px-2 py-0.5 rounded-full">
                    Provisional (+{resume.unconfirmed_points} pts unconfirmed)
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-400 truncate">
                Position: {job.title}
                {breakdown?.modelUsed ? ` • Model: ${breakdown.modelUsed}` : ''}
                {resume.criteria_version ? ` • Criteria v${resume.criteria_version}` : ''}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {(isFailed || isOutdatedOrLegacy) && onRetryResume && (
              <button
                type="button"
                disabled={isScreening}
                onClick={() => onRetryResume(resume.id)}
                className="inline-flex items-center space-x-1.5 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold px-3 py-1.5 rounded-lg transition disabled:opacity-50"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>{isFailed ? 'Retry Screening' : 'Re-screen Now'}</span>
              </button>
            )}

            <button
              onClick={() => onToggleShortlist(resume.id, resume.is_shortlisted)}
              className={`inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                resume.is_shortlisted
                  ? 'bg-amber-400 text-slate-950 hover:bg-amber-300'
                  : 'bg-slate-800 text-slate-200 hover:text-white hover:bg-slate-700'
              }`}
            >
              <Star className="w-3.5 h-3.5 fill-current" />
              <span>{resume.is_shortlisted ? 'Shortlisted' : 'Shortlist'}</span>
            </button>

            <button
              type="button"
              onClick={handleDownloadCv}
              disabled={isDownloading}
              className="inline-flex items-center space-x-1.5 bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold px-3 py-1.5 rounded-lg transition disabled:opacity-50"
            >
              {isDownloading ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Download className="w-3.5 h-3.5" />
              )}
              <span>Download CV</span>
            </button>

            <button
              onClick={onClose}
              className="p-1.5 text-slate-400 hover:text-white hover:bg-slate-800 rounded-lg transition"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Split Content */}
        <div className="grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-slate-200 overflow-y-auto flex-1">
          {/* Left 7 cols: Explainable Score & Evidence Breakdown */}
          <div className="lg:col-span-7 p-6 space-y-5 overflow-y-auto">
            {/* Failure / Outdated / Legacy Status Banners */}
            {isFailed && (
              <div className="p-4 bg-rose-50 border border-rose-300 rounded-xl text-rose-900 text-xs space-y-1">
                <div className="flex items-center space-x-2 font-bold">
                  <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                  <span>Screening Failed — Candidate Left Unscored</span>
                </div>
                <p className="text-rose-800 leading-relaxed">
                  {resume.screening_notes ||
                    'Gemini screening failed to return a valid structured evidence assessment. No fallback or placeholder score was generated.'}
                </p>
              </div>
            )}

            {isOutdatedOrLegacy && (
              <div className="p-3.5 bg-amber-50 border border-amber-300 rounded-xl text-amber-950 text-xs flex items-start space-x-2">
                <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                <div>
                  <strong className="block">
                    {resume.assessment_status === 'legacy'
                      ? 'Previous Assessment (Pre-upgrade)'
                      : 'Outdated Assessment — Job Criteria Updated'}
                  </strong>
                  <span>
                    This candidate is excluded from current rankings until re-screened against the confirmed Criteria v{job.criteria_version || 1}.
                  </span>
                </div>
              </div>
            )}

            {modalActionError && (
              <div className="p-3 bg-rose-50 border border-rose-300 rounded-xl text-rose-800 text-xs flex items-center space-x-2">
                <AlertCircle className="w-4 h-4 shrink-0 text-rose-600" />
                <span>{modalActionError}</span>
              </div>
            )}

            {/* Incomplete Extraction Resolution Panel */}
            {isIncomplete && (
              <div className="p-4 bg-amber-50 border-2 border-amber-300 rounded-xl text-amber-950 text-xs space-y-2.5">
                <div className="flex items-start space-x-2">
                  <ScanText className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                  <div>
                    <strong className="block text-sm">
                      Incomplete Document Extraction
                      {resume.missing_pages && resume.missing_pages.length > 0
                        ? ` — Missing Page(s) ${resume.missing_pages.join(', ')}`
                        : ''}
                    </strong>
                    <p className="mt-0.5 leading-relaxed">
                      This candidate is kept out of definitive current rankings until unreadable pages are recovered via OCR or complete replacement text is supplied.
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  {onRetryOcr && resume.source_type === 'file' && (
                    <button
                      type="button"
                      onClick={handleRetryOcr}
                      disabled={isRetryingOcr || isScreening}
                      className="inline-flex items-center space-x-1.5 bg-indigo-600 hover:bg-indigo-700 text-white font-bold px-3 py-1.5 rounded-lg disabled:opacity-50"
                    >
                      {isRetryingOcr ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <ScanText className="w-3.5 h-3.5" />
                      )}
                      <span>Retry OCR</span>
                    </button>
                  )}
                  {onReplaceText && (
                    <button
                      type="button"
                      onClick={() => setShowReplaceEditor((v) => !v)}
                      className="inline-flex items-center space-x-1.5 bg-white hover:bg-amber-100 text-amber-950 font-semibold px-3 py-1.5 rounded-lg border border-amber-400"
                    >
                      <FileText className="w-3.5 h-3.5" />
                      <span>{showReplaceEditor ? 'Cancel Replace Text' : 'Supply Replacement Text'}</span>
                    </button>
                  )}
                </div>
                {showReplaceEditor && (
                  <div className="space-y-2 pt-2 border-t border-amber-200">
                    <textarea
                      rows={8}
                      value={replacementText}
                      onChange={(e) => setReplacementText(e.target.value)}
                      placeholder="Paste the complete résumé text here..."
                      className="w-full p-2.5 bg-white border border-amber-300 rounded-lg font-mono text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                    <div className="flex justify-end">
                      <button
                        type="button"
                        onClick={handleSaveReplacementText}
                        disabled={isSavingText || !replacementText.trim()}
                        className="inline-flex items-center space-x-1.5 bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-3.5 py-1.5 rounded-lg disabled:opacity-50"
                      >
                        {isSavingText ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        ) : (
                          <Save className="w-3.5 h-3.5" />
                        )}
                        <span>Save Replacement Text</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Extraction warnings */}
            {resume.extraction_warnings && resume.extraction_warnings.length > 0 && (
              <div className="p-3 bg-indigo-50 border border-indigo-200 rounded-xl text-indigo-950 text-xs flex items-start space-x-2">
                <ScanText className="w-4 h-4 text-indigo-600 shrink-0 mt-0.5" />
                <div>
                  <strong className="block">Document Extraction Note ({resume.extraction_status})</strong>
                  <p>{resume.extraction_warnings.join(' ')}</p>
                </div>
              </div>
            )}

            {/* Mandatory Eligibility Banner (Always clearly separate from numerical score) */}
            {resume.mandatory_eligibility && (
              <div
                className={`p-3.5 rounded-xl border flex items-center justify-between gap-2 text-xs ${
                  resume.mandatory_eligibility === 'Meets mandatory criteria'
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                    : resume.mandatory_eligibility === 'Mandatory criterion unmet'
                    ? 'bg-rose-50 border-rose-300 text-rose-900'
                    : resume.mandatory_eligibility === 'Needs verification'
                    ? 'bg-amber-50 border-amber-300 text-amber-950'
                    : 'bg-slate-50 border-slate-200 text-slate-700'
                }`}
              >
                <div className="flex items-center space-x-2">
                  {resume.mandatory_eligibility === 'Meets mandatory criteria' ? (
                    <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
                  ) : resume.mandatory_eligibility === 'Mandatory criterion unmet' ? (
                    <ShieldAlert className="w-4 h-4 text-rose-600 shrink-0" />
                  ) : (
                    <HelpCircle className="w-4 h-4 text-amber-600 shrink-0" />
                  )}
                  <div>
                    <span className="text-[10px] uppercase font-bold tracking-wider block opacity-75">
                      Mandatory Eligibility (Separate from Score)
                    </span>
                    <strong className="text-sm">{resume.mandatory_eligibility}</strong>
                  </div>
                </div>
                {resume.recommendation && (
                  <span className="font-bold px-2.5 py-1 rounded-lg bg-white/80 border border-current/20">
                    {resume.recommendation}
                  </span>
                )}
              </div>
            )}

            {/* Summary */}
            {resume.summary && (
              <div className="p-3.5 bg-slate-50 rounded-xl border border-slate-200 text-xs text-slate-700 leading-relaxed">
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block mb-1">
                  Evaluation Summary
                </span>
                {resume.summary}
              </div>
            )}

            {/* Full Structured Category Breakdown */}
            {breakdown ? (
              <>
                {/* 4-Category Points Grid */}
                <div>
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700 mb-2">
                    Category Score Breakdown (Total: {breakdown.totalScore}/100
                    {breakdown.isProvisional ? `, +${breakdown.unconfirmedPoints} unconfirmed` : ''})
                  </h3>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                    {[
                      breakdown.categories.skills,
                      breakdown.categories.responsibilitiesExperience,
                      breakdown.categories.qualifications,
                      breakdown.categories.location,
                    ].map((cat) => (
                      <div
                        key={cat.key}
                        className={`p-3 rounded-xl border text-xs ${
                          cat.active
                            ? 'bg-white border-slate-200 shadow-2xs'
                            : 'bg-slate-50 border-slate-200/60 text-slate-400'
                        }`}
                      >
                        <span className="text-[11px] font-semibold block text-slate-600">
                          {cat.label}
                        </span>
                        {cat.active ? (
                          <>
                            <div className="text-base font-extrabold text-slate-900 mt-1">
                              {cat.pointsEarned}{' '}
                              <span className="text-xs font-semibold text-slate-400">
                                / {cat.effectiveWeight}
                              </span>
                            </div>
                            {cat.unconfirmedPoints > 0 && (
                              <span className="text-[10px] font-bold text-amber-700 block mt-0.5">
                                +{cat.unconfirmedPoints} pts unconfirmed
                              </span>
                            )}
                          </>
                        ) : (
                          <div className="text-[11px] italic mt-1">Inactive (redistributed)</div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                {/* Evidence Verification Notice */}
                {breakdown.evidenceVerification.unverifiedDowngraded > 0 && (
                  <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-[11px] text-amber-900 flex items-start space-x-2">
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                    <span>
                      <strong>Quote Verification Guard:</strong>{' '}
                      {breakdown.evidenceVerification.unverifiedDowngraded} finding(s) had excerpts that could not be matched verbatim in the extracted resume text and were automatically downgraded to &ldquo;Needs verification&rdquo; (0 supported points awarded).
                    </span>
                  </div>
                )}

                {/* Qualifications Evidence */}
                {breakdown.categories.qualifications.active && (
                  <div className="space-y-2">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-800 flex items-center">
                      <Award className="w-4 h-4 mr-1.5 text-indigo-600" />
                      Qualifications ({breakdown.categories.qualifications.pointsEarned} /{' '}
                      {breakdown.categories.qualifications.effectiveWeight} pts)
                    </h4>
                    <div className="space-y-2">
                      {(breakdown.categories.qualifications.items || []).map((q) => (
                        <QualificationRow key={q.groupId} item={q} />
                      ))}
                    </div>
                  </div>
                )}

                {/* Location Preference Evidence */}
                <div className="space-y-2">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-800 flex items-center">
                    <MapPin className="w-4 h-4 mr-1.5 text-indigo-600" />
                    Location Preference (
                    {breakdown.categories.location.active
                      ? `${breakdown.categories.location.pointsEarned} / ${breakdown.categories.location.effectiveWeight} pts`
                      : 'Disabled'}
                    )
                  </h4>
                  <div className="p-3.5 rounded-xl bg-white border border-slate-200 space-y-2 text-xs">
                    {(() => {
                      const loc = breakdown.categories.location.details;
                      return (
                        <>
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="space-y-0.5">
                              <span className="font-bold text-slate-900 block">
                                {loc.enabled
                                  ? `Target City: ${loc.jobCity || 'Not set'}${
                                      loc.nearbyCities.length > 0
                                        ? ` • Nearby: ${loc.nearbyCities.join(', ')}`
                                        : ''
                                    }`
                                  : 'Location preference is disabled for this job'}
                              </span>
                              <span className="text-slate-600 block">{loc.explanation}</span>
                            </div>
                            <span className="font-mono font-bold text-slate-800">
                              {loc.pointsEarned} / {loc.pointsAvailable} pts
                              {loc.unconfirmedPoints > 0 && (
                                <span className="text-amber-700 ml-1">
                                  (+{loc.unconfirmedPoints} unconfirmed)
                                </span>
                              )}
                            </span>
                          </div>

                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-2 border-t border-slate-100">
                            <div className="bg-slate-50 p-2.5 rounded-lg border border-slate-200">
                              <span className="text-[10px] font-bold uppercase text-slate-400 block">
                                Detected Current City
                              </span>
                              <span className="font-semibold text-slate-900">
                                {loc.detectedCity || 'Not explicitly stated (Location unknown)'}
                              </span>
                              {loc.supportingExcerpt && (
                                <p className="text-[11px] italic text-slate-600 mt-1">
                                  &ldquo;{loc.supportingExcerpt}&rdquo;
                                  {loc.locationRef ? ` (${loc.locationRef})` : ''}
                                </p>
                              )}
                            </div>

                            <div className="bg-slate-50 p-2.5 rounded-lg border border-slate-200">
                              <span className="text-[10px] font-bold uppercase text-slate-400 block">
                                Willingness to Relocate (Separate Field)
                              </span>
                              <span className="font-semibold text-slate-900">
                                {loc.willingnessToRelocate || 'Not stated in résumé'}
                              </span>
                              {loc.relocationExcerpt && (
                                <p className="text-[11px] italic text-slate-600 mt-1">
                                  &ldquo;{loc.relocationExcerpt}&rdquo;
                                </p>
                              )}
                            </div>
                          </div>
                        </>
                      );
                    })()}
                  </div>
                </div>

                {/* Key Skills Evidence */}
                {breakdown.categories.skills.active && (
                  <div className="space-y-2">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-800 flex items-center">
                      <CheckCircle2 className="w-4 h-4 mr-1.5 text-emerald-600" />
                      Key Skills ({breakdown.categories.skills.pointsEarned} /{' '}
                      {breakdown.categories.skills.effectiveWeight} pts)
                    </h4>
                    <div className="space-y-2">
                      {(breakdown.categories.skills.items || []).map((item) => (
                        <CriterionRow key={item.criterionId} item={item} />
                      ))}
                    </div>
                  </div>
                )}

                {/* JD Responsibilities & Relevant Experience Evidence */}
                {breakdown.categories.responsibilitiesExperience.active && (
                  <div className="space-y-2">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-800 flex items-center">
                      <Clock className="w-4 h-4 mr-1.5 text-indigo-600" />
                      JD Responsibilities &amp; Relevant Experience (
                      {breakdown.categories.responsibilitiesExperience.pointsEarned} /{' '}
                      {breakdown.categories.responsibilitiesExperience.effectiveWeight} pts)
                    </h4>
                    <div className="space-y-2">
                      {(breakdown.categories.responsibilitiesExperience.items || []).map((item) => (
                        <CriterionRow key={item.criterionId} item={item} />
                      ))}
                    </div>
                  </div>
                )}
              </>
            ) : (
              /* Graceful legacy / pre-upgrade view */
              !isFailed && (
                <div className="space-y-4">
                  <div className="space-y-2 bg-slate-50 p-3.5 rounded-xl border border-slate-200 text-xs">
                    <div>
                      <span className="font-bold text-slate-700 block">Detected Qualifications:</span>
                      <span className="text-slate-600">
                        {resume.qualifications_detected || 'Not recorded'}
                      </span>
                    </div>
                    <div className="pt-2 border-t border-slate-200">
                      <span className="font-bold text-slate-700 block">Detected Experience:</span>
                      <span className="text-slate-600">
                        {resume.experience_detected || 'Not recorded'}
                      </span>
                    </div>
                  </div>

                  {resume.matching_skills?.length > 0 && (
                    <div>
                      <span className="text-xs font-bold text-emerald-800 block mb-1.5">
                        Matched Skills:
                      </span>
                      <div className="flex flex-wrap gap-1.5">
                        {resume.matching_skills.map((s, idx) => (
                          <span
                            key={idx}
                            className="text-xs bg-emerald-50 text-emerald-800 border border-emerald-200 px-2 py-0.5 rounded"
                          >
                            {s}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )
            )}

            {/* Archived Assessment History (preserved across criteria edits & retries) */}
            {resume.assessment_history && resume.assessment_history.length > 0 && (
              <div className="p-3.5 bg-slate-50 rounded-xl border border-slate-200 space-y-2 text-xs">
                <h4 className="font-bold uppercase tracking-wider text-[11px] text-slate-600 flex items-center">
                  <History className="w-3.5 h-3.5 mr-1.5 text-slate-500" />
                  Prior Assessment History ({resume.assessment_history.length})
                </h4>
                <div className="space-y-1.5">
                  {resume.assessment_history.slice(0, 5).map((entry, idx) => (
                    <div
                      key={idx}
                      className="bg-white px-2.5 py-2 rounded-lg border border-slate-200 flex flex-wrap items-center justify-between gap-2 text-[11px]"
                    >
                      <div className="min-w-0">
                        <span className="font-semibold text-slate-800 block">{entry.reason}</span>
                        <span className="text-slate-500">
                          {new Date(entry.recordedAt).toLocaleString()}
                          {entry.criteriaVersion ? ` • Criteria v${entry.criteriaVersion}` : ''}
                          {entry.scoringRulesVersion ? ` • Rules v${entry.scoringRulesVersion}` : ''}
                        </span>
                      </div>
                      <span className="font-mono font-bold text-slate-700 shrink-0">
                        {entry.matchScore !== null && entry.matchScore !== undefined
                          ? `${entry.matchScore}/100`
                          : 'Unscored'}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Candidate-reported evidence disclaimer */}
            <div className="p-3 bg-slate-100 rounded-xl border border-slate-200 text-[11px] text-slate-600 flex items-start space-x-2">
              <Info className="w-4 h-4 text-slate-500 shrink-0 mt-0.5" />
              <span>
                {breakdown?.disclaimer ||
                  'A résumé statement is candidate-reported evidence, not independent credential verification. Shortlist and hiring decisions remain with the recruiter.'}
              </span>
            </div>
          </div>

          {/* Right 5 cols: Full Extracted Resume Document */}
          <div className="lg:col-span-5 p-6 bg-slate-50/50 flex flex-col overflow-y-auto">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-bold text-slate-800 flex items-center">
                <FileText className="w-4 h-4 mr-1 text-slate-500" />
                Complete Extracted Resume Text
              </span>
              <span className="text-[11px] text-slate-400 truncate max-w-[200px]">
                {resume.source_type === 'file' ? resume.file_name : 'Direct Pasted Text'}
              </span>
            </div>

            <div className="flex-1 bg-white p-4 rounded-xl border border-slate-200 font-mono text-xs text-slate-800 whitespace-pre-wrap leading-relaxed overflow-y-auto select-text shadow-inner">
              {resume.pasted_text || resume.extracted_text || 'No resume text available.'}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
