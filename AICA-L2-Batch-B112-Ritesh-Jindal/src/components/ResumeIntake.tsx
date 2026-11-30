import React, { useState, useEffect, useRef, DragEvent } from 'react';
import {
  Upload,
  FileText,
  ClipboardPaste,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  Trash2,
  Sparkles,
  ArrowRight,
  FileCheck2,
  Loader2,
  User,
  X,
  Plus,
  RefreshCw,
  Edit3,
  MapPin,
  ScanText,
} from 'lucide-react';
import { JobPosting, Resume, ScreeningProgress, BatchUploadOutcomeItem } from '../types';
import { SAMPLE_CANDIDATE_RESUMES } from '../data/templates';

export interface UploadOutcomeReport {
  successful: number;
  totalUploaded: number;
  errors: { filename: string; error: string }[];
  outcomes?: BatchUploadOutcomeItem[];
}

interface ResumeIntakeProps {
  job: JobPosting;
  resumes: Resume[];
  onUploadFiles: (files: File[]) => Promise<any>;
  onPasteResume: (candidateName: string, text: string) => Promise<void>;
  onScreenResumes: (options?: { rescreenAll?: boolean; resumeIds?: string[] }) => Promise<void>;
  onDeleteResume: (resumeId: string) => Promise<void>;
  onClearAllResumes?: () => Promise<void>;
  onNavigateToResults: () => void;
  onEditJob?: () => void;
  onRetryOcr?: (resumeId: string) => Promise<void>;
  onInspectResume?: (resume: Resume) => void;
  isScreening: boolean;
  screeningProgress?: ScreeningProgress | null;
  uploadFailureReport?: UploadOutcomeReport | null;
  onDismissUploadFailureReport?: () => void;
}

export const ResumeIntake: React.FC<ResumeIntakeProps> = ({
  job,
  resumes,
  onUploadFiles,
  onPasteResume,
  onScreenResumes,
  onDeleteResume,
  onClearAllResumes,
  onNavigateToResults,
  onEditJob,
  onRetryOcr,
  onInspectResume,
  isScreening,
  screeningProgress,
  uploadFailureReport,
  onDismissUploadFailureReport,
}) => {
  const [activeMode, setActiveMode] = useState<'upload' | 'paste'>('upload');
  const [retryingOcrId, setRetryingOcrId] = useState<string | null>(null);

  // File upload state
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [localOutcomeReport, setLocalOutcomeReport] = useState<UploadOutcomeReport | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Paste state
  const [candidateName, setCandidateName] = useState('');
  const [pastedText, setPastedText] = useState('');
  const [pasteHintFilename, setPasteHintFilename] = useState<string | null>(null);
  const [isSavingPasted, setIsSavingPasted] = useState(false);
  const [pasteError, setPasteError] = useState<string | null>(null);

  // Clear all confirmation state
  const [showClearConfirm, setShowClearConfirm] = useState(false);
  const [isClearing, setIsClearing] = useState(false);

  const incompleteCount = resumes.filter(
    (r) => r.assessment_status === 'incomplete'
  ).length;
  const pendingCount = resumes.filter(
    (r) =>
      r.assessment_status !== 'incomplete' &&
      (r.assessment_status === 'pending' || (!r.assessment_status && r.status === 'pending'))
  ).length;
  const currentCount = resumes.filter((r) => r.assessment_status === 'current').length;
  const outdatedCount = resumes.filter(
    (r) => r.assessment_status === 'outdated' || r.assessment_status === 'legacy'
  ).length;
  const failedCount = resumes.filter(
    (r) =>
      r.assessment_status !== 'incomplete' &&
      (r.assessment_status === 'failed' || r.status === 'error')
  ).length;
  const needsScreeningCount = pendingCount + outdatedCount + failedCount;

  const hasStructuredCriteria =
    (job.criteria?.skills?.length || 0) > 0 ||
    (job.criteria?.responsibilities?.length || 0) > 0 ||
    (job.criteria?.experienceRequirements?.length || 0) > 0 ||
    (job.criteria?.qualifications?.length || 0) > 0;

  // Drag and drop handlers
  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      addFilesToSelection(Array.from(e.dataTransfer.files));
    }
  };

  const handlePasteEvent = (e: React.ClipboardEvent) => {
    if (e.clipboardData && e.clipboardData.files && e.clipboardData.files.length > 0) {
      e.preventDefault();
      addFilesToSelection(Array.from(e.clipboardData.files));
    }
  };

  useEffect(() => {
    if (activeMode !== 'upload') return;

    const handleGlobalPaste = (e: ClipboardEvent) => {
      const targetTag = (e.target as HTMLElement)?.tagName?.toLowerCase();
      if (
        (targetTag === 'input' || targetTag === 'textarea') &&
        (!e.clipboardData?.files || e.clipboardData.files.length === 0)
      ) {
        return;
      }
      if (e.clipboardData && e.clipboardData.files && e.clipboardData.files.length > 0) {
        e.preventDefault();
        addFilesToSelection(Array.from(e.clipboardData.files));
      }
    };

    window.addEventListener('paste', handleGlobalPaste);
    return () => window.removeEventListener('paste', handleGlobalPaste);
  }, [activeMode, selectedFiles.length]);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      addFilesToSelection(Array.from(e.target.files));
    }
  };

  const addFilesToSelection = (newFiles: File[]) => {
    const validExtensions = ['.pdf', '.docx', '.doc', '.txt'];
    const filtered = newFiles.filter((f) => {
      const ext = f.name.slice(f.name.lastIndexOf('.')).toLowerCase();
      return validExtensions.includes(ext);
    });

    const totalProposed = selectedFiles.length + filtered.length;
    if (totalProposed > 50) {
      setUploadError(
        `Batch upload limit exceeded: You attempted to add ${totalProposed} files. The maximum per batch is 50 files.`
      );
      const allowedCount = Math.max(0, 50 - selectedFiles.length);
      if (allowedCount > 0) {
        setSelectedFiles((prev) => [...prev, ...filtered.slice(0, allowedCount)]);
      }
      return;
    }

    if (filtered.length < newFiles.length) {
      setUploadError('Some files were skipped. Only PDF, DOCX, DOC, and TXT files are supported.');
    } else {
      setUploadError(null);
    }

    setSelectedFiles((prev) => [...prev, ...filtered]);
  };

  const removeFileFromQueue = (index: number) => {
    setSelectedFiles((prev) => prev.filter((_, i) => i !== index));
    if (selectedFiles.length - 1 <= 50) {
      setUploadError(null);
    }
  };

  const handleUploadSubmit = async () => {
    if (selectedFiles.length === 0) return;
    if (selectedFiles.length > 50) {
      setUploadError(`Batch limit is 50 files. Remove ${selectedFiles.length - 50} file(s).`);
      return;
    }

    try {
      setIsUploading(true);
      setUploadError(null);
      const res = await onUploadFiles(selectedFiles);
      if (res) {
        setLocalOutcomeReport({
          successful: res.successful ?? 0,
          totalUploaded: res.totalUploaded ?? selectedFiles.length,
          errors: res.errors || [],
          outcomes: res.outcomes || [],
        });
      }
      setSelectedFiles([]);
      if (fileInputRef.current) fileInputRef.current.value = '';
    } catch (err: any) {
      setUploadError(err?.message || 'Failed to upload files');
    } finally {
      setIsUploading(false);
    }
  };

  const switchToPasteForFile = (filename: string) => {
    const cleanName = filename
      .replace(/\.[^.]+$/, '')
      .replace(/[_\-]+/g, ' ')
      .replace(/\b(resume|cv|curriculum vitae|updated|final)\b/gi, '')
      .trim();
    setCandidateName(cleanName);
    setPasteHintFilename(filename);
    setActiveMode('paste');
  };

  const handlePasteSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pastedText.trim()) {
      setPasteError('Please enter or paste resume content.');
      return;
    }

    try {
      setIsSavingPasted(true);
      setPasteError(null);
      await onPasteResume(candidateName.trim(), pastedText.trim());
      setCandidateName('');
      setPastedText('');
      setPasteHintFilename(null);
    } catch (err: any) {
      setPasteError(err?.message || 'Failed to save candidate resume');
    } finally {
      setIsSavingPasted(false);
    }
  };

  const loadSampleResume = (sampleIndex: number) => {
    const sample = SAMPLE_CANDIDATE_RESUMES[sampleIndex];
    if (sample) {
      setCandidateName(sample.name);
      setPastedText(sample.text);
      setPasteHintFilename(null);
      setActiveMode('paste');
    }
  };

  const activeOutcomeReport = uploadFailureReport || localOutcomeReport;

  return (
    <div className="space-y-6">
      {/* Role Summary Banner */}
      <div className="bg-white rounded-2xl p-5 border border-slate-200 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 mb-1">
            <span className="font-semibold uppercase tracking-wider text-indigo-600">
              Active Job Requirement
            </span>
            <span>• Criteria v{job.criteria_version || 1}</span>
            {job.client_name && <span>• {job.client_name}</span>}
          </div>
          <h2 className="text-xl font-bold text-slate-900">{job.title}</h2>
          <div className="flex flex-wrap gap-2 mt-2 text-xs text-slate-600">
            <span className="bg-indigo-50 text-indigo-700 px-2.5 py-0.5 rounded-full font-medium">
              {job.criteria?.skills?.length || job.ideal_skills?.length || 0} skills
            </span>
            <span className="bg-slate-100 px-2.5 py-0.5 rounded-full font-medium">
              {(job.criteria?.responsibilities?.length || 0) +
                (job.criteria?.experienceRequirements?.length || 0)}{' '}
              responsibilities &amp; exp
            </span>
            <span className="bg-slate-100 px-2.5 py-0.5 rounded-full font-medium">
              {job.criteria?.qualifications?.length || 0} qualification rule(s)
            </span>
            {job.location_enabled && job.location_city ? (
              <span className="inline-flex items-center bg-emerald-50 text-emerald-800 px-2.5 py-0.5 rounded-full font-medium border border-emerald-200">
                <MapPin className="w-3 h-3 mr-1" />
                {job.location_city}
                {job.location_nearby?.length > 0 && ` (+${job.location_nearby.length} nearby)`}
              </span>
            ) : (
              <span className="bg-slate-100 text-slate-500 px-2.5 py-0.5 rounded-full font-medium">
                Location preference off
              </span>
            )}
          </div>
        </div>

        {/* Actions */}
        <div className="flex flex-wrap items-center gap-2 shrink-0">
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

          {needsScreeningCount > 0 && (
            <button
              onClick={() => onScreenResumes()}
              disabled={isScreening}
              className="inline-flex items-center justify-center space-x-2 bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white font-bold text-xs sm:text-sm px-4 py-2 rounded-xl shadow-md transition active:scale-95 disabled:opacity-50"
            >
              {isScreening ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>
                    {screeningProgress
                      ? `${screeningProgress.screened}/${screeningProgress.total} screened`
                      : 'Screening...'}
                  </span>
                </>
              ) : (
                <>
                  <Sparkles className="w-4 h-4" />
                  <span>Screen {needsScreeningCount} Resume{needsScreeningCount > 1 ? 's' : ''}</span>
                </>
              )}
            </button>
          )}

          {(currentCount > 0 || outdatedCount > 0 || failedCount > 0 || incompleteCount > 0) && (
            <button
              onClick={onNavigateToResults}
              className="inline-flex items-center justify-center space-x-1.5 bg-slate-900 hover:bg-slate-800 text-white text-xs sm:text-sm font-semibold px-4 py-2 rounded-xl shadow-xs transition"
            >
              <FileCheck2 className="w-4 h-4 text-emerald-400" />
              <span>View Results ({currentCount})</span>
              <ArrowRight className="w-3.5 h-3.5 ml-0.5" />
            </button>
          )}
        </div>
      </div>

      {/* Warning if no structured criteria configured yet */}
      {!hasStructuredCriteria && (
        <div className="bg-amber-50 border border-amber-300 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs text-amber-950">
          <div className="flex items-start space-x-2.5">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <div>
              <strong className="block">No confirmed structured criteria yet</strong>
              <span>
                You can screen right away using the JD, or click &ldquo;Edit Criteria&rdquo; to run <em>Extract criteria with Gemini</em> and confirm skills, responsibilities, qualifications, and optional location first.
              </span>
            </div>
          </div>
          {onEditJob && (
            <button
              type="button"
              onClick={onEditJob}
              className="shrink-0 bg-amber-600 hover:bg-amber-700 text-white font-semibold px-3 py-1.5 rounded-lg"
            >
              Extract &amp; Confirm Criteria
            </button>
          )}
        </div>
      )}

      {/* Live Screening Progress Bar */}
      {isScreening && screeningProgress && (
        <div className="bg-gradient-to-r from-emerald-950 via-slate-900 to-teal-950 text-white rounded-2xl p-5 shadow-lg border border-emerald-800/60">
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center space-x-2">
              <Loader2 className="w-4 h-4 text-emerald-400 animate-spin" />
              <span className="font-bold text-sm text-emerald-300">
                Evaluating Evidence with Gemini &amp; Computing Scores
              </span>
            </div>
            <span className="text-xs font-mono font-bold text-emerald-300 bg-emerald-900/50 px-2.5 py-0.5 rounded-full border border-emerald-700/60">
              {screeningProgress.screened} of {screeningProgress.total} processed (
              {Math.round((screeningProgress.screened / Math.max(1, screeningProgress.total)) * 100)}%)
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

          <div className="flex flex-wrap items-center justify-between gap-2 mt-2 text-xs text-slate-300">
            <span>
              {screeningProgress.candidateName ? (
                <>
                  Evaluating: <strong className="text-white">{screeningProgress.candidateName}</strong>
                </>
              ) : (
                'Preparing batch...'
              )}
            </span>
            {(screeningProgress.succeeded !== undefined || screeningProgress.failed !== undefined) && (
              <span>
                Succeeded: <strong className="text-emerald-400">{screeningProgress.succeeded ?? 0}</strong>
                {(screeningProgress.failed ?? 0) > 0 && (
                  <>
                    {' '}• Failed: <strong className="text-rose-400">{screeningProgress.failed}</strong>
                  </>
                )}
              </span>
            )}
          </div>
        </div>
      )}

      {/* Per-File Batch Upload Outcomes Report (visible until dismissed) */}
      {activeOutcomeReport &&
        ((activeOutcomeReport.outcomes && activeOutcomeReport.outcomes.length > 0) ||
          (activeOutcomeReport.errors && activeOutcomeReport.errors.length > 0)) && (
          <div
            className={`border-2 rounded-2xl p-4 sm:p-5 shadow-sm text-slate-800 ${
              activeOutcomeReport.errors.length > 0 ||
              activeOutcomeReport.outcomes?.some((o) => o.outcome === 'flagged_incomplete')
                ? 'bg-amber-50/95 border-amber-300'
                : 'bg-emerald-50/90 border-emerald-300'
            }`}
          >
            <div className="flex items-start justify-between gap-4">
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h4 className="text-sm font-bold text-slate-900">
                    Batch Upload Report: {activeOutcomeReport.successful} of{' '}
                    {activeOutcomeReport.totalUploaded} file(s) added
                    {activeOutcomeReport.errors.length > 0
                      ? ` • ${activeOutcomeReport.errors.length} failed`
                      : ''}
                  </h4>
                </div>

                <div className="mt-3 space-y-2 max-h-64 overflow-y-auto pr-1">
                  {(activeOutcomeReport.outcomes && activeOutcomeReport.outcomes.length > 0
                    ? activeOutcomeReport.outcomes
                    : activeOutcomeReport.errors.map(
                        (e): BatchUploadOutcomeItem => ({
                          filename: e.filename,
                          outcome: 'failed',
                          error: e.error,
                        })
                      )
                  ).map((item, idx) => (
                    <div
                      key={idx}
                      className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs bg-white border border-slate-200 rounded-xl px-3.5 py-2.5"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-semibold text-slate-900 truncate" title={item.filename}>
                            {item.filename}
                          </span>
                          {item.outcome === 'added' && (
                            <span className="text-[10px] font-bold bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded-full">
                              Added
                            </span>
                          )}
                          {item.outcome === 'added_with_ocr' && (
                            <span className="inline-flex items-center text-[10px] font-bold bg-indigo-100 text-indigo-800 px-2 py-0.5 rounded-full">
                              <ScanText className="w-3 h-3 mr-1" />
                              Added with OCR
                            </span>
                          )}
                          {item.outcome === 'flagged_incomplete' && (
                            <span className="text-[10px] font-bold bg-amber-100 text-amber-900 border border-amber-300 px-2 py-0.5 rounded-full">
                              Incomplete Extraction
                            </span>
                          )}
                          {item.outcome === 'failed' && (
                            <span className="text-[10px] font-bold bg-rose-100 text-rose-800 border border-rose-200 px-2 py-0.5 rounded-full">
                              Failed
                            </span>
                          )}
                        </div>
                        {item.error && (
                          <p className="text-[11px] text-rose-700 mt-1">{item.error}</p>
                        )}
                        {item.warnings && item.warnings.length > 0 && (
                          <p className="text-[11px] text-amber-800 mt-1">{item.warnings.join(' ')}</p>
                        )}
                        {item.missingPages && item.missingPages.length > 0 && (
                          <p className="text-[11px] font-semibold text-amber-900 mt-1">
                            Missing page(s): {item.missingPages.join(', ')} — excluded from definitive rankings until resolved via Retry OCR or Replace Text.
                          </p>
                        )}
                      </div>

                      {(item.outcome === 'failed' || item.outcome === 'flagged_incomplete') && (
                        <button
                          type="button"
                          onClick={() => switchToPasteForFile(item.filename)}
                          className="shrink-0 inline-flex items-center space-x-1 text-[11px] font-semibold bg-indigo-50 hover:bg-indigo-100 text-indigo-800 border border-indigo-200 px-2.5 py-1 rounded-lg"
                        >
                          <ClipboardPaste className="w-3 h-3" />
                          <span>Paste Resume Text</span>
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              <button
                type="button"
                onClick={() => {
                  setLocalOutcomeReport(null);
                  if (onDismissUploadFailureReport) onDismissUploadFailureReport();
                }}
                className="inline-flex items-center space-x-1 text-xs font-semibold px-3 py-1.5 rounded-xl border border-slate-300 text-slate-700 bg-white hover:bg-slate-50 shrink-0"
              >
                <span>Dismiss</span>
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}

      {/* Intake Method Tabs */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
        <div className="flex border-b border-slate-200 bg-slate-50/70 p-1">
          <button
            onClick={() => setActiveMode('upload')}
            className={`flex-1 flex items-center justify-center space-x-2 py-3 text-xs sm:text-sm font-semibold rounded-xl transition ${
              activeMode === 'upload'
                ? 'bg-white text-indigo-900 shadow-sm border border-slate-200/80'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100/60'
            }`}
          >
            <Upload className="w-4 h-4 text-indigo-600" />
            <span>Upload Resume Files (PDF / DOCX / DOC / TXT — OCR supported)</span>
          </button>

          <button
            onClick={() => setActiveMode('paste')}
            className={`flex-1 flex items-center justify-center space-x-2 py-3 text-xs sm:text-sm font-semibold rounded-xl transition ${
              activeMode === 'paste'
                ? 'bg-white text-indigo-900 shadow-sm border border-slate-200/80'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100/60'
            }`}
          >
            <ClipboardPaste className="w-4 h-4 text-indigo-600" />
            <span>Paste Resume Text</span>
          </button>
        </div>

        {/* Tab 1: File Upload */}
        {activeMode === 'upload' && (
          <div className="p-6 space-y-5">
            {uploadError && (
              <div className="p-3 bg-rose-50 text-rose-700 text-xs rounded-xl border border-rose-200 flex items-start space-x-2">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                <span className="leading-relaxed">{uploadError}</span>
              </div>
            )}

            <div
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
              onPaste={handlePasteEvent}
              tabIndex={0}
              onClick={() => fileInputRef.current?.click()}
              className={`border-2 border-dashed rounded-2xl p-8 text-center cursor-pointer transition flex flex-col items-center justify-center outline-none focus:border-indigo-500 ${
                isDragging
                  ? 'border-indigo-500 bg-indigo-50/50 scale-[0.99]'
                  : 'border-slate-300 hover:border-indigo-400 hover:bg-slate-50/60'
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept=".pdf,.docx,.doc,.txt"
                onChange={handleFileChange}
                className="hidden"
              />

              <div className="w-14 h-14 bg-indigo-50 text-indigo-600 rounded-2xl flex items-center justify-center mb-3 shadow-inner">
                <Upload className="w-7 h-7" />
              </div>
              <h3 className="text-sm font-bold text-slate-800">
                Drag &amp; Drop candidate resumes here
              </h3>
              <p className="text-xs text-slate-500 mt-1 max-w-lg">
                Supports text PDF, scanned/mixed PDF (automatic Gemini OCR), Word (.docx and legacy .doc), and .txt up to 20MB each. Max 50 files per batch. Full document text is assessed without truncation.
              </p>
              <div className="mt-4">
                <span className="text-xs font-semibold text-indigo-600 bg-indigo-50 hover:bg-indigo-100 px-3.5 py-1.5 rounded-lg border border-indigo-200 transition">
                  Browse Files (Max 50)
                </span>
              </div>
            </div>

            {/* Queued files */}
            {selectedFiles.length > 0 && (
              <div className="space-y-3 pt-2">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                  <span>Selected Files to Upload ({selectedFiles.length} of 50 max)</span>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedFiles([]);
                      setUploadError(null);
                    }}
                    className="text-slate-400 hover:text-rose-600 text-[11px]"
                  >
                    Clear Queue
                  </button>
                </div>

                <div className="max-h-56 overflow-y-auto space-y-2 pr-1">
                  {selectedFiles.map((file, idx) => (
                    <div
                      key={idx}
                      className="flex items-center justify-between p-2.5 bg-slate-50 rounded-xl border border-slate-200 text-xs"
                    >
                      <div className="flex items-center space-x-2 truncate">
                        <FileText className="w-4 h-4 text-indigo-600 shrink-0" />
                        <span className="font-medium text-slate-800 truncate">{file.name}</span>
                        <span className="text-slate-400 text-[10px]">
                          ({Math.max(1, Math.round(file.size / 1024))} KB)
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          removeFileFromQueue(idx);
                        }}
                        className="p-1 text-slate-400 hover:text-rose-600 rounded"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ))}
                </div>

                <div className="flex justify-end pt-2">
                  <button
                    type="button"
                    onClick={handleUploadSubmit}
                    disabled={isUploading || selectedFiles.length > 50}
                    className="inline-flex items-center space-x-2 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold px-5 py-2.5 rounded-xl shadow-sm transition active:scale-95 disabled:opacity-50"
                  >
                    {isUploading ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" />
                        <span>Extracting &amp; Saving {selectedFiles.length} CV(s)...</span>
                      </>
                    ) : (
                      <>
                        <Upload className="w-4 h-4" />
                        <span>
                          Upload &amp; Store {selectedFiles.length} Resume{selectedFiles.length > 1 ? 's' : ''}
                        </span>
                      </>
                    )}
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Tab 2: Paste Resume Text */}
        {activeMode === 'paste' && (
          <form onSubmit={handlePasteSubmit} className="p-6 space-y-4">
            {pasteHintFilename && (
              <div className="p-3 bg-indigo-50 text-indigo-900 text-xs rounded-xl border border-indigo-200 flex items-center justify-between">
                <span>
                  Pasting text fallback for <strong>{pasteHintFilename}</strong>. Paste the full résumé text below so every section can be evaluated.
                </span>
                <button
                  type="button"
                  onClick={() => setPasteHintFilename(null)}
                  className="text-indigo-500 hover:text-indigo-800 ml-2"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            )}

            {pasteError && (
              <div className="p-3 bg-rose-50 text-rose-700 text-xs rounded-xl border border-rose-200 flex items-center space-x-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{pasteError}</span>
              </div>
            )}

            {/* Quick Test Samples */}
            <div className="bg-slate-50 p-3 rounded-xl border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-700 flex items-center">
                <Sparkles className="w-3.5 h-3.5 mr-1.5 text-indigo-600" />
                Sample test résumés:
              </span>
              <div className="flex flex-wrap gap-1.5">
                {SAMPLE_CANDIDATE_RESUMES.map((sample, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => loadSampleResume(idx)}
                    className="text-[11px] bg-white text-slate-800 border border-slate-200 hover:border-indigo-400 hover:text-indigo-700 px-2.5 py-1 rounded-md font-medium transition"
                  >
                    {sample.label.split('(')[0].trim()}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Candidate Full Name (Optional — auto-extracted if empty)
                </label>
                <div className="relative">
                  <User className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
                  <input
                    type="text"
                    value={candidateName}
                    onChange={(e) => setCandidateName(e.target.value)}
                    placeholder="e.g. Priya Sharma"
                    className="w-full pl-9 pr-3 py-2 text-xs sm:text-sm border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>
              </div>

              <div className="text-[11px] text-slate-500 flex items-center">
                <span>
                  Paste full résumé text from WhatsApp, Email, LinkedIn, or a scanned file whose text could not be fully extracted.
                </span>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Resume / CV Text Content <span className="text-rose-500">*</span>
              </label>
              <textarea
                rows={9}
                value={pastedText}
                onChange={(e) => setPastedText(e.target.value)}
                placeholder="Paste the complete resume content here..."
                className="w-full px-3 py-2 text-xs sm:text-sm font-mono border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500"
                required
              />
            </div>

            <div className="flex justify-end pt-2">
              <button
                type="submit"
                disabled={isSavingPasted}
                className="inline-flex items-center space-x-2 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold px-5 py-2.5 rounded-xl shadow-sm transition active:scale-95 disabled:opacity-50"
              >
                {isSavingPasted ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Saving...</span>
                  </>
                ) : (
                  <>
                    <Plus className="w-4 h-4" />
                    <span>Save Pasted Resume Record</span>
                  </>
                )}
              </button>
            </div>
          </form>
        )}
      </div>

      {/* List of Resumes in this Job */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-bold text-slate-900 text-sm sm:text-base">
              Candidate Resumes ({resumes.length})
            </h3>
            {pendingCount > 0 && (
              <span className="text-xs font-semibold bg-amber-50 text-amber-700 border border-amber-200 px-2 py-0.5 rounded-full">
                {pendingCount} pending
              </span>
            )}
            {currentCount > 0 && (
              <span className="text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 px-2 py-0.5 rounded-full">
                {currentCount} current
              </span>
            )}
            {outdatedCount > 0 && (
              <span className="text-xs font-semibold bg-amber-100 text-amber-900 border border-amber-300 px-2 py-0.5 rounded-full">
                {outdatedCount} outdated/previous
              </span>
            )}
            {incompleteCount > 0 && (
              <span className="text-xs font-semibold bg-amber-100 text-amber-950 border border-amber-300 px-2 py-0.5 rounded-full">
                {incompleteCount} incomplete extraction
              </span>
            )}
            {failedCount > 0 && (
              <span className="text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200 px-2 py-0.5 rounded-full">
                {failedCount} failed
              </span>
            )}
          </div>

          {resumes.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setShowClearConfirm(true)}
                disabled={isScreening || isClearing}
                className="inline-flex items-center space-x-1.5 text-xs font-semibold text-rose-600 hover:text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 px-3 py-1.5 rounded-lg transition disabled:opacity-50"
              >
                <Trash2 className="w-3.5 h-3.5" />
                <span>Clear All Resumes</span>
              </button>

              <button
                onClick={() => onScreenResumes()}
                disabled={isScreening}
                className="inline-flex items-center space-x-1.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold px-3.5 py-1.5 rounded-lg shadow-xs transition disabled:opacity-50"
              >
                {isScreening ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>
                      {screeningProgress
                        ? `${screeningProgress.screened}/${screeningProgress.total}`
                        : 'Screening...'}
                    </span>
                  </>
                ) : (
                  <>
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>
                      {needsScreeningCount > 0
                        ? `Screen ${needsScreeningCount} Pending / Needs Update`
                        : 'Re-screen All with Gemini'}
                    </span>
                  </>
                )}
              </button>
            </div>
          )}
        </div>

        {resumes.length === 0 ? (
          <div className="p-8 text-center text-slate-500 text-xs">
            No resumes uploaded or pasted for this posting yet.
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {resumes.map((resume) => {
              const hasNumericScore =
                resume.match_score !== null && resume.match_score !== undefined;

              return (
                <div
                  key={resume.id}
                  className="p-4 hover:bg-slate-50/70 transition flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                >
                  <div className="flex items-start space-x-3 min-w-0">
                    <div
                      className={`w-9 h-9 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${
                        resume.source_type === 'file'
                          ? 'bg-blue-50 text-blue-600 border border-blue-100'
                          : 'bg-indigo-50 text-indigo-600 border border-indigo-100'
                      }`}
                    >
                      {resume.source_type === 'file' ? (
                        <FileText className="w-4 h-4" />
                      ) : (
                        <ClipboardPaste className="w-4 h-4" />
                      )}
                    </div>

                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-bold text-xs sm:text-sm text-slate-900 truncate">
                          {resume.candidate_name}
                        </span>
                        {resume.is_shortlisted && (
                          <span className="text-[10px] font-bold bg-amber-100 text-amber-800 px-1.5 py-0.5 rounded border border-amber-300">
                            Shortlisted
                          </span>
                        )}
                        {resume.extraction_status === 'ocr_applied' && (
                          <span className="inline-flex items-center text-[10px] font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200 px-1.5 py-0.5 rounded">
                            <ScanText className="w-3 h-3 mr-0.5" />
                            OCR Applied
                          </span>
                        )}
                        {(resume.extraction_status === 'incomplete' ||
                          resume.extraction_status === 'partial_ocr') && (
                          <span
                            className="inline-flex items-center text-[10px] font-semibold bg-amber-50 text-amber-900 border border-amber-300 px-1.5 py-0.5 rounded"
                            title={(resume.extraction_warnings || []).join(' ')}
                          >
                            <AlertTriangle className="w-3 h-3 mr-0.5 text-amber-600" />
                            Incomplete Extraction
                          </span>
                        )}
                        {resume.duplicate_warning && (
                          <span className="inline-flex items-center text-[10px] font-semibold bg-amber-50 text-amber-800 border border-amber-300 px-2 py-0.5 rounded">
                            <AlertTriangle className="w-3 h-3 mr-1 text-amber-600 shrink-0" />
                            <span>{resume.duplicate_warning}</span>
                          </span>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400 mt-1">
                        <span>
                          {resume.source_type === 'file'
                            ? `File: ${resume.file_name || 'Document'}`
                            : 'Pasted Text'}
                        </span>
                        <span>•</span>
                        <span>{new Date(resume.created_at).toLocaleDateString()}</span>
                        {resume.extracted_text && (
                          <>
                            <span>•</span>
                            <span>{resume.extracted_text.length.toLocaleString()} chars</span>
                          </>
                        )}
                      </div>

                      {resume.assessment_status === 'incomplete' && (
                        <p className="text-[11px] text-amber-900 mt-1">
                          {resume.missing_pages && resume.missing_pages.length > 0
                            ? `Unreadable or missing page(s): ${resume.missing_pages.join(', ')}. `
                            : ''}
                          {resume.screening_notes ||
                            (resume.extraction_warnings || []).join(' ') ||
                            'Document extraction is incomplete. Retry OCR or supply replacement text before ranking.'}
                        </p>
                      )}

                      {resume.assessment_status === 'failed' && resume.screening_notes && (
                        <p className="text-[11px] text-rose-700 mt-1">{resume.screening_notes}</p>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center space-x-2 self-end sm:self-center shrink-0">
                    {resume.assessment_status === 'current' && hasNumericScore ? (
                      <div className="text-right">
                        <span className="inline-flex items-center text-xs font-bold px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                          <CheckCircle2 className="w-3 h-3 mr-1" />
                          Score: {resume.match_score}%
                          {resume.is_provisional ? ' (Provisional)' : ''}
                        </span>
                        {resume.mandatory_eligibility && (
                          <span className="text-[10px] text-slate-500 block mt-0.5">
                            {resume.mandatory_eligibility}
                          </span>
                        )}
                      </div>
                    ) : resume.assessment_status === 'incomplete' ? (
                      <div className="flex flex-wrap items-center gap-1.5 justify-end">
                        <span className="text-xs font-semibold text-amber-950 bg-amber-100 px-2.5 py-0.5 rounded border border-amber-300">
                          Incomplete — Excluded
                        </span>
                        {onRetryOcr && resume.source_type === 'file' && (
                          <button
                            type="button"
                            onClick={async () => {
                              setRetryingOcrId(resume.id);
                              try {
                                await onRetryOcr(resume.id);
                              } finally {
                                setRetryingOcrId(null);
                              }
                            }}
                            disabled={isScreening || retryingOcrId === resume.id}
                            className="inline-flex items-center space-x-1 text-[11px] font-semibold bg-amber-50 hover:bg-amber-100 text-amber-950 border border-amber-300 px-2 py-1 rounded-lg disabled:opacity-50"
                          >
                            {retryingOcrId === resume.id ? (
                              <Loader2 className="w-3 h-3 animate-spin" />
                            ) : (
                              <ScanText className="w-3 h-3" />
                            )}
                            <span>Retry OCR</span>
                          </button>
                        )}
                        {onInspectResume && (
                          <button
                            type="button"
                            onClick={() => onInspectResume(resume)}
                            className="inline-flex items-center space-x-1 text-[11px] font-semibold bg-indigo-50 hover:bg-indigo-100 text-indigo-800 border border-indigo-200 px-2 py-1 rounded-lg"
                          >
                            <ClipboardPaste className="w-3 h-3" />
                            <span>Replace Text</span>
                          </button>
                        )}
                      </div>
                    ) : resume.assessment_status === 'failed' ? (
                      <div className="flex items-center space-x-2">
                        <span className="text-xs font-semibold text-rose-700 bg-rose-50 px-2.5 py-0.5 rounded border border-rose-200">
                          Unscored — Failed
                        </span>
                        <button
                          type="button"
                          onClick={() => onScreenResumes({ resumeIds: [resume.id] })}
                          disabled={isScreening}
                          className="inline-flex items-center space-x-1 text-[11px] font-semibold bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 px-2 py-1 rounded-lg disabled:opacity-50"
                        >
                          <RefreshCw className="w-3 h-3" />
                          <span>Retry</span>
                        </button>
                      </div>
                    ) : resume.assessment_status === 'outdated' || resume.assessment_status === 'legacy' ? (
                      <div className="flex items-center space-x-2">
                        <span className="text-xs font-semibold text-amber-900 bg-amber-100 px-2.5 py-0.5 rounded border border-amber-300">
                          {resume.assessment_status === 'legacy'
                            ? 'Previous Assessment'
                            : 'Outdated Score'}
                        </span>
                        <button
                          type="button"
                          onClick={() => onScreenResumes({ resumeIds: [resume.id] })}
                          disabled={isScreening}
                          className="inline-flex items-center space-x-1 text-[11px] font-semibold bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-300 px-2 py-1 rounded-lg disabled:opacity-50"
                        >
                          <RefreshCw className="w-3 h-3" />
                          <span>Re-screen</span>
                        </button>
                      </div>
                    ) : (
                      <span className="text-xs font-medium text-amber-700 bg-amber-50 px-2.5 py-0.5 rounded border border-amber-200">
                        Pending Screening
                      </span>
                    )}

                    <button
                      type="button"
                      onClick={() => onDeleteResume(resume.id)}
                      className="p-1.5 text-slate-400 hover:text-rose-600 rounded-md hover:bg-slate-100 transition"
                      title="Delete resume"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Clear All Resumes Confirmation Dialog Modal */}
      {showClearConfirm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-200">
            <div className="w-12 h-12 rounded-xl bg-rose-100 text-rose-600 flex items-center justify-center mb-4">
              <Trash2 className="w-6 h-6 text-rose-600" />
            </div>

            <h3 className="text-lg font-bold text-slate-900">Clear All Resumes</h3>
            <p className="text-sm font-semibold text-rose-600 mt-2">
              Delete all {resumes.length} resumes for this job? This cannot be undone.
            </p>
            <p className="text-xs text-slate-500 mt-2 leading-relaxed">
              This will permanently delete all candidate profiles, uploaded files, screening scores, and evidence records attached to this job posting.
            </p>

            <div className="flex items-center justify-end space-x-3 mt-6">
              <button
                type="button"
                disabled={isClearing}
                onClick={() => setShowClearConfirm(false)}
                className="text-xs font-semibold px-4 py-2 rounded-xl border border-slate-300 text-slate-700 hover:bg-slate-50 transition"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={isClearing}
                onClick={async () => {
                  if (onClearAllResumes) {
                    setIsClearing(true);
                    try {
                      await onClearAllResumes();
                      setShowClearConfirm(false);
                    } finally {
                      setIsClearing(false);
                    }
                  }
                }}
                className="inline-flex items-center space-x-1.5 text-xs font-bold px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white shadow-xs transition disabled:opacity-50"
              >
                {isClearing ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Deleting...</span>
                  </>
                ) : (
                  <>
                    <Trash2 className="w-4 h-4" />
                    <span>Delete All {resumes.length} Resumes</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
