import React, { useState, useEffect, useMemo } from 'react';
import {
  X,
  Sparkles,
  Building2,
  Award,
  Clock,
  MapPin,
  Plus,
  Trash2,
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Briefcase,
  ChevronDown,
  ChevronUp,
  Scale,
} from 'lucide-react';
import {
  JobPosting,
  CreateJobInput,
  JobCriteria,
  SkillCriterion,
  ResponsibilityCriterion,
  ExperienceCriterion,
  QualificationGroup,
  LocationPreference,
  CriteriaConflict,
  CriterionPriority,
  QualificationRequirementType,
  QualificationMatchMode,
} from '../types';
import { CA_JOB_TEMPLATES } from '../data/templates';
import { api } from '../services/api';
import { applyConflictResolution } from '../utils/criteriaConflicts';

interface JobFormModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (data: CreateJobInput) => Promise<void>;
  initialJob?: JobPosting | null;
}

const COMMON_CA_SKILLS = [
  'Statutory Audit',
  'Internal Audit',
  'Ind AS Conversion',
  'CARO 2020 Reporting',
  'Internal Financial Controls (IFC)',
  'Tax Audit (Form 3CD)',
  'Corporate Tax (ITR-6)',
  'GST Filings (GSTR-9/9C)',
  'Transfer Pricing (Form 3CEB)',
  'ROC / MCA Compliance',
  'SAP FICO',
  'Tally Prime',
];

function makeId(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
}

function createBlankCriteria(): JobCriteria {
  return {
    version: 1,
    confirmed: false,
    skills: [],
    responsibilities: [],
    experienceRequirements: [],
    qualifications: [],
    location: {
      enabled: false,
      jobCity: '',
      nearbyCities: [],
    },
  };
}

function computePreviewWeights(criteria: JobCriteria) {
  const skillsActive = criteria.skills.length > 0;
  const respExpActive = criteria.responsibilities.length > 0 || criteria.experienceRequirements.length > 0;
  const qualActive = criteria.qualifications.some((q) => q.items.length > 0);
  const locActive = Boolean(criteria.location.enabled && criteria.location.jobCity.trim());

  const base = {
    skills: skillsActive ? 35 : 0,
    respExp: respExpActive ? 30 : 0,
    qual: qualActive ? 25 : 0,
    loc: locActive ? 10 : 0,
  };
  const sum = base.skills + base.respExp + base.qual + base.loc;
  if (sum <= 0) {
    return { skills: 0, respExp: 0, qual: 0, loc: 0, activeCount: 0 };
  }
  const factor = 100 / sum;
  return {
    skills: Math.round(base.skills * factor * 10) / 10,
    respExp: Math.round(base.respExp * factor * 10) / 10,
    qual: Math.round(base.qual * factor * 10) / 10,
    loc: Math.round(base.loc * factor * 10) / 10,
    activeCount: [skillsActive, respExpActive, qualActive, locActive].filter(Boolean).length,
  };
}

export const JobFormModal: React.FC<JobFormModalProps> = ({
  isOpen,
  onClose,
  onSubmit,
  initialJob,
}) => {
  const [title, setTitle] = useState('');
  const [clientName, setClientName] = useState('');
  const [description, setDescription] = useState('');
  const [mustHaves, setMustHaves] = useState('');
  const [criteria, setCriteria] = useState<JobCriteria>(createBlankCriteria());
  const [conflicts, setConflicts] = useState<CriteriaConflict[]>([]);

  // Inline add inputs
  const [newSkillName, setNewSkillName] = useState('');
  const [newSkillPriority, setNewSkillPriority] = useState<CriterionPriority>('required');
  const [showCaSkillChips, setShowCaSkillChips] = useState(false);

  const [newRespText, setNewRespText] = useState('');
  const [newRespPriority, setNewRespPriority] = useState<CriterionPriority>('required');

  const [newExpText, setNewExpText] = useState('');
  const [newExpPriority, setNewExpPriority] = useState<CriterionPriority>('required');

  const [newQualItems, setNewQualItems] = useState('');
  const [newQualReqType, setNewQualReqType] = useState<QualificationRequirementType>('mandatory');
  const [newQualMatchMode, setNewQualMatchMode] = useState<QualificationMatchMode>('any_one_of');

  const [newNearbyCity, setNewNearbyCity] = useState('');

  // Async states
  const [isExtracting, setIsExtracting] = useState(false);
  const [extractInfo, setExtractInfo] = useState<string | null>(null);
  const [extractError, setExtractError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;

    if (initialJob) {
      setTitle(initialJob.title || '');
      setClientName(initialJob.client_name || '');
      setDescription(initialJob.description || '');
      setMustHaves(initialJob.must_haves || '');

      const existingCriteria: JobCriteria = initialJob.criteria
        ? {
            version: initialJob.criteria.version || initialJob.criteria_version || 1,
            confirmed: Boolean(initialJob.criteria.confirmed ?? initialJob.criteria_confirmed),
            skills: [...(initialJob.criteria.skills || [])],
            responsibilities: [...(initialJob.criteria.responsibilities || [])],
            experienceRequirements: [...(initialJob.criteria.experienceRequirements || [])],
            qualifications: (initialJob.criteria.qualifications || []).map((g) => ({
              ...g,
              items: [...(g.items || [])],
            })),
            location: {
              enabled: Boolean(initialJob.criteria.location?.enabled ?? initialJob.location_enabled),
              jobCity: initialJob.criteria.location?.jobCity ?? initialJob.location_city ?? '',
              nearbyCities: [
                ...(initialJob.criteria.location?.nearbyCities ?? initialJob.location_nearby ?? []),
              ],
            },
          }
        : createBlankCriteria();

      setCriteria(existingCriteria);
    } else {
      // Strictly blank defaults — zero preselected CA, audit, or experience criteria
      setTitle('');
      setClientName('');
      setDescription('');
      setMustHaves('');
      setCriteria(createBlankCriteria());
    }

    setConflicts([]);
    setExtractInfo(null);
    setExtractError(null);
    setError(null);
    setNewSkillName('');
    setNewRespText('');
    setNewExpText('');
    setNewQualItems('');
    setNewNearbyCity('');
    setShowCaSkillChips(false);
  }, [initialJob, isOpen]);

  const weightsPreview = useMemo(() => computePreviewWeights(criteria), [criteria]);
  const unresolvedConflicts = conflicts.filter((c) => !c.resolved);

  const applyTemplate = (templateIndex: number) => {
    const tmpl = CA_JOB_TEMPLATES[templateIndex];
    if (!tmpl) return;

    setTitle(tmpl.title);
    setClientName(tmpl.clientName || '');
    setDescription(tmpl.description);
    setMustHaves(tmpl.mustHaves || '');

    const qualItems = (tmpl.qualifications || '')
      .split(/\s*(?:\/|\bor\b)\s*/i)
      .map((s) => s.trim())
      .filter(Boolean);

    const templateCriteria: JobCriteria = {
      version: criteria.version || 1,
      confirmed: false,
      skills: (tmpl.idealSkills || []).map((name, idx) => ({
        id: makeId(`tmpl-skill-${idx}`),
        name,
        priority: idx < 4 ? 'required' : 'preferred',
        source: 'manual',
      })),
      responsibilities: tmpl.description
        .split(/\n+/)
        .map((line) => line.trim())
        .filter((line) => line.length > 20)
        .slice(0, 4)
        .map((text, idx) => ({
          id: makeId(`tmpl-resp-${idx}`),
          text,
          priority: 'required',
          source: 'manual',
        })),
      experienceRequirements: tmpl.experienceRange
        ? [
            {
              id: makeId('tmpl-exp'),
              text: tmpl.experienceRange,
              priority: 'required',
              source: 'manual',
            },
          ]
        : [],
      qualifications:
        qualItems.length > 0
          ? [
              {
                id: makeId('tmpl-qual'),
                label: qualItems.join(' or '),
                requirementType: 'mandatory',
                matchMode: 'any_one_of',
                items: qualItems,
                source: 'manual',
              },
            ]
          : [],
      location: { ...criteria.location },
    };

    setCriteria(templateCriteria);
    setConflicts([]);
    setExtractInfo(`Applied "${tmpl.templateName}" template. Review and confirm criteria below.`);
    setExtractError(null);
  };

  // Extract criteria from JD via Gemini
  const handleExtractWithGemini = async () => {
    if (!description.trim() || description.trim().length < 20) {
      setExtractError('Paste a fuller job description (at least 20 characters) before extracting criteria.');
      return;
    }

    setIsExtracting(true);
    setExtractError(null);
    setExtractInfo(null);

    try {
      const response = await api.extractCriteria({
        title: title.trim() || undefined,
        description: description.trim(),
        existingCriteria: criteria,
        existingLocation: criteria.location,
      });

      if (!title.trim() && response.suggestedTitle) {
        setTitle(response.suggestedTitle);
      }

      // Merge extracted items with any manual items without losing manual edits
      setCriteria((prev) => {
        const manualSkills = prev.skills.filter((s) => s.source === 'manual');
        const extractedSkills = (response.criteria.skills || []).filter(
          (es) => !manualSkills.some((ms) => ms.name.toLowerCase() === es.name.toLowerCase())
        );

        const manualResps = prev.responsibilities.filter((r) => r.source === 'manual');
        const extractedResps = (response.criteria.responsibilities || []).filter(
          (er) => !manualResps.some((mr) => mr.text.toLowerCase() === er.text.toLowerCase())
        );

        const manualExps = prev.experienceRequirements.filter((e) => e.source === 'manual');
        const extractedExps = (response.criteria.experienceRequirements || []).filter(
          (ee) => !manualExps.some((me) => me.text.toLowerCase() === ee.text.toLowerCase())
        );

        const manualQuals = prev.qualifications.filter((q) => q.source === 'manual');
        const extractedQuals = (response.criteria.qualifications || []).filter(
          (eq) => !manualQuals.some((mq) => mq.label.toLowerCase() === eq.label.toLowerCase())
        );

        // Preserve manual location if recruiter already entered one; otherwise adopt extracted city
        const nextLocation: LocationPreference =
          prev.location.enabled && prev.location.jobCity.trim()
            ? prev.location
            : response.criteria.location?.enabled && response.criteria.location.jobCity
            ? {
                enabled: true,
                jobCity: response.criteria.location.jobCity,
                nearbyCities: response.criteria.location.nearbyCities || [],
              }
            : prev.location;

        return {
          version: prev.version || 1,
          confirmed: false,
          skills: [...manualSkills, ...extractedSkills],
          responsibilities: [...manualResps, ...extractedResps],
          experienceRequirements: [...manualExps, ...extractedExps],
          qualifications: [...manualQuals, ...extractedQuals],
          location: nextLocation,
        };
      });

      setConflicts(response.conflicts || []);
      setExtractInfo(
        `Extracted criteria using ${response.modelUsed}. Review, edit if needed, and confirm before saving.`
      );
    } catch (err: any) {
      setExtractError(err?.message || 'Could not extract criteria with Gemini.');
    } finally {
      setIsExtracting(false);
    }
  };

  // ID-based conflict resolution handlers (survives save, reload, and screening!)
  const resolveConflictWithJd = (conflict: CriteriaConflict) => {
    setCriteria((prev) => applyConflictResolution(prev, conflict, 'use_jd'));
    setConflicts((prev) =>
      prev.map((c) => (c.id === conflict.id ? { ...c, resolved: true, resolution: 'use_jd' } : c))
    );
  };

  const resolveConflictKeepManual = (conflict: CriteriaConflict) => {
    setCriteria((prev) => applyConflictResolution(prev, conflict, 'keep_manual'));
    setConflicts((prev) =>
      prev.map((c) => (c.id === conflict.id ? { ...c, resolved: true, resolution: 'keep_manual' } : c))
    );
  };

  // Skill CRUD
  const addSkill = (nameToAdd?: string) => {
    const clean = (nameToAdd ?? newSkillName).trim();
    if (!clean) return;
    if (criteria.skills.some((s) => s.name.toLowerCase() === clean.toLowerCase())) return;
    const item: SkillCriterion = {
      id: makeId('skill'),
      name: clean,
      priority: newSkillPriority,
      source: 'manual',
    };
    setCriteria((prev) => ({ ...prev, skills: [...prev.skills, item] }));
    if (!nameToAdd) setNewSkillName('');
  };

  const toggleSkillPriority = (id: string) => {
    setCriteria((prev) => ({
      ...prev,
      skills: prev.skills.map((s) =>
        s.id === id ? { ...s, priority: s.priority === 'required' ? 'preferred' : 'required' } : s
      ),
    }));
  };

  const removeSkill = (id: string) => {
    setCriteria((prev) => ({ ...prev, skills: prev.skills.filter((s) => s.id !== id) }));
  };

  // Responsibility CRUD
  const addResponsibility = () => {
    const clean = newRespText.trim();
    if (!clean) return;
    const item: ResponsibilityCriterion = {
      id: makeId('resp'),
      text: clean,
      priority: newRespPriority,
      source: 'manual',
    };
    setCriteria((prev) => ({ ...prev, responsibilities: [...prev.responsibilities, item] }));
    setNewRespText('');
  };

  const toggleRespPriority = (id: string) => {
    setCriteria((prev) => ({
      ...prev,
      responsibilities: prev.responsibilities.map((r) =>
        r.id === id ? { ...r, priority: r.priority === 'required' ? 'preferred' : 'required' } : r
      ),
    }));
  };

  const removeResponsibility = (id: string) => {
    setCriteria((prev) => ({
      ...prev,
      responsibilities: prev.responsibilities.filter((r) => r.id !== id),
    }));
  };

  // Experience CRUD
  const addExperience = () => {
    const clean = newExpText.trim();
    if (!clean) return;
    const item: ExperienceCriterion = {
      id: makeId('exp'),
      text: clean,
      priority: newExpPriority,
      source: 'manual',
    };
    setCriteria((prev) => ({
      ...prev,
      experienceRequirements: [...prev.experienceRequirements, item],
    }));
    setNewExpText('');
  };

  const toggleExpPriority = (id: string) => {
    setCriteria((prev) => ({
      ...prev,
      experienceRequirements: prev.experienceRequirements.map((e) =>
        e.id === id ? { ...e, priority: e.priority === 'required' ? 'preferred' : 'required' } : e
      ),
    }));
  };

  const removeExperience = (id: string) => {
    setCriteria((prev) => ({
      ...prev,
      experienceRequirements: prev.experienceRequirements.filter((e) => e.id !== id),
    }));
  };

  // Qualification Group CRUD
  const addQualificationGroup = (preset?: {
    label: string;
    items: string[];
    requirementType: QualificationRequirementType;
    matchMode: QualificationMatchMode;
  }) => {
    if (preset) {
      const group: QualificationGroup = {
        id: makeId('qual'),
        label: preset.label,
        requirementType: preset.requirementType,
        matchMode: preset.matchMode,
        items: preset.items,
        source: 'manual',
      };
      setCriteria((prev) => ({ ...prev, qualifications: [...prev.qualifications, group] }));
      return;
    }

    const parsedItems = newQualItems
      .split(/\s*(?:,|;|\bor\b|\band\b)\s*/i)
      .map((s) => s.trim())
      .filter(Boolean);
    if (parsedItems.length === 0) return;

    const joiner = newQualMatchMode === 'all_of' ? ' and ' : ' or ';
    const group: QualificationGroup = {
      id: makeId('qual'),
      label: parsedItems.join(joiner),
      requirementType: newQualReqType,
      matchMode: newQualMatchMode,
      items: parsedItems,
      source: 'manual',
    };
    setCriteria((prev) => ({ ...prev, qualifications: [...prev.qualifications, group] }));
    setNewQualItems('');
  };

  const updateQualGroup = (id: string, patch: Partial<QualificationGroup>) => {
    setCriteria((prev) => ({
      ...prev,
      qualifications: prev.qualifications.map((g) => {
        if (g.id !== id) return g;
        const next = { ...g, ...patch };
        if (patch.matchMode || patch.items) {
          const joiner = next.matchMode === 'all_of' ? ' and ' : ' or ';
          next.label = next.items.join(joiner);
        }
        return next;
      }),
    }));
  };

  const removeQualGroup = (id: string) => {
    setCriteria((prev) => ({
      ...prev,
      qualifications: prev.qualifications.filter((g) => g.id !== id),
    }));
  };

  // Location helpers
  const addNearbyCity = () => {
    const clean = newNearbyCity.trim();
    if (!clean) return;
    if (criteria.location.nearbyCities.some((c) => c.toLowerCase() === clean.toLowerCase())) return;
    setCriteria((prev) => ({
      ...prev,
      location: {
        ...prev.location,
        nearbyCities: [...prev.location.nearbyCities, clean],
      },
    }));
    setNewNearbyCity('');
  };

  const removeNearbyCity = (city: string) => {
    setCriteria((prev) => ({
      ...prev,
      location: {
        ...prev.location,
        nearbyCities: prev.location.nearbyCities.filter((c) => c !== city),
      },
    }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) {
      setError('Please provide a job title.');
      return;
    }
    if (!description.trim()) {
      setError('Please provide a job description.');
      return;
    }
    if (unresolvedConflicts.length > 0) {
      setError('Please review and confirm the highlighted conflict(s) between the JD and your manual entries before saving.');
      return;
    }
    if (criteria.location.enabled && !criteria.location.jobCity.trim()) {
      setError('Enter a job city when location preference is enabled, or turn location preference off.');
      return;
    }

    const confirmedCriteria: JobCriteria = {
      ...criteria,
      confirmed: true,
      location: {
        enabled: Boolean(criteria.location.enabled && criteria.location.jobCity.trim()),
        jobCity: criteria.location.jobCity.trim(),
        nearbyCities: criteria.location.nearbyCities.map((c) => c.trim()).filter(Boolean),
      },
    };

    const idealSkillsSummary = confirmedCriteria.skills.map((s) => s.name);
    const experienceSummary = confirmedCriteria.experienceRequirements.map((e) => e.text).join('; ');
    const qualificationsSummary = confirmedCriteria.qualifications
      .map((q) => {
        const prefix = q.requirementType === 'mandatory' ? 'Mandatory: ' : 'Preferred: ';
        return `${prefix}${q.label}`;
      })
      .join(' | ');

    try {
      setLoading(true);
      setError(null);
      await onSubmit({
        title: title.trim(),
        clientName: clientName.trim() || undefined,
        description: description.trim(),
        idealSkills: idealSkillsSummary,
        experienceRange: experienceSummary || undefined,
        qualifications: qualificationsSummary || undefined,
        mustHaves: mustHaves.trim() || undefined,
        criteria: confirmedCriteria,
        locationEnabled: confirmedCriteria.location.enabled,
        locationCity: confirmedCriteria.location.jobCity || undefined,
        locationNearby: confirmedCriteria.location.nearbyCities,
      });
      onClose();
    } catch (err: any) {
      setError(err?.message || 'Failed to save job posting');
    } finally {
      setLoading(false);
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 bg-slate-950/75 backdrop-blur-xs overflow-y-auto">
      <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-4xl my-auto overflow-hidden flex flex-col max-h-[92vh]">
        {/* Header */}
        <div className="px-6 py-4 bg-gradient-to-r from-slate-900 to-indigo-950 text-white flex items-center justify-between shrink-0">
          <div>
            <h2 className="text-lg font-bold">
              {initialJob ? 'Edit Job Posting & Screening Criteria' : 'Create New Job Posting'}
            </h2>
            <p className="text-xs text-slate-300">
              Paste a job description to start — extract criteria with Gemini, edit &amp; confirm once per job.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Optional CA Templates Bar (explicit opt-in only) */}
        {!initialJob && (
          <div className="bg-slate-50 border-b border-slate-200 px-6 py-2.5 shrink-0">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-semibold text-slate-600 flex items-center">
                <Briefcase className="w-3.5 h-3.5 mr-1.5 text-indigo-600" />
                Optional CA Firm Templates (click to populate):
              </span>
              <div className="flex flex-wrap gap-1.5">
                {CA_JOB_TEMPLATES.map((tmpl, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => applyTemplate(idx)}
                    className="text-[11px] bg-white text-slate-700 border border-slate-300 hover:border-indigo-400 hover:text-indigo-700 px-2.5 py-1 rounded-md font-medium transition"
                  >
                    {tmpl.templateName}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="p-6 space-y-5 overflow-y-auto flex-1">
          {error && (
            <div className="p-3 bg-rose-50 text-rose-800 text-xs rounded-xl border border-rose-200 flex items-start space-x-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
              <span>{error}</span>
            </div>
          )}

          {initialJob && (initialJob.current_screened_resumes || 0) > 0 && (
            <div className="p-3 bg-amber-50 text-amber-900 text-xs rounded-xl border border-amber-200 flex items-start space-x-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
              <span>
                This job has <strong>{initialJob.current_screened_resumes}</strong> current candidate assessment(s). Saving changes to confirmed criteria will mark prior scores as <strong>outdated</strong> so they are excluded from current rankings until re-screened.
              </span>
            </div>
          )}

          {/* Job Title & Client */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="md:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Job Title <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Accounts Executive, Senior Statutory Auditor, Operations Manager..."
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                required
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Client / Department (Optional)
              </label>
              <div className="relative">
                <Building2 className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
                <input
                  type="text"
                  value={clientName}
                  onChange={(e) => setClientName(e.target.value)}
                  placeholder="Optional reference"
                  className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>
          </div>

          {/* Job Description + Extract with Gemini Action */}
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="block text-xs font-semibold text-slate-700">
                Job Description <span className="text-rose-500">*</span>
              </label>
              <button
                type="button"
                onClick={handleExtractWithGemini}
                disabled={isExtracting || !description.trim()}
                className="inline-flex items-center space-x-1.5 bg-gradient-to-r from-indigo-600 to-blue-600 hover:from-indigo-500 hover:to-blue-500 text-white text-xs font-bold px-3.5 py-1.5 rounded-lg shadow-xs transition active:scale-95 disabled:opacity-50"
              >
                {isExtracting ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>Extracting criteria with Gemini...</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>Extract criteria with Gemini</span>
                  </>
                )}
              </button>
            </div>
            <textarea
              rows={5}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Paste the full job description here. You can start with just a JD and click 'Extract criteria with Gemini' to generate an editable checklist."
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 font-sans"
              required
            />
            {extractInfo && (
              <div className="p-2.5 bg-emerald-50 border border-emerald-200 rounded-lg text-xs text-emerald-900 flex items-center space-x-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                <span>{extractInfo}</span>
              </div>
            )}
            {extractError && (
              <div className="p-2.5 bg-rose-50 border border-rose-200 rounded-lg text-xs text-rose-800 flex items-center space-x-2">
                <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0" />
                <span>{extractError}</span>
              </div>
            )}
          </div>

          {/* Conflict Resolution Panel (if JD conflicts with manual entries) */}
          {conflicts.length > 0 && (
            <div className="p-4 bg-amber-50 border-2 border-amber-300 rounded-xl space-y-3">
              <div className="flex items-center space-x-2 text-amber-950">
                <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0" />
                <h4 className="text-xs font-bold uppercase tracking-wider">
                  JD vs Manual Criteria Conflict — Confirmation Required
                </h4>
              </div>
              <div className="space-y-2">
                {conflicts.map((conflict) => (
                  <div
                    key={conflict.id}
                    className={`p-3 rounded-lg border text-xs ${
                      conflict.resolved
                        ? 'bg-emerald-50/70 border-emerald-200 text-slate-600'
                        : 'bg-white border-amber-200 text-slate-800'
                    }`}
                  >
                    <p className="font-semibold text-slate-900">{conflict.message}</p>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 mt-2 text-[11px]">
                      <div className="bg-indigo-50/60 p-2 rounded border border-indigo-100">
                        <span className="font-bold text-indigo-800 block">From JD:</span>
                        <span>{conflict.jdValue}</span>
                      </div>
                      <div className="bg-slate-50 p-2 rounded border border-slate-200">
                        <span className="font-bold text-slate-700 block">Your Manual Entry:</span>
                        <span>{conflict.manualValue}</span>
                      </div>
                    </div>
                    {conflict.resolved ? (
                      <span className="inline-flex items-center text-[11px] font-semibold text-emerald-700 mt-2">
                        <CheckCircle2 className="w-3.5 h-3.5 mr-1" /> Confirmed
                      </span>
                    ) : (
                      <div className="flex flex-wrap gap-2 mt-2.5">
                        <button
                          type="button"
                          onClick={() => resolveConflictWithJd(conflict)}
                          className="text-[11px] font-semibold bg-indigo-600 hover:bg-indigo-700 text-white px-2.5 py-1 rounded-md"
                        >
                          Use JD Value
                        </button>
                        <button
                          type="button"
                          onClick={() => resolveConflictKeepManual(conflict)}
                          className="text-[11px] font-semibold bg-slate-800 hover:bg-slate-700 text-white px-2.5 py-1 rounded-md"
                        >
                          Keep My Manual Entry
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Scoring Weight Summary Preview */}
          <div className="bg-slate-900 text-slate-100 rounded-xl p-3.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
              <span className="font-bold flex items-center text-indigo-300">
                <Scale className="w-3.5 h-3.5 mr-1.5" />
                Effective Scoring Weights (100 pts total)
              </span>
              <span className="text-[11px] text-slate-400">
                Inactive categories redistribute proportionally across active categories
              </span>
            </div>
            {weightsPreview.activeCount === 0 ? (
              <p className="text-[11px] text-amber-300">
                No structured criteria added yet — click &ldquo;Extract criteria with Gemini&rdquo; or add criteria manually below so scoring has explicit criteria.
              </p>
            ) : (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px]">
                <div className={`p-2 rounded-lg border ${weightsPreview.skills > 0 ? 'bg-slate-800 border-slate-700' : 'bg-slate-900/50 border-slate-800 text-slate-500'}`}>
                  <span className="block text-slate-400">Key Skills</span>
                  <strong className="text-sm text-white">{weightsPreview.skills} pts</strong>
                  <span className="block text-[10px] text-slate-400">(base 35)</span>
                </div>
                <div className={`p-2 rounded-lg border ${weightsPreview.respExp > 0 ? 'bg-slate-800 border-slate-700' : 'bg-slate-900/50 border-slate-800 text-slate-500'}`}>
                  <span className="block text-slate-400">Responsibilities &amp; Exp</span>
                  <strong className="text-sm text-white">{weightsPreview.respExp} pts</strong>
                  <span className="block text-[10px] text-slate-400">(base 30)</span>
                </div>
                <div className={`p-2 rounded-lg border ${weightsPreview.qual > 0 ? 'bg-slate-800 border-slate-700' : 'bg-slate-900/50 border-slate-800 text-slate-500'}`}>
                  <span className="block text-slate-400">Qualifications</span>
                  <strong className="text-sm text-white">{weightsPreview.qual} pts</strong>
                  <span className="block text-[10px] text-slate-400">(base 25)</span>
                </div>
                <div className={`p-2 rounded-lg border ${weightsPreview.loc > 0 ? 'bg-slate-800 border-slate-700' : 'bg-slate-900/50 border-slate-800 text-slate-500'}`}>
                  <span className="block text-slate-400">Location Preference</span>
                  <strong className="text-sm text-white">{weightsPreview.loc} pts</strong>
                  <span className="block text-[10px] text-slate-400">
                    {criteria.location.enabled ? '(base 10)' : 'Disabled'}
                  </span>
                </div>
              </div>
            )}
          </div>

          {/* SECTION 1: KEY SKILLS */}
          <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-800">
                1. Key Skills ({criteria.skills.length})
              </h3>
              <button
                type="button"
                onClick={() => setShowCaSkillChips((v) => !v)}
                className="text-[11px] font-medium text-indigo-600 hover:text-indigo-800 flex items-center"
              >
                <span>Quick CA skill chips</span>
                {showCaSkillChips ? <ChevronUp className="w-3.5 h-3.5 ml-0.5" /> : <ChevronDown className="w-3.5 h-3.5 ml-0.5" />}
              </button>
            </div>

            {showCaSkillChips && (
              <div className="flex flex-wrap gap-1.5 p-2.5 bg-white rounded-lg border border-slate-200">
                {COMMON_CA_SKILLS.map((skill) => {
                  const alreadyAdded = criteria.skills.some(
                    (s) => s.name.toLowerCase() === skill.toLowerCase()
                  );
                  return (
                    <button
                      key={skill}
                      type="button"
                      disabled={alreadyAdded}
                      onClick={() => addSkill(skill)}
                      className={`text-[11px] px-2 py-1 rounded-md border transition ${
                        alreadyAdded
                          ? 'bg-indigo-50 text-indigo-400 border-indigo-100 cursor-default'
                          : 'bg-slate-50 hover:bg-indigo-50 text-slate-700 border-slate-200 hover:border-indigo-300'
                      }`}
                    >
                      + {skill}
                    </button>
                  );
                })}
              </div>
            )}

            <div className="flex flex-col sm:flex-row gap-2">
              <input
                type="text"
                value={newSkillName}
                onChange={(e) => setNewSkillName(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault();
                    addSkill();
                  }
                }}
                placeholder="Add skill (e.g. Tally Prime, Ind AS conversion, Python, SQL...)"
                className="flex-1 text-xs px-3 py-1.5 bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
              <select
                value={newSkillPriority}
                onChange={(e) => setNewSkillPriority(e.target.value as CriterionPriority)}
                className="text-xs px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
              >
                <option value="required">Required (2x weight)</option>
                <option value="preferred">Preferred (1x weight)</option>
              </select>
              <button
                type="button"
                onClick={() => addSkill()}
                className="inline-flex items-center justify-center space-x-1 text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-white px-3 py-1.5 rounded-lg"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Add</span>
              </button>
            </div>

            {criteria.skills.length === 0 ? (
              <p className="text-[11px] text-slate-400 italic">No skills defined yet.</p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {criteria.skills.map((skill) => (
                  <div
                    key={skill.id}
                    className={`inline-flex items-center space-x-1.5 text-xs px-2.5 py-1 rounded-lg border ${
                      skill.priority === 'required'
                        ? 'bg-indigo-50 text-indigo-900 border-indigo-200'
                        : 'bg-white text-slate-700 border-slate-300'
                    }`}
                  >
                    <span className="font-medium">{skill.name}</span>
                    <button
                      type="button"
                      onClick={() => toggleSkillPriority(skill.id)}
                      className={`text-[10px] font-bold px-1.5 py-0.5 rounded uppercase ${
                        skill.priority === 'required'
                          ? 'bg-indigo-600 text-white'
                          : 'bg-slate-200 text-slate-700'
                      }`}
                      title="Click to toggle Required vs Preferred"
                    >
                      {skill.priority}
                    </button>
                    <button
                      type="button"
                      onClick={() => removeSkill(skill.id)}
                      className="text-slate-400 hover:text-rose-600"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* SECTION 2: RESPONSIBILITIES & EXPERIENCE */}
          <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-800 flex items-center">
              <Clock className="w-3.5 h-3.5 mr-1.5 text-indigo-600" />
              2. JD Responsibilities &amp; Relevant Experience ({criteria.responsibilities.length + criteria.experienceRequirements.length})
            </h3>

            {/* Responsibilities */}
            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-700">Role Responsibilities</label>
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  type="text"
                  value={newRespText}
                  onChange={(e) => setNewRespText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      addResponsibility();
                    }
                  }}
                  placeholder="Add responsibility (e.g. Lead Ind AS transition adjustments, Manage GST filings...)"
                  className="flex-1 text-xs px-3 py-1.5 bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
                <select
                  value={newRespPriority}
                  onChange={(e) => setNewRespPriority(e.target.value as CriterionPriority)}
                  className="text-xs px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                >
                  <option value="required">Required</option>
                  <option value="preferred">Preferred</option>
                </select>
                <button
                  type="button"
                  onClick={addResponsibility}
                  className="inline-flex items-center justify-center space-x-1 text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-white px-3 py-1.5 rounded-lg"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Add</span>
                </button>
              </div>

              {criteria.responsibilities.length > 0 && (
                <div className="space-y-1.5">
                  {criteria.responsibilities.map((resp) => (
                    <div
                      key={resp.id}
                      className="flex items-center justify-between gap-2 bg-white px-3 py-2 rounded-lg border border-slate-200 text-xs"
                    >
                      <span className="text-slate-800 flex-1">{resp.text}</span>
                      <div className="flex items-center space-x-2 shrink-0">
                        <button
                          type="button"
                          onClick={() => toggleRespPriority(resp.id)}
                          className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${
                            resp.priority === 'required'
                              ? 'bg-indigo-100 text-indigo-800 border border-indigo-200'
                              : 'bg-slate-100 text-slate-600 border border-slate-200'
                          }`}
                        >
                          {resp.priority}
                        </button>
                        <button
                          type="button"
                          onClick={() => removeResponsibility(resp.id)}
                          className="text-slate-400 hover:text-rose-600"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Experience Requirements */}
            <div className="space-y-2 pt-2 border-t border-slate-200/80">
              <label className="block text-xs font-semibold text-slate-700">Experience Requirements</label>
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  type="text"
                  value={newExpText}
                  onChange={(e) => setNewExpText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      addExperience();
                    }
                  }}
                  placeholder="Add experience requirement (e.g. 2-4 years in corporate accounting)"
                  className="flex-1 text-xs px-3 py-1.5 bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
                <select
                  value={newExpPriority}
                  onChange={(e) => setNewExpPriority(e.target.value as CriterionPriority)}
                  className="text-xs px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg"
                >
                  <option value="required">Required</option>
                  <option value="preferred">Preferred</option>
                </select>
                <button
                  type="button"
                  onClick={addExperience}
                  className="inline-flex items-center justify-center space-x-1 text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-white px-3 py-1.5 rounded-lg"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Add</span>
                </button>
              </div>

              {criteria.experienceRequirements.length > 0 && (
                <div className="space-y-1.5">
                  {criteria.experienceRequirements.map((exp) => (
                    <div
                      key={exp.id}
                      className="flex items-center justify-between gap-2 bg-white px-3 py-2 rounded-lg border border-slate-200 text-xs"
                    >
                      <span className="text-slate-800 flex-1">{exp.text}</span>
                      <div className="flex items-center space-x-2 shrink-0">
                        <button
                          type="button"
                          onClick={() => toggleExpPriority(exp.id)}
                          className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${
                            exp.priority === 'required'
                              ? 'bg-indigo-100 text-indigo-800 border border-indigo-200'
                              : 'bg-slate-100 text-slate-600 border border-slate-200'
                          }`}
                        >
                          {exp.priority}
                        </button>
                        <button
                          type="button"
                          onClick={() => removeExperience(exp.id)}
                          className="text-slate-400 hover:text-rose-600"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* SECTION 3: EXPLICIT QUALIFICATIONS */}
          <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-800 flex items-center">
                <Award className="w-3.5 h-3.5 mr-1.5 text-indigo-600" />
                3. Qualifications ({criteria.qualifications.length} group{criteria.qualifications.length === 1 ? '' : 's'})
              </h3>
              <span className="text-[11px] text-slate-500">
                Supports Mandatory/Preferred &amp; Any-One-Of / All-Of combinations
              </span>
            </div>

            {/* Quick opt-in presets */}
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                onClick={() =>
                  addQualificationGroup({
                    label: 'Qualified Chartered Accountant (ICAI)',
                    items: ['Qualified Chartered Accountant (ICAI)'],
                    requirementType: 'mandatory',
                    matchMode: 'any_one_of',
                  })
                }
                className="text-[11px] bg-white hover:bg-indigo-50 text-slate-700 border border-slate-200 hover:border-indigo-300 px-2 py-1 rounded-md font-medium"
              >
                + Qualified CA (Mandatory)
              </button>
              <button
                type="button"
                onClick={() =>
                  addQualificationGroup({
                    label: 'Any Graduate',
                    items: ['Any Graduate'],
                    requirementType: 'mandatory',
                    matchMode: 'any_one_of',
                  })
                }
                className="text-[11px] bg-white hover:bg-indigo-50 text-slate-700 border border-slate-200 hover:border-indigo-300 px-2 py-1 rounded-md font-medium"
              >
                + Any Graduate (Mandatory)
              </button>
              <button
                type="button"
                onClick={() =>
                  addQualificationGroup({
                    label: 'B.Com. or M.Com.',
                    items: ['B.Com.', 'M.Com.'],
                    requirementType: 'mandatory',
                    matchMode: 'any_one_of',
                  })
                }
                className="text-[11px] bg-white hover:bg-indigo-50 text-slate-700 border border-slate-200 hover:border-indigo-300 px-2 py-1 rounded-md font-medium"
              >
                + B.Com. or M.Com. (Any one of)
              </button>
              <button
                type="button"
                onClick={() =>
                  addQualificationGroup({
                    label: 'CA Inter / Semi-Qualified',
                    items: ['CA Inter'],
                    requirementType: 'preferred',
                    matchMode: 'any_one_of',
                  })
                }
                className="text-[11px] bg-white hover:bg-indigo-50 text-slate-700 border border-slate-200 hover:border-indigo-300 px-2 py-1 rounded-md font-medium"
              >
                + CA Inter (Preferred)
              </button>
            </div>

            {/* Custom Qualification Group Builder */}
            <div className="grid grid-cols-1 sm:grid-cols-12 gap-2">
              <input
                type="text"
                value={newQualItems}
                onChange={(e) => setNewQualItems(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault();
                    addQualificationGroup();
                  }
                }}
                placeholder="Enter qualification(s) separated by comma or 'or' (e.g. B.Com., M.Com., MBA Finance)"
                className="sm:col-span-6 text-xs px-3 py-1.5 bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
              <select
                value={newQualReqType}
                onChange={(e) => setNewQualReqType(e.target.value as QualificationRequirementType)}
                className="sm:col-span-2 text-xs px-2 py-1.5 bg-white border border-slate-300 rounded-lg"
              >
                <option value="mandatory">Mandatory</option>
                <option value="preferred">Preferred</option>
              </select>
              <select
                value={newQualMatchMode}
                onChange={(e) => setNewQualMatchMode(e.target.value as QualificationMatchMode)}
                className="sm:col-span-2 text-xs px-2 py-1.5 bg-white border border-slate-300 rounded-lg"
              >
                <option value="any_one_of">Any one of</option>
                <option value="all_of">All of</option>
              </select>
              <button
                type="button"
                onClick={() => addQualificationGroup()}
                className="sm:col-span-2 inline-flex items-center justify-center space-x-1 text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-white px-3 py-1.5 rounded-lg"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Add Group</span>
              </button>
            </div>

            {criteria.qualifications.length === 0 ? (
              <p className="text-[11px] text-slate-400 italic">
                No qualifications configured. Mandatory eligibility will show &ldquo;No mandatory criteria&rdquo;.
              </p>
            ) : (
              <div className="space-y-2">
                {criteria.qualifications.map((group) => (
                  <div
                    key={group.id}
                    className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 bg-white p-3 rounded-lg border border-slate-200 text-xs"
                  >
                    <div className="space-y-1 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-bold text-slate-900">{group.label}</span>
                        <span className="text-[10px] text-slate-500">
                          ({group.items.length > 1
                            ? group.matchMode === 'all_of'
                              ? 'Must hold ALL listed'
                              : 'Any ONE satisfies'
                            : 'Single credential'})
                        </span>
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {group.items.map((it, idx) => (
                          <span
                            key={idx}
                            className="text-[11px] bg-slate-100 text-slate-700 px-2 py-0.5 rounded"
                          >
                            {it}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div className="flex items-center space-x-1.5 shrink-0">
                      <select
                        value={group.requirementType}
                        onChange={(e) =>
                          updateQualGroup(group.id, {
                            requirementType: e.target.value as QualificationRequirementType,
                          })
                        }
                        className={`text-[11px] font-bold px-2 py-1 rounded border ${
                          group.requirementType === 'mandatory'
                            ? 'bg-rose-50 text-rose-800 border-rose-200'
                            : 'bg-slate-50 text-slate-700 border-slate-200'
                        }`}
                      >
                        <option value="mandatory">Mandatory</option>
                        <option value="preferred">Preferred</option>
                      </select>

                      <select
                        value={group.matchMode}
                        onChange={(e) =>
                          updateQualGroup(group.id, {
                            matchMode: e.target.value as QualificationMatchMode,
                          })
                        }
                        className="text-[11px] font-medium px-2 py-1 rounded border border-slate-200 bg-white text-slate-700"
                      >
                        <option value="any_one_of">Any one of</option>
                        <option value="all_of">All of</option>
                      </select>

                      <button
                        type="button"
                        onClick={() => removeQualGroup(group.id)}
                        className="p-1 text-slate-400 hover:text-rose-600"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* SECTION 4: OPTIONAL LOCATION PREFERENCE */}
          <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center space-x-2">
                <MapPin className="w-4 h-4 text-indigo-600" />
                <div>
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-800">
                    4. Location Preference (Optional — 10 pts)
                  </h3>
                  <p className="text-[11px] text-slate-500">
                    Turn off for remote roles or when candidate city should not affect scoring. Location never triggers a mandatory failure.
                  </p>
                </div>
              </div>

              <label className="inline-flex items-center space-x-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={criteria.location.enabled}
                  onChange={(e) =>
                    setCriteria((prev) => ({
                      ...prev,
                      location: { ...prev.location, enabled: e.target.checked },
                    }))
                  }
                  className="w-4 h-4 rounded text-indigo-600 focus:ring-indigo-500"
                />
                <span className="text-xs font-semibold text-slate-800">
                  {criteria.location.enabled ? 'Enabled' : 'Disabled'}
                </span>
              </label>
            </div>

            {criteria.location.enabled && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-slate-200">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Job City (10 pts) <span className="text-rose-500">*</span>
                  </label>
                  <input
                    type="text"
                    value={criteria.location.jobCity}
                    onChange={(e) =>
                      setCriteria((prev) => ({
                        ...prev,
                        location: { ...prev.location, jobCity: e.target.value },
                      }))
                    }
                    placeholder="e.g. Mumbai, Bengaluru, Pune..."
                    className="w-full text-xs px-3 py-2 bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Accepted Nearby Cities / Localities (7 pts)
                  </label>
                  <div className="flex space-x-2">
                    <input
                      type="text"
                      value={newNearbyCity}
                      onChange={(e) => setNewNearbyCity(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') {
                          e.preventDefault();
                          addNearbyCity();
                        }
                      }}
                      placeholder="e.g. Navi Mumbai, Thane..."
                      className="flex-1 text-xs px-3 py-2 bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                    <button
                      type="button"
                      onClick={addNearbyCity}
                      className="text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-white px-3 py-1.5 rounded-lg"
                    >
                      Add
                    </button>
                  </div>

                  {criteria.location.nearbyCities.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      {criteria.location.nearbyCities.map((city) => (
                        <span
                          key={city}
                          className="inline-flex items-center space-x-1 text-xs bg-indigo-50 text-indigo-800 border border-indigo-200 px-2 py-0.5 rounded-md font-medium"
                        >
                          <span>{city}</span>
                          <X
                            className="w-3 h-3 cursor-pointer hover:text-rose-600"
                            onClick={() => removeNearbyCity(city)}
                          />
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Additional Notes / Must-Haves (Optional) */}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Additional Recruiter Notes (Optional)
            </label>
            <textarea
              rows={2}
              value={mustHaves}
              onChange={(e) => setMustHaves(e.target.value)}
              placeholder="Optional extra context for the recruiter (structured criteria above govern deterministic scoring)."
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          {/* Footer buttons */}
          <div className="pt-3 flex flex-wrap items-center justify-between gap-3 border-t border-slate-200">
            <span className="text-[11px] text-slate-500">
              Confirmed criteria are saved once per job and applied consistently to every candidate.
            </span>
            <div className="flex items-center space-x-3">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 text-xs font-semibold text-slate-600 hover:text-slate-800 rounded-lg border border-slate-200 hover:bg-slate-50 transition"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={loading || unresolvedConflicts.length > 0}
                className="px-5 py-2 text-xs font-bold bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg shadow-sm transition active:scale-95 disabled:opacity-50"
              >
                {loading
                  ? 'Saving...'
                  : initialJob
                  ? 'Confirm & Update Criteria'
                  : 'Confirm Criteria & Create Job'}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
};
