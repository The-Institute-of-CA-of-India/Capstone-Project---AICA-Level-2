import crypto from 'crypto';
import { executeRun, getCanonicalResumeText, queryOne } from './db.js';
import {
  getGeminiMaxConcurrency,
  GeminiScreeningError,
  QuotaScope,
} from './geminiClient.js';
import {
  ChunkEvidenceExtractor,
  JobContext,
  screenResumeWithGemini,
} from './screener.js';
import { SCORING_RULES_VERSION } from './scoring.js';
import type { AssessmentBreakdown, AssessmentHistoryEntry } from '../src/types.js';

export interface SingleResumeScreeningOutcome {
  resumeId: string;
  candidateName: string;
  ok: boolean;
  skipped?: boolean;
  stale?: boolean;
  incompleteExtraction?: boolean;
  error?: string;
  errorCode?: string;
  pauseQueue?: boolean;
  quotaScope?: QuotaScope | null;
  retryAfterSeconds?: number | null;
  resumeAt?: string | null;
}

export interface BatchScreeningSummary {
  total: number;
  attemptedCount: number;
  succeededCount: number;
  failedCount: number;
  incompleteCount: number;
  paused: boolean;
  pauseReason: string | null;
  pauseCode: string | null;
  quotaScope: QuotaScope | null;
  retryAfterSeconds: number | null;
  resumeAt: string | null;
  outcomes: SingleResumeScreeningOutcome[];
}

function safeJsonParse<T>(val: any, fallback: T): T {
  if (val === null || val === undefined || val === '') return fallback;
  if (typeof val !== 'string') return val as T;
  try {
    return JSON.parse(val) as T;
  } catch {
    return fallback;
  }
}

function buildHistorySnapshotFromRow(row: any, reason: string): AssessmentHistoryEntry | null {
  const score =
    row?.match_score !== null && row?.match_score !== undefined && row?.match_score !== ''
      ? Number(row.match_score)
      : null;
  const hasPrior =
    row?.assessment_json ||
    score !== null ||
    (row?.assessment_status && row.assessment_status !== 'pending');
  if (!hasPrior) return null;

  const priorJson = safeJsonParse<AssessmentBreakdown | null>(row.assessment_json, null);
  return {
    recordedAt: new Date().toISOString(),
    reason,
    criteriaVersion:
      row.criteria_version !== null && row.criteria_version !== undefined
        ? Number(row.criteria_version)
        : priorJson?.criteriaVersion ?? null,
    scoringRulesVersion:
      row.scoring_rules_version !== null && row.scoring_rules_version !== undefined
        ? Number(row.scoring_rules_version)
        : priorJson?.scoringRulesVersion ?? null,
    assessmentStatus: row.assessment_status || 'outdated',
    matchScore: score,
    recommendation: row.recommendation || priorJson?.fitLabel || null,
    mandatoryEligibility: row.mandatory_eligibility || priorJson?.mandatoryEligibility || null,
    summary: row.summary || priorJson?.summary || null,
  };
}

function appendHistory(existingRaw: any, entry: AssessmentHistoryEntry | null): string {
  const list = safeJsonParse<AssessmentHistoryEntry[]>(existingRaw, []);
  if (!entry) return JSON.stringify(list);
  const next = [entry, ...list].slice(0, 10);
  return JSON.stringify(next);
}

// In-flight deduplication map keyed by `${resumeId}:${criteriaVersion}:${SCORING_RULES_VERSION}`
const inFlightScreening = new Map<string, Promise<SingleResumeScreeningOutcome>>();

export function getInFlightScreeningCount(): number {
  return inFlightScreening.size;
}

/**
 * Evaluates a single resume against jobContext with:
 * - Deduplication per (resumeId, criteriaVersion, scoringRulesVersion) so double clicks or overlapping
 *   requests never launch duplicate Gemini calls for the same candidate & criteria version.
 * - Incomplete-extraction gate: file resumes with unresolved missing_pages stay out of definitive
 *   current rankings until OCR succeeds or replacement text is provided.
 * - Compare-And-Swap (CAS) attemptId + criteriaVersion guard before persisting BOTH success and failure:
 *   * A late success after criteria edit NEVER enters current rankings or overwrites newer current scores.
 *   * A late failure NEVER erases a newer successful assessment or changes is_shortlisted.
 *   * A quota failure NEVER generates a keyword score, fake zero, or shortlist mutation.
 */
export async function evaluateAndPersistResume(
  jobId: string,
  jobContext: JobContext,
  resume: any,
  opts?: {
    customExtractor?: ChunkEvidenceExtractor;
    bypassDedup?: boolean;
  }
): Promise<SingleResumeScreeningOutcome> {
  const startedCriteriaVersion = Number(jobContext.criteria?.version) || 1;
  const dedupKey = `${resume.id}:${startedCriteriaVersion}:${SCORING_RULES_VERSION}`;

  if (!opts?.bypassDedup) {
    const existingPromise = inFlightScreening.get(dedupKey);
    if (existingPromise) {
      return existingPromise;
    }
  }

  const runPromise = (async (): Promise<SingleResumeScreeningOutcome> => {
    const missingPages = safeJsonParse<number[]>(resume.missing_pages, []);
    const hasUnresolvedMissingPages =
      resume.source_type === 'file' &&
      !resume.pasted_text?.trim() &&
      (resume.extraction_status === 'incomplete' || missingPages.length > 0);

    if (hasUnresolvedMissingPages) {
      const pagesLabel =
        missingPages.length > 0 ? `page(s) ${missingPages.join(', ')}` : 'one or more pages';
      const note = `Document extraction is incomplete (${pagesLabel} lacked readable text). Retry OCR or supply replacement text before ranking this candidate.`;

      await executeRun(
        `UPDATE resumes SET
          status = 'pending',
          assessment_status = 'incomplete',
          match_score = NULL,
          recommendation = NULL,
          mandatory_eligibility = NULL,
          is_provisional = 0,
          unconfirmed_points = 0,
          is_fallback = 0,
          screening_notes = ?
         WHERE id = ?`,
        [note, resume.id]
      );

      return {
        resumeId: resume.id,
        candidateName: resume.candidate_name,
        ok: false,
        incompleteExtraction: true,
        error: note,
        errorCode: 'INCOMPLETE_EXTRACTION',
      };
    }

    const attemptId = 'att_' + crypto.randomUUID().slice(0, 12);
    // Register this attempt as the active latest attempt for this resume
    await executeRun(`UPDATE resumes SET active_attempt_id = ? WHERE id = ?`, [attemptId, resume.id]);

    try {
      const fullText = getCanonicalResumeText(resume);
      const breakdown = await screenResumeWithGemini(
        jobContext,
        fullText,
        resume.candidate_name,
        opts?.customExtractor
      );

      // Re-read current DB state for CAS verification BEFORE writing success
      const currentJob = await queryOne('SELECT criteria_version FROM job_postings WHERE id = ?', [jobId]);
      const currentResume = await queryOne('SELECT * FROM resumes WHERE id = ?', [resume.id]);

      if (!currentJob || !currentResume) {
        return {
          resumeId: resume.id,
          candidateName: resume.candidate_name,
          ok: false,
          stale: true,
          error: 'Job or resume was removed while screening was in progress.',
          errorCode: 'RECORD_DELETED',
        };
      }

      const liveCriteriaVersion = Number(currentJob.criteria_version) || 1;
      const attemptSuperseded = currentResume.active_attempt_id !== attemptId;
      const criteriaChangedMidRun = liveCriteriaVersion !== startedCriteriaVersion;

      // If superseded by a newer attempt OR job criteria changed mid-run:
      // NEVER let stale results enter `current` rankings or overwrite a newer `current` score!
      if (attemptSuperseded || criteriaChangedMidRun) {
        const staleEntry: AssessmentHistoryEntry = {
          recordedAt: new Date().toISOString(),
          reason: criteriaChangedMidRun
            ? `Superseded by JD criteria edit (evaluated v${startedCriteriaVersion}, current job is v${liveCriteriaVersion})`
            : 'Superseded by a newer screening attempt',
          criteriaVersion: startedCriteriaVersion,
          scoringRulesVersion: SCORING_RULES_VERSION,
          assessmentStatus: 'outdated',
          matchScore: breakdown.totalScore,
          recommendation: breakdown.fitLabel,
          mandatoryEligibility: breakdown.mandatoryEligibility,
          summary: breakdown.summary,
        };
        const updatedHistory = appendHistory(currentResume.assessment_history, staleEntry);

        // Preserve any newer current assessment untouched; only archive the stale run into history!
        await executeRun(`UPDATE resumes SET assessment_history = ? WHERE id = ?`, [
          updatedHistory,
          resume.id,
        ]);

        return {
          resumeId: resume.id,
          candidateName: resume.candidate_name,
          ok: false,
          stale: true,
          error: criteriaChangedMidRun
            ? `Job criteria changed from v${startedCriteriaVersion} to v${liveCriteriaVersion} during screening; stale result was archived in history instead of entering current rankings.`
            : 'A newer screening attempt already took precedence; stale result was archived in history.',
          errorCode: 'STALE_ATTEMPT_DISCARDED',
        };
      }

      // Archive any prior completed assessment into history before saving the new current result
      const priorEntry = buildHistorySnapshotFromRow(
        currentResume,
        `Replaced by criteria v${startedCriteriaVersion} / rules v${SCORING_RULES_VERSION}`
      );
      const nextHistory = appendHistory(currentResume.assessment_history, priorEntry);

      const skillItems = breakdown.categories.skills.items || [];
      const matchingSkills = skillItems
        .filter((s) => s.matchLevel === 'demonstrated' || s.matchLevel === 'partial')
        .map((s) => s.label);
      const missingSkills = skillItems
        .filter(
          (s) =>
            s.matchLevel === 'none' ||
            s.matchLevel === 'bare_mention' ||
            s.matchLevel === 'needs_verification'
        )
        .map((s) => (s.matchLevel === 'bare_mention' ? `${s.label} (bare mention only)` : s.label));

      const loc = breakdown.categories.location.details;

      // CAS UPDATE guarded by active_attempt_id = ? (preserves is_shortlisted completely!)
      await executeRun(
        `UPDATE resumes SET
          status = 'screened',
          assessment_status = 'current',
          match_score = ?,
          summary = ?,
          matching_skills = ?,
          missing_skills = ?,
          recommendation = ?,
          mandatory_eligibility = ?,
          location_status = ?,
          detected_city = ?,
          willingness_to_relocate = ?,
          is_provisional = ?,
          unconfirmed_points = ?,
          criteria_version = ?,
          scoring_rules_version = ?,
          assessment_json = ?,
          assessment_history = ?,
          experience_detected = ?,
          qualifications_detected = ?,
          is_fallback = 0,
          screening_notes = NULL
         WHERE id = ? AND active_attempt_id = ?`,
        [
          breakdown.totalScore,
          breakdown.summary,
          JSON.stringify(matchingSkills),
          JSON.stringify(missingSkills),
          breakdown.fitLabel,
          breakdown.mandatoryEligibility,
          loc.status,
          loc.detectedCity,
          loc.willingnessToRelocate,
          breakdown.isProvisional ? 1 : 0,
          breakdown.unconfirmedPoints,
          breakdown.criteriaVersion,
          breakdown.scoringRulesVersion,
          JSON.stringify(breakdown),
          nextHistory,
          breakdown.experienceDetected,
          breakdown.qualificationsDetected,
          resume.id,
          attemptId,
        ]
      );

      return {
        resumeId: resume.id,
        candidateName: resume.candidate_name,
        ok: true,
      };
    } catch (err: any) {
      const isGeminiErr = err instanceof GeminiScreeningError;
      const errMsg = isGeminiErr
        ? err.message
        : err?.message || 'Screening failed due to an unexpected error';
      const errCode = isGeminiErr ? err.code : 'SCREENING_ERROR';
      const pauseQueue = isGeminiErr ? err.pauseQueue : false;
      const quotaScope = isGeminiErr ? err.quotaScope : null;
      const retryAfterSeconds =
        isGeminiErr && err.retryAfterMs !== null ? Math.ceil(err.retryAfterMs / 1000) : null;
      const resumeAt = isGeminiErr ? err.resumeAt : null;

      console.error(`Error screening resume ${resume.id} [${errCode}]:`, errMsg);

      // Re-read current DB state for CAS verification BEFORE writing any failure state!
      const currentResume = await queryOne('SELECT * FROM resumes WHERE id = ?', [resume.id]);
      if (!currentResume || currentResume.active_attempt_id !== attemptId) {
        // Stale failure from an older attempt: NEVER overwrite a newer success or status!
        return {
          resumeId: resume.id,
          candidateName: resume.candidate_name,
          ok: false,
          stale: true,
          error: errMsg,
          errorCode: errCode,
          pauseQueue,
          quotaScope,
          retryAfterSeconds,
          resumeAt,
        };
      }

      // If this resume previously had a valid assessment (e.g., outdated or legacy), preserve it in history
      const priorEntry = buildHistorySnapshotFromRow(
        currentResume,
        `Preserved before failed attempt (${errCode})`
      );
      const nextHistory = appendHistory(currentResume.assessment_history, priorEntry);

      // For quota/rate-limit pauses:
      // - Keep untouched candidates pending; for the candidate that hit the 429, never generate a keyword score,
      //   never assign 0, never touch is_shortlisted, and record the clear retry note.
      if (pauseQueue) {
        // Preserve any prior outdated/current assessment_status if present; otherwise keep 'pending' or 'failed'
        const preserveExistingCurrent = currentResume.assessment_status === 'current';
        if (preserveExistingCurrent) {
          await executeRun(
            `UPDATE resumes SET screening_notes = ? WHERE id = ? AND active_attempt_id = ?`,
            [errMsg, resume.id, attemptId]
          );
        } else {
          await executeRun(
            `UPDATE resumes SET
              status = 'error',
              assessment_status = 'failed',
              match_score = NULL,
              recommendation = NULL,
              mandatory_eligibility = NULL,
              location_status = NULL,
              is_provisional = 0,
              unconfirmed_points = 0,
              assessment_json = NULL,
              assessment_history = ?,
              is_fallback = 0,
              screening_notes = ?
             WHERE id = ? AND active_attempt_id = ?`,
            [nextHistory, errMsg, resume.id, attemptId]
          );
        }
      } else {
        // Non-quota failure (e.g. INCOMPLETE_ASSESSMENT, TIMEOUT, INVALID_JSON):
        // Never overwrite a newer current result (already guaranteed by active_attempt_id CAS),
        // leave match_score = NULL (never 0, never fallback), preserve is_shortlisted!
        await executeRun(
          `UPDATE resumes SET
            status = 'error',
            assessment_status = 'failed',
            match_score = NULL,
            recommendation = NULL,
            mandatory_eligibility = NULL,
            location_status = NULL,
            is_provisional = 0,
            unconfirmed_points = 0,
            assessment_json = NULL,
            assessment_history = ?,
            is_fallback = 0,
            screening_notes = ?
           WHERE id = ? AND active_attempt_id = ?`,
          [nextHistory, errMsg, resume.id, attemptId]
        );
      }

      return {
        resumeId: resume.id,
        candidateName: resume.candidate_name,
        ok: false,
        error: errMsg,
        errorCode: errCode,
        pauseQueue,
        quotaScope,
        retryAfterSeconds,
        resumeAt,
      };
    }
  })();

  if (!opts?.bypassDedup) {
    inFlightScreening.set(dedupKey, runPromise);
  }

  try {
    return await runPromise;
  } finally {
    if (!opts?.bypassDedup && inFlightScreening.get(dedupKey) === runPromise) {
      inFlightScreening.delete(dedupKey);
    }
  }
}

/**
 * Shared paced batch coordinator used by BOTH POST /api/jobs/:id/screen and
 * POST /api/jobs/:id/screen-stream.
 * - Respects getGeminiMaxConcurrency() (default 1 in-flight call)
 * - Immediately pauses remaining candidates on 429 temporary or daily/zero quota limits,
 *   leaving untouched candidates in their prior pending/outdated state and completed candidates intact!
 */
export async function runPacedScreeningBatch(params: {
  jobId: string;
  jobContext: JobContext;
  resumes: any[];
  onProgress?: (event: {
    screened: number;
    succeeded: number;
    failed: number;
    total: number;
    candidateName: string;
    outcome: SingleResumeScreeningOutcome;
  }) => void;
  onPaused?: (pauseInfo: {
    screened: number;
    succeeded: number;
    failed: number;
    total: number;
    remaining: number;
    reason: string;
    code: string;
    quotaScope: QuotaScope | null;
    retryAfterSeconds: number | null;
    resumeAt: string | null;
  }) => void;
  customExtractor?: ChunkEvidenceExtractor;
}): Promise<BatchScreeningSummary> {
  const { jobId, jobContext, resumes, onProgress, onPaused, customExtractor } = params;
  const total = resumes.length;
  const concurrency = Math.max(1, getGeminiMaxConcurrency());

  let nextIdx = 0;
  let attemptedCount = 0;
  let succeededCount = 0;
  let failedCount = 0;
  let incompleteCount = 0;
  let paused = false;
  let pauseReason: string | null = null;
  let pauseCode: string | null = null;
  let quotaScope: QuotaScope | null = null;
  let retryAfterSeconds: number | null = null;
  let resumeAt: string | null = null;
  const outcomes: SingleResumeScreeningOutcome[] = [];

  const worker = async () => {
    while (true) {
      if (paused) break;
      const idx = nextIdx++;
      if (idx >= resumes.length) break;

      const resume = resumes[idx];
      const outcome = await evaluateAndPersistResume(jobId, jobContext, resume, {
        customExtractor,
      });

      outcomes.push(outcome);
      attemptedCount++;
      if (outcome.ok) {
        succeededCount++;
      } else if (outcome.incompleteExtraction) {
        incompleteCount++;
      } else {
        failedCount++;
      }

      onProgress?.({
        screened: attemptedCount,
        succeeded: succeededCount,
        failed: failedCount,
        total,
        candidateName: resume.candidate_name,
        outcome,
      });

      if (outcome.pauseQueue && !paused) {
        paused = true;
        pauseReason = outcome.error || 'Gemini rate or quota limit reached. Screening paused.';
        pauseCode = outcome.errorCode || 'QUOTA_TEMPORARY';
        quotaScope = outcome.quotaScope ?? null;
        retryAfterSeconds = outcome.retryAfterSeconds ?? null;
        resumeAt = outcome.resumeAt ?? null;
        break;
      }
    }
  };

  const workerCount = Math.min(concurrency, total);
  await Promise.all(Array.from({ length: workerCount }, () => worker()));

  if (paused && onPaused) {
    onPaused({
      screened: attemptedCount,
      succeeded: succeededCount,
      failed: failedCount,
      total,
      remaining: Math.max(0, total - attemptedCount),
      reason: pauseReason || 'Gemini quota limit reached. Screening paused.',
      code: pauseCode || 'QUOTA_TEMPORARY',
      quotaScope,
      retryAfterSeconds,
      resumeAt,
    });
  }

  return {
    total,
    attemptedCount,
    succeededCount,
    failedCount,
    incompleteCount,
    paused,
    pauseReason,
    pauseCode,
    quotaScope,
    retryAfterSeconds,
    resumeAt,
    outcomes,
  };
}
