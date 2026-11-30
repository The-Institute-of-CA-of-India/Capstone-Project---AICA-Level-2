import React, { useState } from 'react';
import {
  Briefcase,
  Users,
  FileCheck2,
  Calendar,
  ArrowRight,
  Building2,
  Trash2,
  Edit3,
  Star,
  PlusCircle,
  Search,
  Sparkles,
  MapPin,
  AlertTriangle,
  ShieldCheck,
} from 'lucide-react';
import { JobPosting } from '../types';

interface JobDashboardProps {
  jobs: JobPosting[];
  onSelectJob: (job: JobPosting, targetTab?: 'intake' | 'results') => void;
  onOpenNewJobModal: () => void;
  onEditJob: (job: JobPosting) => void;
  onDeleteJob: (jobId: string) => Promise<void>;
}

export const JobDashboard: React.FC<JobDashboardProps> = ({
  jobs,
  onSelectJob,
  onOpenNewJobModal,
  onEditJob,
  onDeleteJob,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [confirmDeleteJob, setConfirmDeleteJob] = useState<{ id: string; title: string } | null>(null);

  const filteredJobs = jobs.filter((job) => {
    const q = searchTerm.toLowerCase();
    return (
      job.title.toLowerCase().includes(q) ||
      (job.client_name && job.client_name.toLowerCase().includes(q)) ||
      (job.location_city && job.location_city.toLowerCase().includes(q)) ||
      job.description.toLowerCase().includes(q)
    );
  });

  const totalResumes = jobs.reduce((acc, j) => acc + (j.total_resumes || 0), 0);
  const totalCurrentScreened = jobs.reduce(
    (acc, j) => acc + (j.current_screened_resumes ?? j.screened_resumes ?? 0),
    0
  );
  const totalShortlisted = jobs.reduce((acc, j) => acc + (j.shortlisted_resumes || 0), 0);

  const executeDelete = async () => {
    if (!confirmDeleteJob) return;
    setDeletingId(confirmDeleteJob.id);
    try {
      await onDeleteJob(confirmDeleteJob.id);
      setConfirmDeleteJob(null);
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Banner & Metrics */}
      <div className="bg-gradient-to-r from-slate-900 via-indigo-950 to-slate-900 rounded-2xl p-6 sm:p-8 text-white shadow-xl relative overflow-hidden border border-slate-800">
        <div className="absolute right-0 top-0 bottom-0 w-1/3 opacity-10 bg-[radial-gradient(circle_at_center,_var(--tw-gradient-stops))] from-indigo-400 to-transparent pointer-events-none" />

        <div className="max-w-3xl">
          <div className="inline-flex items-center space-x-2 bg-indigo-500/20 text-indigo-300 text-xs px-3 py-1 rounded-full font-medium mb-3 border border-indigo-500/30">
            <Sparkles className="w-3.5 h-3.5" />
            <span>Explainable Recruitment & Resume Screener</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">
            Recruitment Dashboard & Active Postings
          </h1>
          <p className="mt-2 text-slate-300 text-xs sm:text-sm leading-relaxed">
            Paste any job description, extract structured criteria with Gemini, upload PDF or Word résumés in bulk, and review evidence-backed match scores with separate mandatory eligibility and location checks.
          </p>
        </div>

        {/* Aggregate Stats */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 sm:gap-4 mt-6 pt-6 border-t border-slate-800">
          <div className="bg-slate-800/60 p-3 rounded-xl border border-slate-700/60">
            <div className="flex items-center space-x-2 text-slate-400 text-xs mb-1">
              <Briefcase className="w-4 h-4 text-indigo-400" />
              <span>Job Postings</span>
            </div>
            <div className="text-xl sm:text-2xl font-bold text-white">{jobs.length}</div>
            <div className="text-[11px] text-slate-400">Open for intake</div>
          </div>

          <div className="bg-slate-800/60 p-3 rounded-xl border border-slate-700/60">
            <div className="flex items-center space-x-2 text-slate-400 text-xs mb-1">
              <Users className="w-4 h-4 text-blue-400" />
              <span>Total Resumes</span>
            </div>
            <div className="text-xl sm:text-2xl font-bold text-white">{totalResumes}</div>
            <div className="text-[11px] text-slate-400">Stored in SQLite</div>
          </div>

          <div className="bg-slate-800/60 p-3 rounded-xl border border-slate-700/60">
            <div className="flex items-center space-x-2 text-slate-400 text-xs mb-1">
              <FileCheck2 className="w-4 h-4 text-emerald-400" />
              <span>Current Scores</span>
            </div>
            <div className="text-xl sm:text-2xl font-bold text-emerald-300">{totalCurrentScreened}</div>
            <div className="text-[11px] text-emerald-400/80">Evidence-verified</div>
          </div>

          <div className="bg-slate-800/60 p-3 rounded-xl border border-slate-700/60">
            <div className="flex items-center space-x-2 text-slate-400 text-xs mb-1">
              <Star className="w-4 h-4 text-amber-400" />
              <span>Shortlisted</span>
            </div>
            <div className="text-xl sm:text-2xl font-bold text-amber-300">{totalShortlisted}</div>
            <div className="text-[11px] text-amber-400/80">Recruiter selected</div>
          </div>
        </div>
      </div>

      {/* Control Bar: Search & New Job */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-md">
          <Search className="w-4 h-4 absolute left-3 top-3 text-slate-400" />
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Search job titles, clients, cities..."
            className="w-full pl-9 pr-4 py-2 text-xs sm:text-sm bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500 shadow-xs"
          />
        </div>

        <button
          onClick={onOpenNewJobModal}
          className="inline-flex items-center justify-center space-x-2 bg-indigo-600 hover:bg-indigo-700 text-white text-xs sm:text-sm font-semibold px-4 py-2.5 rounded-xl shadow-sm transition active:scale-95"
        >
          <PlusCircle className="w-4 h-4" />
          <span>Create New Job Posting</span>
        </button>
      </div>

      {/* Job Postings Grid */}
      {filteredJobs.length === 0 ? (
        <div className="bg-white rounded-2xl border border-dashed border-slate-300 p-12 text-center max-w-xl mx-auto my-8">
          <div className="w-12 h-12 bg-indigo-50 text-indigo-600 rounded-xl flex items-center justify-center mx-auto mb-4">
            <Briefcase className="w-6 h-6" />
          </div>
          <h3 className="text-base font-bold text-slate-800">No Job Postings Found</h3>
          <p className="text-xs text-slate-500 mt-1 mb-6">
            {searchTerm
              ? 'No postings match your search term. Try resetting your query.'
              : 'Get started by pasting a job description to extract screening criteria and evaluate candidates.'}
          </p>
          <button
            onClick={onOpenNewJobModal}
            className="inline-flex items-center space-x-2 bg-indigo-600 text-white text-xs font-semibold px-4 py-2 rounded-lg hover:bg-indigo-700 transition"
          >
            <PlusCircle className="w-4 h-4" />
            <span>Create Job Posting</span>
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {filteredJobs.map((job) => {
            const currentScreened = job.current_screened_resumes ?? job.screened_resumes ?? 0;
            const outdatedCount = job.outdated_resumes || 0;
            const failedCount = job.failed_resumes || 0;
            const hasAnyResults = currentScreened > 0 || outdatedCount > 0 || failedCount > 0;
            const mandatoryCount = (job.criteria?.qualifications || []).filter(
              (q) => q.requirementType === 'mandatory'
            ).length;
            const skillLabels =
              job.criteria?.skills?.length > 0
                ? job.criteria.skills.map((s) => s.name)
                : job.ideal_skills || [];

            return (
              <div
                key={job.id}
                className="bg-white rounded-2xl border border-slate-200 shadow-xs hover:shadow-md transition flex flex-col justify-between overflow-hidden group"
              >
                {/* Card Top */}
                <div className="p-5">
                  {/* Status & Client Badge */}
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="inline-flex items-center text-[10px] font-semibold uppercase tracking-wider bg-emerald-50 text-emerald-700 px-2 py-0.5 rounded-full border border-emerald-200">
                        Open
                      </span>
                      {job.location_enabled && job.location_city && (
                        <span className="inline-flex items-center text-[10px] font-semibold bg-indigo-50 text-indigo-700 px-2 py-0.5 rounded-full border border-indigo-200">
                          <MapPin className="w-2.5 h-2.5 mr-0.5" />
                          {job.location_city}
                        </span>
                      )}
                    </div>

                    {job.client_name && (
                      <span className="inline-flex items-center text-[11px] text-slate-500 bg-slate-100 px-2 py-0.5 rounded font-medium truncate max-w-[140px]">
                        <Building2 className="w-3 h-3 mr-1 text-slate-400 shrink-0" />
                        <span className="truncate">{job.client_name}</span>
                      </span>
                    )}
                  </div>

                  {/* Title */}
                  <h3
                    onClick={() => onSelectJob(job, 'intake')}
                    className="font-bold text-base text-slate-900 group-hover:text-indigo-600 transition cursor-pointer line-clamp-2"
                  >
                    {job.title}
                  </h3>

                  {/* Date & Criteria Version */}
                  <div className="flex items-center justify-between text-[11px] text-slate-400 mt-1 mb-3">
                    <span className="flex items-center">
                      <Calendar className="w-3 h-3 mr-1" />
                      {new Date(job.created_at).toLocaleDateString('en-US', {
                        month: 'short',
                        day: 'numeric',
                        year: 'numeric',
                      })}
                    </span>
                    <span className="text-[10px] font-medium text-slate-500">
                      Criteria v{job.criteria_version || 1}
                    </span>
                  </div>

                  {/* Description preview */}
                  <p className="text-xs text-slate-600 line-clamp-2 leading-relaxed mb-4">
                    {job.description}
                  </p>

                  {/* Target Profile Tags */}
                  <div className="space-y-1.5 pt-3 border-t border-slate-100 text-xs">
                    {mandatoryCount > 0 && (
                      <div className="flex items-center text-[11px] text-indigo-700 font-medium">
                        <ShieldCheck className="w-3.5 h-3.5 mr-1 shrink-0" />
                        <span>
                          {mandatoryCount} mandatory qualification rule{mandatoryCount > 1 ? 's' : ''}
                        </span>
                      </div>
                    )}
                    {job.experience_range && (
                      <div className="flex items-center text-[11px] text-slate-500">
                        <span className="w-20 text-slate-400 shrink-0">Experience:</span>
                        <span className="font-medium text-slate-800 truncate">{job.experience_range}</span>
                      </div>
                    )}
                    {job.qualifications && (
                      <div className="flex items-center text-[11px] text-slate-500">
                        <span className="w-20 text-slate-400 shrink-0">Qualification:</span>
                        <span className="font-medium text-slate-800 truncate">{job.qualifications}</span>
                      </div>
                    )}
                  </div>

                  {/* Skill Chips */}
                  {skillLabels.length > 0 && (
                    <div className="flex flex-wrap gap-1 mt-3">
                      {skillLabels.slice(0, 3).map((skill, i) => (
                        <span
                          key={i}
                          className="text-[10px] bg-slate-100 text-slate-600 font-medium px-2 py-0.5 rounded"
                        >
                          {skill}
                        </span>
                      ))}
                      {skillLabels.length > 3 && (
                        <span className="text-[10px] text-slate-400 self-center">
                          +{skillLabels.length - 3} more
                        </span>
                      )}
                    </div>
                  )}

                  {/* Outdated / Failed Attention Notice */}
                  {(outdatedCount > 0 || failedCount > 0) && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {outdatedCount > 0 && (
                        <span className="inline-flex items-center text-[10px] font-semibold bg-amber-50 text-amber-800 border border-amber-200 px-2 py-0.5 rounded">
                          <AlertTriangle className="w-3 h-3 mr-1" />
                          {outdatedCount} outdated/previous
                        </span>
                      )}
                      {failedCount > 0 && (
                        <span className="inline-flex items-center text-[10px] font-semibold bg-rose-50 text-rose-700 border border-rose-200 px-2 py-0.5 rounded">
                          {failedCount} failed (unscored)
                        </span>
                      )}
                    </div>
                  )}
                </div>

                {/* Card Bottom / Metrics & Action */}
                <div className="bg-slate-50/80 px-5 py-3.5 border-t border-slate-100">
                  <div className="flex items-center justify-between mb-3 text-xs">
                    <div className="flex items-center space-x-3">
                      <div>
                        <span className="text-[10px] uppercase text-slate-400 block font-semibold">Resumes</span>
                        <strong className="text-sm font-bold text-slate-800">{job.total_resumes || 0}</strong>
                      </div>
                      <div className="border-l border-slate-200 pl-3">
                        <span className="text-[10px] uppercase text-slate-400 block font-semibold">Current</span>
                        <strong className="text-sm font-bold text-emerald-600">{currentScreened}</strong>
                      </div>
                      <div className="border-l border-slate-200 pl-3">
                        <span className="text-[10px] uppercase text-slate-400 block font-semibold">Shortlist</span>
                        <strong className="text-sm font-bold text-indigo-600">{job.shortlisted_resumes || 0}</strong>
                      </div>
                    </div>

                    {job.top_score !== null && job.top_score !== undefined && (
                      <div className="text-right">
                        <span className="text-[10px] uppercase text-slate-400 block font-semibold">Top Score</span>
                        <span className="text-xs font-extrabold text-amber-700 bg-amber-50 px-1.5 py-0.5 rounded border border-amber-200">
                          {job.top_score}%
                        </span>
                      </div>
                    )}
                  </div>

                  {/* Actions Bar */}
                  <div className="flex items-center justify-between pt-2 border-t border-slate-200/60">
                    <div className="flex items-center space-x-1">
                      <button
                        onClick={() => onEditJob(job)}
                        className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-200/50 rounded-md transition"
                        title="Edit posting & criteria"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={() => setConfirmDeleteJob({ id: job.id, title: job.title })}
                        disabled={deletingId === job.id}
                        className="p-1.5 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-md transition"
                        title="Delete posting"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>

                    <div className="flex items-center space-x-2">
                      <button
                        onClick={() => onSelectJob(job, 'intake')}
                        className="text-xs text-indigo-600 hover:text-indigo-800 font-semibold px-2.5 py-1.5 rounded-lg hover:bg-indigo-50 transition"
                      >
                        + Intake Resumes
                      </button>

                      <button
                        onClick={() => onSelectJob(job, 'results')}
                        className="inline-flex items-center space-x-1 bg-slate-900 hover:bg-indigo-600 text-white text-xs font-semibold px-3 py-1.5 rounded-lg transition shadow-xs"
                      >
                        <span>{hasAnyResults ? 'Results' : 'Manage'}</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Delete Job Confirmation Modal */}
      {confirmDeleteJob && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-200">
            <h3 className="text-base font-bold text-slate-900">Delete Job Posting</h3>
            <p className="text-xs text-slate-600 mt-2 leading-relaxed">
              Delete <strong className="text-slate-900">&ldquo;{confirmDeleteJob.title}&rdquo;</strong> and all its uploaded resumes? This cannot be undone.
            </p>
            <div className="flex items-center justify-end space-x-2 mt-5">
              <button
                type="button"
                onClick={() => setConfirmDeleteJob(null)}
                disabled={Boolean(deletingId)}
                className="text-xs font-semibold px-3.5 py-2 rounded-lg border border-slate-300 text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={executeDelete}
                disabled={Boolean(deletingId)}
                className="text-xs font-bold px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white disabled:opacity-50"
              >
                {deletingId ? 'Deleting...' : 'Delete Posting'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
