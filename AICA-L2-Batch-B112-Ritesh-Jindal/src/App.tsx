import React, { useState, useEffect, useCallback } from 'react';
import { Navbar } from './components/Navbar';
import { JobDashboard } from './components/JobDashboard';
import { JobFormModal } from './components/JobFormModal';
import { ResumeIntake, UploadOutcomeReport } from './components/ResumeIntake';
import { ScreeningResults, QuotaPauseInfo } from './components/ScreeningResults';
import { ResumeDetailModal } from './components/ResumeDetailModal';
import { AccessGate } from './components/AccessGate';
import { JobPosting, Resume, CreateJobInput, ScreeningProgress } from './types';
import { api } from './services/api';
import { Loader2, AlertCircle, CheckCircle2, AlertTriangle, X } from 'lucide-react';

export default function App() {
  const [isAuthenticated, setIsAuthenticated] = useState<boolean | null>(null);
  const [authConfigured, setAuthConfigured] = useState<boolean>(true);

  const [jobs, setJobs] = useState<JobPosting[]>([]);
  const [activeJob, setActiveJob] = useState<JobPosting | null>(null);
  const [resumes, setResumes] = useState<Resume[]>([]);
  const [activeTab, setActiveTab] = useState<'jobs' | 'intake' | 'results'>('jobs');

  const [isJobModalOpen, setIsJobModalOpen] = useState(false);
  const [editingJob, setEditingJob] = useState<JobPosting | null>(null);
  const [inspectingResume, setInspectingResume] = useState<Resume | null>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [isScreening, setIsScreening] = useState(false);
  const [screeningProgress, setScreeningProgress] = useState<ScreeningProgress | null>(null);
  const [quotaPause, setQuotaPause] = useState<QuotaPauseInfo | null>(null);
  const [notification, setNotification] = useState<{ message: string; type: 'success' | 'error' } | null>(
    null
  );
  const [uploadFailureReport, setUploadFailureReport] = useState<UploadOutcomeReport | null>(null);

  const showNotification = (message: any, type: 'success' | 'error' = 'success') => {
    let cleanMessage = 'Action completed';
    if (typeof message === 'string') {
      cleanMessage = message;
    } else if (message instanceof Error) {
      cleanMessage = message.message;
    } else if (message && typeof message === 'object' && typeof message.message === 'string') {
      cleanMessage = message.message;
    } else if (message !== null && message !== undefined) {
      try {
        cleanMessage = String(message);
      } catch {
        cleanMessage = 'Notification received';
      }
    }
    setNotification({ message: cleanMessage, type });
    setTimeout(() => {
      setNotification((curr) => (curr?.message === cleanMessage ? null : curr));
    }, 5500);
  };

  // Check auth session on startup
  useEffect(() => {
    const verifyAuth = async () => {
      try {
        const status = await api.checkAuth();
        setAuthConfigured(status.configured);
        setIsAuthenticated(status.authenticated);
      } catch {
        setIsAuthenticated(false);
      }
    };
    verifyAuth();
  }, []);

  // Fetch all jobs
  const fetchJobs = useCallback(
    async (selectJobId?: string) => {
      try {
        setIsLoading(true);
        const data = await api.getJobs();
        setJobs(data);

        if (selectJobId) {
          const found = data.find((j) => j.id === selectJobId);
          if (found) {
            await loadJobDetails(found);
          }
        } else if (activeJob) {
          const updated = data.find((j) => j.id === activeJob.id);
          if (updated) {
            setActiveJob(updated);
          }
        }
      } catch (err: any) {
        if (err?.message === 'AUTH_REQUIRED') {
          setIsAuthenticated(false);
          return;
        }
        console.error('Error fetching jobs:', err);
        showNotification(err?.message || 'Failed to fetch job postings', 'error');
      } finally {
        setIsLoading(false);
      }
    },
    [activeJob?.id]
  );

  useEffect(() => {
    if (isAuthenticated) {
      fetchJobs();
    }
  }, [isAuthenticated]);

  const handleUnlock = async (password: string) => {
    await api.login(password);
    setIsAuthenticated(true);
    showNotification('Access granted. Welcome to Okos TalentIQ.');
  };

  const handleLogout = async () => {
    await api.logout();
    setIsAuthenticated(false);
    setActiveJob(null);
    setResumes([]);
    showNotification('Recruitment workspace locked.');
  };

  // Load single job and its resumes
  const loadJobDetails = async (job: JobPosting, targetTab?: 'intake' | 'results') => {
    try {
      setIsLoading(true);
      const data = await api.getJob(job.id);
      setActiveJob(data.job);
      setResumes(data.resumes);

      // Keep inspectingResume in sync if open
      setInspectingResume((curr) => {
        if (!curr) return null;
        return data.resumes.find((r) => r.id === curr.id) || null;
      });

      if (targetTab) {
        setActiveTab(targetTab);
      } else {
        const hasAnyResults = data.resumes.some(
          (r) =>
            r.assessment_status === 'current' ||
            r.assessment_status === 'outdated' ||
            r.assessment_status === 'legacy' ||
            r.assessment_status === 'failed' ||
            r.assessment_status === 'incomplete'
        );
        setActiveTab(hasAnyResults ? 'results' : 'intake');
      }
    } catch (err: any) {
      if (err?.message === 'AUTH_REQUIRED') {
        setIsAuthenticated(false);
        return;
      }
      console.error('Error loading job details:', err);
      showNotification(err?.message || 'Failed to load resumes for this job', 'error');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSelectJob = (job: JobPosting | null, targetTab?: 'intake' | 'results') => {
    if (!job) {
      setActiveJob(null);
      setResumes([]);
      setActiveTab('jobs');
    } else {
      loadJobDetails(job, targetTab);
    }
  };

  // Job CRUD
  const handleSaveJob = async (input: CreateJobInput) => {
    try {
      if (editingJob) {
        const updated = await api.updateJob(editingJob.id, input);
        if (updated.criteriaChanged && (updated.markedOutdated || 0) > 0) {
          showNotification(
            `Updated "${updated.title}". ${updated.markedOutdated} prior assessment(s) marked outdated for re-screening.`
          );
        } else {
          showNotification(`Updated "${updated.title}" successfully.`);
        }
        await fetchJobs(updated.id);
      } else {
        const created = await api.createJob(input);
        showNotification(`Created job posting "${created.title}".`);
        await fetchJobs(created.id);
        setActiveTab('intake');
      }
      setEditingJob(null);
    } catch (err: any) {
      if (err?.message === 'AUTH_REQUIRED') {
        setIsAuthenticated(false);
        return;
      }
      showNotification(err?.message || 'Failed to save job posting', 'error');
      throw err;
    }
  };

  const handleDeleteJob = async (jobId: string) => {
    try {
      await api.deleteJob(jobId);
      showNotification('Job posting and associated resumes deleted.');
      if (activeJob?.id === jobId) {
        setActiveJob(null);
        setResumes([]);
        setActiveTab('jobs');
      }
      await fetchJobs();
    } catch (err: any) {
      if (err?.message === 'AUTH_REQUIRED') {
        setIsAuthenticated(false);
        return;
      }
      showNotification(err?.message || 'Failed to delete job', 'error');
    }
  };

  // Resumes upload & paste
  const handleUploadFiles = async (files: File[]) => {
    if (!activeJob) return;
    try {
      const result = await api.uploadResumes(activeJob.id, files);

      setUploadFailureReport({
        successful: result.successful,
        totalUploaded: result.totalUploaded,
        errors: result.errors || [],
        outcomes: result.outcomes || [],
      });

      const incompleteCount = (result.outcomes || []).filter(
        (o) => o.outcome === 'flagged_incomplete'
      ).length;
      const ocrCount = (result.outcomes || []).filter((o) => o.outcome === 'added_with_ocr').length;

      let msg = `Uploaded ${result.added.length} of ${result.totalUploaded} resume(s).`;
      if (ocrCount > 0) msg += ` ${ocrCount} extracted with OCR.`;
      if (incompleteCount > 0) msg += ` ${incompleteCount} flagged incomplete.`;
      if (result.errors && result.errors.length > 0) {
        msg += ` ${result.errors.length} failed — see batch report.`;
      }
      showNotification(msg, result.errors.length > 0 ? 'error' : 'success');

      await loadJobDetails(activeJob, 'intake');
      await fetchJobs();
      return result;
    } catch (err: any) {
      if (err?.message === 'AUTH_REQUIRED') {
        setIsAuthenticated(false);
        return;
      }
      showNotification(err?.message || 'Upload failed', 'error');
      throw err;
    }
  };

  const handlePasteResume = async (name: string, text: string) => {
    if (!activeJob) return;
    try {
      const resume = await api.pasteResume(activeJob.id, name, text);
      if (resume.duplicate_warning) {
        showNotification(`Saved ${resume.candidate_name}. Note: ${resume.duplicate_warning}`);
      } else {
        showNotification(`Saved candidate profile for ${resume.candidate_name}.`);
      }
      await loadJobDetails(activeJob, 'intake');
      await fetchJobs();
    } catch (err: any) {
      if (err?.message === 'AUTH_REQUIRED') {
        setIsAuthenticated(false);
        return;
      }
      showNotification(err?.message || 'Failed to save pasted resume', 'error');
    }
  };

  // Screening with live streaming progress
  const handleScreenResumes = async (
    options?: { rescreenAll?: boolean; resumeIds?: string[] } | any
  ) => {
    if (!activeJob) return;
    try {
      setIsScreening(true);
      setQuotaPause(null);
      setScreeningProgress({ screened: 0, total: 1, succeeded: 0, failed: 0 });

      const safeOptions: { rescreenAll?: boolean; resumeIds?: string[] } = {};
      if (
        options &&
        typeof options === 'object' &&
        !('nativeEvent' in options) &&
        !('target' in options)
      ) {
        if (typeof options.rescreenAll === 'boolean') safeOptions.rescreenAll = options.rescreenAll;
        if (Array.isArray(options.resumeIds)) safeOptions.resumeIds = options.resumeIds;
      }

      const res = await api.screenResumesStream(activeJob.id, safeOptions, (progress) => {
        setScreeningProgress(progress);
        if (progress.paused && progress.pauseReason) {
          setQuotaPause({
            reason: progress.pauseReason,
            code: progress.pauseCode || null,
            quotaScope: progress.quotaScope || null,
            retryAfterSeconds: progress.retryAfterSeconds ?? null,
            resumeAt: progress.resumeAt ?? null,
          });
        }
      });

      if (res.paused && res.pauseReason) {
        setQuotaPause({
          reason: res.pauseReason,
          code: res.pauseCode || null,
          quotaScope: res.quotaScope || null,
          retryAfterSeconds: res.retryAfterSeconds ?? null,
          resumeAt: res.resumeAt ?? null,
        });
        showNotification(res.pauseReason, 'error');
      } else if (res.failedCount > 0 && res.succeededCount === 0) {
        showNotification(
          `Screening failed for ${res.failedCount} resume(s). Candidate(s) left unscored — check Gemini connection and retry.`,
          'error'
        );
      } else if (res.failedCount > 0) {
        showNotification(
          `Screening finished: ${res.succeededCount} scored, ${res.failedCount} failed (unscored — retry available).`,
          'error'
        );
      } else {
        showNotification(`Screening complete! Scored ${res.succeededCount} resume(s) with verified evidence.`);
      }

      await loadJobDetails(activeJob, 'results');
      await fetchJobs();
    } catch (err: any) {
      if (err?.message === 'AUTH_REQUIRED') {
        setIsAuthenticated(false);
        return;
      }
      const errMsg = typeof err?.message === 'string' ? err.message : 'Screening failed';
      console.error('Screening error:', errMsg);
      showNotification(errMsg, 'error');
    } finally {
      setIsScreening(false);
      setScreeningProgress(null);
    }
  };

  const handleRetryResumeOcr = async (resumeId: string) => {
    try {
      const result = await api.retryResumeOcr(resumeId);
      if (result.success) {
        showNotification(`OCR succeeded for ${result.resume.candidate_name}. Ready to screen.`);
      } else {
        showNotification(
          `OCR still missing page(s) ${result.missingPages.join(', ')}. Consider supplying replacement text.`,
          'error'
        );
      }
      if (activeJob) {
        await loadJobDetails(activeJob, activeTab === 'results' ? 'results' : 'intake');
        await fetchJobs();
      }
    } catch (err: any) {
      if (err?.message === 'AUTH_REQUIRED') {
        setIsAuthenticated(false);
        return;
      }
      showNotification(err?.message || 'OCR retry failed', 'error');
      throw err;
    }
  };

  const handleReplaceResumeText = async (resumeId: string, text: string) => {
    try {
      const result = await api.replaceResumeText(resumeId, text);
      showNotification(`Saved replacement text for ${result.resume.candidate_name}. Ready to screen.`);
      if (activeJob) {
        await loadJobDetails(activeJob, activeTab === 'results' ? 'results' : 'intake');
        await fetchJobs();
      }
    } catch (err: any) {
      if (err?.message === 'AUTH_REQUIRED') {
        setIsAuthenticated(false);
        return;
      }
      showNotification(err?.message || 'Failed to save replacement text', 'error');
      throw err;
    }
  };

  // Shortlist toggle
  const handleToggleShortlist = async (resumeId: string, current: boolean) => {
    try {
      const updated = await api.toggleShortlist(resumeId, !current);
      setResumes((prev) =>
        prev.map((r) => (r.id === resumeId ? { ...r, is_shortlisted: updated.is_shortlisted } : r))
      );
      if (inspectingResume?.id === resumeId) {
        setInspectingResume((curr) =>
          curr ? { ...curr, is_shortlisted: updated.is_shortlisted } : null
        );
      }
      if (activeJob) {
        const diff = updated.is_shortlisted ? 1 : -1;
        setActiveJob((prev) =>
          prev
            ? {
                ...prev,
                shortlisted_resumes: Math.max(0, (prev.shortlisted_resumes || 0) + diff),
              }
            : null
        );
      }
    } catch (err: any) {
      if (err?.message === 'AUTH_REQUIRED') {
        setIsAuthenticated(false);
        return;
      }
      showNotification(err?.message || 'Failed to update shortlist status', 'error');
    }
  };

  const handleDeleteResume = async (resumeId: string) => {
    try {
      await api.deleteResume(resumeId);
      setResumes((prev) => prev.filter((r) => r.id !== resumeId));
      if (inspectingResume?.id === resumeId) setInspectingResume(null);
      showNotification('Resume deleted.');
      if (activeJob) {
        await loadJobDetails(activeJob, activeTab === 'results' ? 'results' : 'intake');
        await fetchJobs();
      }
    } catch (err: any) {
      if (err?.message === 'AUTH_REQUIRED') {
        setIsAuthenticated(false);
        return;
      }
      showNotification(err?.message || 'Failed to delete resume', 'error');
    }
  };

  const handleClearAllResumes = async () => {
    if (!activeJob) return;
    try {
      const res = await api.clearAllResumes(activeJob.id);
      setResumes([]);
      setInspectingResume(null);
      showNotification(`Deleted all ${res.count ?? ''} resumes for this job.`);
      await loadJobDetails(activeJob, 'intake');
      await fetchJobs();
    } catch (err: any) {
      if (err?.message === 'AUTH_REQUIRED') {
        setIsAuthenticated(false);
        return;
      }
      showNotification(err?.message || 'Failed to clear resumes', 'error');
    }
  };

  const openEditActiveJob = () => {
    if (!activeJob) return;
    setEditingJob(activeJob);
    setIsJobModalOpen(true);
  };

  // Auth Checking Splash
  if (isAuthenticated === null) {
    return (
      <div className="min-h-screen bg-slate-950 flex flex-col items-center justify-center text-white">
        <Loader2 className="w-8 h-8 animate-spin text-indigo-500 mb-3" />
        <p className="text-xs uppercase tracking-widest text-slate-400 font-semibold">
          Authenticating Workspace...
        </p>
      </div>
    );
  }

  // Access Gate
  if (isAuthenticated === false) {
    return <AccessGate onUnlock={handleUnlock} authConfigured={authConfigured} />;
  }

  return (
    <div className="min-h-screen bg-slate-100/70 text-slate-900 font-sans flex flex-col">
      {/* Toast Notification */}
      {notification && (
        <div className="fixed bottom-5 right-5 z-50 max-w-md">
          <div
            className={`px-4 py-3 rounded-xl shadow-xl border flex items-center space-x-2 text-xs font-semibold ${
              notification.type === 'success'
                ? 'bg-emerald-950 text-emerald-100 border-emerald-800'
                : 'bg-rose-950 text-rose-100 border-rose-800'
            }`}
          >
            {notification.type === 'success' ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            ) : (
              <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
            )}
            <span>{notification.message}</span>
          </div>
        </div>
      )}

      {/* Main Navigation */}
      <Navbar
        jobs={jobs}
        activeJob={activeJob}
        onSelectJob={handleSelectJob}
        onOpenNewJobModal={() => {
          setEditingJob(null);
          setIsJobModalOpen(true);
        }}
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        onLogout={handleLogout}
      />

      {/* Upload Failures Global Warning (if user switched away from intake tab) */}
      {uploadFailureReport && uploadFailureReport.errors.length > 0 && activeTab !== 'intake' && (
        <div className="bg-amber-500 text-slate-950 px-4 py-2 text-xs font-semibold flex items-center justify-between shadow-md">
          <div className="flex items-center space-x-2">
            <AlertTriangle className="w-4 h-4 text-slate-950 shrink-0" />
            <span>
              Upload Notice: {uploadFailureReport.successful} of {uploadFailureReport.totalUploaded} files added ({uploadFailureReport.errors.length} failed).
            </span>
          </div>
          <div className="flex items-center space-x-3">
            <button
              onClick={() => setActiveTab('intake')}
              className="underline hover:text-white font-bold transition"
            >
              View Batch Report
            </button>
            <button
              onClick={() => setUploadFailureReport(null)}
              className="p-1 hover:bg-amber-600 rounded text-slate-950 transition"
              title="Dismiss alert"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      )}

      {/* Body Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">
        {isLoading && jobs.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-24 text-slate-500 space-y-3">
            <Loader2 className="w-8 h-8 animate-spin text-indigo-600" />
            <p className="text-sm font-medium">Loading Okos TalentIQ workspace...</p>
          </div>
        ) : activeTab === 'jobs' || !activeJob ? (
          <JobDashboard
            jobs={jobs}
            onSelectJob={handleSelectJob}
            onOpenNewJobModal={() => {
              setEditingJob(null);
              setIsJobModalOpen(true);
            }}
            onEditJob={(job) => {
              setEditingJob(job);
              setIsJobModalOpen(true);
            }}
            onDeleteJob={handleDeleteJob}
          />
        ) : activeTab === 'intake' ? (
          <ResumeIntake
            job={activeJob}
            resumes={resumes}
            onUploadFiles={handleUploadFiles}
            onPasteResume={handlePasteResume}
            onScreenResumes={handleScreenResumes}
            onRetryOcr={handleRetryResumeOcr}
            onInspectResume={(resume) => setInspectingResume(resume)}
            onDeleteResume={handleDeleteResume}
            onClearAllResumes={handleClearAllResumes}
            onNavigateToResults={() => setActiveTab('results')}
            onEditJob={openEditActiveJob}
            isScreening={isScreening}
            screeningProgress={screeningProgress}
            uploadFailureReport={uploadFailureReport}
            onDismissUploadFailureReport={() => setUploadFailureReport(null)}
          />
        ) : (
          <ScreeningResults
            job={activeJob}
            resumes={resumes}
            onToggleShortlist={handleToggleShortlist}
            onScreenResumes={handleScreenResumes}
            onRetryOcr={handleRetryResumeOcr}
            onInspectResume={(resume) => setInspectingResume(resume)}
            onNavigateToIntake={() => setActiveTab('intake')}
            onEditJob={openEditActiveJob}
            isScreening={isScreening}
            screeningProgress={screeningProgress}
            quotaPause={quotaPause}
            onDismissQuotaPause={() => setQuotaPause(null)}
          />
        )}
      </main>

      {/* Create / Edit Job Modal */}
      <JobFormModal
        isOpen={isJobModalOpen}
        onClose={() => {
          setIsJobModalOpen(false);
          setEditingJob(null);
        }}
        onSubmit={handleSaveJob}
        initialJob={editingJob}
      />

      {/* Resume Dossier & Evidence Breakdown Modal */}
      {activeJob && (
        <ResumeDetailModal
          resume={inspectingResume}
          job={activeJob}
          onClose={() => setInspectingResume(null)}
          onToggleShortlist={handleToggleShortlist}
          onRetryResume={(resumeId) => handleScreenResumes({ resumeIds: [resumeId] })}
          onRetryOcr={handleRetryResumeOcr}
          onReplaceText={handleReplaceResumeText}
          isScreening={isScreening}
        />
      )}

      {/* Footer */}
      <footer className="bg-white border-t border-slate-200 py-4 text-center text-xs text-slate-500">
        <p>
          Okos TalentIQ — Explainable Recruitment &amp; Resume Screening Platform • Powered by Gemini &amp; SQLite
        </p>
      </footer>
    </div>
  );
}
