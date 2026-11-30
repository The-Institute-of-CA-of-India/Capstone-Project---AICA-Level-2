export type CriterionPriority = 'required' | 'preferred';
export type QualificationRequirementType = 'mandatory' | 'preferred';
export type QualificationMatchMode = 'any_one_of' | 'all_of';

export interface SkillCriterion {
  id: string;
  name: string;
  priority: CriterionPriority;
  source?: 'jd' | 'manual';
}

export interface ResponsibilityCriterion {
  id: string;
  text: string;
  priority: CriterionPriority;
  source?: 'jd' | 'manual';
}

export interface ExperienceCriterion {
  id: string;
  text: string;
  minYears?: number | null;
  maxYears?: number | null;
  priority: CriterionPriority;
  source?: 'jd' | 'manual';
}

export interface QualificationGroup {
  id: string;
  label: string;
  requirementType: QualificationRequirementType;
  matchMode: QualificationMatchMode;
  items: string[];
  source?: 'jd' | 'manual';
}

export interface LocationPreference {
  enabled: boolean;
  jobCity: string;
  nearbyCities: string[];
}

export interface CriteriaConflict {
  id: string;
  field: 'qualifications' | 'experience' | 'skills' | 'location';
  jdValue: string;
  manualValue: string;
  message: string;
  manualCriterionIds?: string[];
  jdCriterionIds?: string[];
  resolved?: boolean;
  resolution?: 'jd' | 'manual' | 'use_jd' | 'keep_manual';
}

export interface JobCriteria {
  version: number;
  confirmed: boolean;
  skills: SkillCriterion[];
  responsibilities: ResponsibilityCriterion[];
  experienceRequirements: ExperienceCriterion[];
  qualifications: QualificationGroup[];
  location: LocationPreference;
}

export type MandatoryEligibility =
  | 'Meets mandatory criteria'
  | 'Mandatory criterion unmet'
  | 'Needs verification'
  | 'No mandatory criteria';

export type EvidenceMatchLevel =
  | 'demonstrated'
  | 'partial'
  | 'bare_mention'
  | 'none'
  | 'needs_verification';

export type QualificationOutcome = 'met' | 'unmet' | 'needs_verification' | 'partial';

export type LocationMatchStatus =
  | 'disabled'
  | 'job_city'
  | 'nearby_city'
  | 'other_city'
  | 'location_unknown';

export type AssessmentStatus = 'pending' | 'current' | 'outdated' | 'legacy' | 'failed' | 'incomplete';
export type ExtractionStatus = 'complete' | 'ocr_applied' | 'partial_ocr' | 'incomplete';

export interface AssessmentHistoryEntry {
  recordedAt: string;
  reason: string;
  criteriaVersion: number | null;
  scoringRulesVersion: number | null;
  assessmentStatus: AssessmentStatus;
  matchScore: number | null;
  recommendation?: FitLabel | null;
  mandatoryEligibility?: MandatoryEligibility | null;
  summary?: string | null;
}

export type FitLabel = 'Strong Fit' | 'Moderate Fit' | 'Potential Fit' | 'Not Recommended';

export interface CriterionEvidenceResult {
  criterionId: string;
  label: string;
  priority: CriterionPriority;
  kind: 'skill' | 'responsibility' | 'experience';
  matchLevel: EvidenceMatchLevel;
  rawMatchLevel?: EvidenceMatchLevel;
  evidenceVerified: boolean;
  verificationNote?: string | null;
  explanation: string;
  excerpt: string | null;
  locationRef: string | null;
  pointsEarned: number;
  pointsAvailable: number;
  unconfirmedPoints: number;
}

export interface QualificationEvidenceResult {
  groupId: string;
  label: string;
  requirementType: QualificationRequirementType;
  matchMode: QualificationMatchMode;
  items: string[];
  outcome: QualificationOutcome;
  detectedCredentials: string[];
  evidenceVerified: boolean;
  verificationNote?: string | null;
  explanation: string;
  excerpt: string | null;
  locationRef: string | null;
  pointsEarned: number;
  pointsAvailable: number;
  unconfirmedPoints: number;
}

export interface LocationAssessmentResult {
  enabled: boolean;
  jobCity: string | null;
  nearbyCities: string[];
  status: LocationMatchStatus;
  detectedCity: string | null;
  supportingExcerpt: string | null;
  locationRef: string | null;
  evidenceVerified: boolean;
  willingnessToRelocate: string | null;
  relocationExcerpt: string | null;
  pointsEarned: number;
  pointsAvailable: number;
  unconfirmedPoints: number;
  explanation: string;
}

export interface CategoryScoreSummary<TItem = CriterionEvidenceResult> {
  key: 'skills' | 'responsibilities_experience' | 'qualifications' | 'location';
  label: string;
  active: boolean;
  baseWeight: number;
  effectiveWeight: number;
  pointsEarned: number;
  unconfirmedPoints: number;
  items?: TItem[];
}

export interface AssessmentBreakdown {
  scoringRulesVersion: number;
  criteriaVersion: number;
  modelUsed: string;
  assessedAt: string;
  totalScore: number;
  rawTotal: number;
  isProvisional: boolean;
  unconfirmedPoints: number;
  fitLabel: FitLabel;
  mandatoryEligibility: MandatoryEligibility;
  summary: string;
  experienceDetected: string;
  qualificationsDetected: string;
  categories: {
    skills: CategoryScoreSummary<CriterionEvidenceResult>;
    responsibilitiesExperience: CategoryScoreSummary<CriterionEvidenceResult>;
    qualifications: CategoryScoreSummary<QualificationEvidenceResult>;
    location: CategoryScoreSummary<never> & { details: LocationAssessmentResult };
  };
  evidenceVerification: {
    totalFindings: number;
    verifiedFindings: number;
    unverifiedDowngraded: number;
  };
  deduplicatedNotes?: string[];
  disclaimer: string;
}

export interface JobPosting {
  id: string;
  title: string;
  client_name?: string | null;
  description: string;
  ideal_skills: string[];
  experience_range?: string | null;
  qualifications?: string | null;
  must_haves?: string | null;
  criteria: JobCriteria;
  criteria_version: number;
  criteria_confirmed: boolean;
  location_enabled: boolean;
  location_city?: string | null;
  location_nearby: string[];
  created_at: string;
  updated_at: string;
  total_resumes?: number;
  screened_resumes?: number;
  current_screened_resumes?: number;
  outdated_resumes?: number;
  failed_resumes?: number;
  shortlisted_resumes?: number;
  top_score?: number | null;
}

export interface Resume {
  id: string;
  job_id: string;
  candidate_name: string;
  source_type: 'file' | 'pasted';
  file_name?: string | null;
  file_path?: string | null;
  file_type?: string | null;
  file_size?: number | null;
  pasted_text?: string | null;
  extracted_text: string;
  created_at: string;
  status: 'pending' | 'screened' | 'error';
  assessment_status: AssessmentStatus;
  match_score?: number | null;
  summary?: string | null;
  matching_skills: string[];
  missing_skills: string[];
  recommendation?: FitLabel | null;
  mandatory_eligibility?: MandatoryEligibility | null;
  location_status?: LocationMatchStatus | null;
  detected_city?: string | null;
  willingness_to_relocate?: string | null;
  is_provisional?: boolean;
  unconfirmed_points?: number;
  criteria_version?: number | null;
  scoring_rules_version?: number | null;
  assessment_json?: AssessmentBreakdown | null;
  extraction_status?: ExtractionStatus;
  extraction_warnings?: string[];
  missing_pages?: number[];
  assessment_history?: AssessmentHistoryEntry[];
  active_attempt_id?: string | null;
  is_shortlisted: boolean;
  screening_notes?: string | null;
  experience_detected?: string | null;
  qualifications_detected?: string | null;
  duplicate_warning?: string | null;
  is_fallback?: boolean | null;
}

export interface ScreeningProgress {
  screened: number;
  total: number;
  succeeded?: number;
  failed?: number;
  skipped?: number;
  candidateName?: string;
  paused?: boolean;
  pauseCode?: string | null;
  pauseReason?: string | null;
  resumeAt?: string | null;
  retryAfterSeconds?: number | null;
  quotaScope?: 'temporary' | 'daily_or_zero' | 'unspecified' | null;
}

export interface CreateJobInput {
  title: string;
  clientName?: string;
  description: string;
  idealSkills?: string[];
  experienceRange?: string;
  qualifications?: string;
  mustHaves?: string;
  criteria?: JobCriteria;
  locationEnabled?: boolean;
  locationCity?: string;
  locationNearby?: string[];
}

export interface ExtractedCriteriaResponse {
  suggestedTitle?: string;
  criteria: JobCriteria;
  conflicts: CriteriaConflict[];
  modelUsed: string;
}

export interface GeminiConnectionTestResult {
  ok: boolean;
  model: string;
  latencyMs: number;
  message: string;
  structuredValid?: boolean;
  httpStatus?: number | null;
  errorCode?: string;
  retryAfterSeconds?: number | null;
  resumeAt?: string | null;
  quotaScope?: 'temporary' | 'daily_or_zero' | 'unspecified' | null;
}

export interface BatchUploadOutcomeItem {
  filename: string;
  outcome: 'added' | 'added_with_ocr' | 'flagged_incomplete' | 'failed';
  candidateName?: string;
  resumeId?: string;
  missingPages?: number[];
  warnings?: string[];
  error?: string;
}
