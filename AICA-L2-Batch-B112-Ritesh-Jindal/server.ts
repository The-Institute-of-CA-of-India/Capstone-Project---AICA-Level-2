import express, { Request, Response, NextFunction } from 'express';
import { createServer as createViteServer } from 'vite';
import path from 'path';
import fs from 'fs';
import dotenv from 'dotenv';
import multer from 'multer';
import crypto from 'crypto';
import {
  getDb,
  queryAll,
  queryOne,
  executeRun,
  findDuplicateResume,
  getCanonicalResumeText,
} from './server/db.js';
import {
  extractTextFromFile,
  getConfiguredGeminiModel,
  guessCandidateName,
  isDocumentTextSufficient,
} from './server/parser.js';
import {
  extractCriteriaFromJd,
  GeminiScreeningError,
  JobContext,
  testGeminiConnection,
} from './server/screener.js';
import {
  buildCriteriaFromLegacyFields,
  deduplicateJobCriteria,
  SCORING_RULES_VERSION,
} from './server/scoring.js';
import { getGeminiCooldownInfo, getGeminiMaxConcurrency } from './server/geminiClient.js';
import { runPacedScreeningBatch } from './server/screeningCoordinator.js';
import { bundleShortlistedResumesToZip, generatePdfBufferForResume } from './server/exporter.js';
import type {
  AssessmentHistoryEntry,
  BatchUploadOutcomeItem,
  JobCriteria,
} from './src/types.js';

dotenv.config();

const isProd = process.env.NODE_ENV === 'production';
const PORT = Number(process.env.PORT) || 3000;
const UPLOADS_DIR = path.resolve(process.cwd(), 'uploads');

// Strictly read APP_PASSWORD from environment secret — ZERO hardcoded passwords or defaults!
function getConfiguredAppPassword(): string {
  return process.env.APP_PASSWORD?.trim() || '';
}

function timingSafePasswordMatch(input: string, secret: string): boolean {
  if (!secret || !input) return false;
  const a = crypto.createHash('sha256').update(input, 'utf8').digest();
  const b = crypto.createHash('sha256').update(secret, 'utf8').digest();
  return crypto.timingSafeEqual(a, b);
}

// Fresh in-memory session store invalidated automatically on every server deploy/restart
const activeSessions = new Set<string>();

if (!fs.existsSync(UPLOADS_DIR)) {
  fs.mkdirSync(UPLOADS_DIR, { recursive: true });
}

// Configure multer storage
const storage = multer.diskStorage({
  destination: (_req, _file, cb) => {
    cb(null, UPLOADS_DIR);
  },
  filename: (_req, file, cb) => {
    const uniqueSuffix = Date.now() + '-' + Math.round(Math.random() * 1e9);
    const ext = path.extname(file.originalname);
    cb(null, `${uniqueSuffix}${ext}`);
  },
});

const upload = multer({
  storage,
  limits: {
    fileSize: 20 * 1024 * 1024, // 20MB max per file
    files: 50, // 50 files limit per batch
  },
  fileFilter: (_req, file, cb) => {
    const ext = path.extname(file.originalname).toLowerCase();
    if (['.pdf', '.docx', '.doc', '.txt'].includes(ext)) {
      cb(null, true);
    } else {
      cb(new Error(`Unsupported file type: ${ext}. Please upload PDF, DOCX, DOC, or TXT.`));
    }
  },
});

function safeJsonParse<T>(val: any, fallback: T): T {
  if (val === null || val === undefined || val === '') return fallback;
  if (typeof val !== 'string') return val as T;
  try {
    return JSON.parse(val) as T;
  } catch {
    return fallback;
  }
}

function extractHeaderToken(req: Request): string | null {
  const authHeader = req.headers.authorization;
  if (authHeader && authHeader.startsWith('Bearer ')) {
    const token = authHeader.slice(7).trim();
    if (token) return token;
  }
  const customHeader = req.headers['x-app-token'];
  if (typeof customHeader === 'string' && customHeader.trim()) {
    return customHeader.trim();
  }
  // Security: NEVER accept reusable session tokens from URL query parameters (?token=...)
  return null;
}

function formatJob(job: any) {
  const idealSkills = safeJsonParse<string[]>(job.ideal_skills, []);
  const locationNearby = safeJsonParse<string[]>(job.location_nearby, []);
  const storedCriteria = safeJsonParse<JobCriteria | null>(job.criteria_json, null);

  const criteria: JobCriteria =
    storedCriteria ||
    buildCriteriaFromLegacyFields({
      ideal_skills: idealSkills,
      experience_range: job.experience_range,
      qualifications: job.qualifications,
      must_haves: job.must_haves,
      location_enabled: Boolean(job.location_enabled),
      location_city: job.location_city,
      location_nearby: locationNearby,
      criteria_version: Number(job.criteria_version) || 1,
      criteria_confirmed: Boolean(job.criteria_confirmed),
    });

  return {
    ...job,
    ideal_skills: idealSkills,
    criteria,
    criteria_version: Number(job.criteria_version) || criteria.version || 1,
    criteria_confirmed: Boolean(job.criteria_confirmed),
    location_enabled: Boolean(job.location_enabled ?? criteria.location?.enabled),
    location_city: job.location_city ?? criteria.location?.jobCity ?? null,
    location_nearby: locationNearby.length > 0 ? locationNearby : criteria.location?.nearbyCities || [],
    total_resumes: job.total_resumes !== undefined ? Number(job.total_resumes) || 0 : undefined,
    screened_resumes: job.screened_resumes !== undefined ? Number(job.screened_resumes) || 0 : undefined,
    current_screened_resumes:
      job.current_screened_resumes !== undefined ? Number(job.current_screened_resumes) || 0 : undefined,
    outdated_resumes: job.outdated_resumes !== undefined ? Number(job.outdated_resumes) || 0 : undefined,
    failed_resumes: job.failed_resumes !== undefined ? Number(job.failed_resumes) || 0 : undefined,
    shortlisted_resumes: job.shortlisted_resumes !== undefined ? Number(job.shortlisted_resumes) || 0 : undefined,
    top_score: job.top_score !== null && job.top_score !== undefined ? Number(job.top_score) : null,
  };
}

// Helper to format resume records consistently (preserving genuine 0 scores & full pasted text!)
function formatResume(r: any) {
  const matchScore =
    r.match_score !== null && r.match_score !== undefined && r.match_score !== ''
      ? Number(r.match_score)
      : null;

  const assessmentJson = safeJsonParse(r.assessment_json, null);
  const extractionWarnings = safeJsonParse<string[]>(r.extraction_warnings, []);
  const missingPages = safeJsonParse<number[]>(r.missing_pages, []);
  const assessmentHistory = safeJsonParse<AssessmentHistoryEntry[]>(r.assessment_history, []);
  const canonicalText = getCanonicalResumeText(r);

  let assessmentStatus = r.assessment_status || 'pending';
  if (r.status === 'error') {
    assessmentStatus = 'failed';
  } else if (
    r.source_type === 'file' &&
    !r.pasted_text?.trim() &&
    (r.extraction_status === 'incomplete' || missingPages.length > 0)
  ) {
    assessmentStatus = 'incomplete';
  } else if (r.status === 'screened' && (!assessmentJson || r.is_fallback)) {
    assessmentStatus = 'legacy';
  }

  return {
    ...r,
    extracted_text: canonicalText,
    match_score:
      assessmentStatus === 'failed' || assessmentStatus === 'incomplete' ? null : matchScore,
    assessment_status: assessmentStatus,
    matching_skills: safeJsonParse<string[]>(r.matching_skills, []),
    missing_skills: safeJsonParse<string[]>(r.missing_skills, []),
    mandatory_eligibility: r.mandatory_eligibility || null,
    location_status: r.location_status || null,
    detected_city: r.detected_city || null,
    willingness_to_relocate: r.willingness_to_relocate || null,
    is_provisional: Boolean(r.is_provisional),
    unconfirmed_points: Number(r.unconfirmed_points) || 0,
    criteria_version:
      r.criteria_version !== null && r.criteria_version !== undefined ? Number(r.criteria_version) : null,
    scoring_rules_version:
      r.scoring_rules_version !== null && r.scoring_rules_version !== undefined
        ? Number(r.scoring_rules_version)
        : null,
    assessment_json: assessmentJson,
    assessment_history: assessmentHistory,
    extraction_status: r.extraction_status || 'complete',
    extraction_warnings: extractionWarnings,
    missing_pages: missingPages,
    active_attempt_id: r.active_attempt_id || null,
    is_shortlisted: Boolean(r.is_shortlisted),
    is_fallback: Boolean(r.is_fallback),
    duplicate_warning: r.duplicate_warning || null,
  };
}

function normalizeCriteriaForStorage(body: any, version: number): {
  criteria: JobCriteria;
  idealSkills: string[];
  experienceRange: string | null;
  qualifications: string | null;
  mustHaves: string | null;
  locationEnabled: boolean;
  locationCity: string | null;
  locationNearby: string[];
} {
  let rawCriteria: JobCriteria;

  if (body.criteria && typeof body.criteria === 'object') {
    const locObj = body.criteria.location || {
      enabled: Boolean(body.locationEnabled),
      jobCity: body.locationCity || '',
      nearbyCities: Array.isArray(body.locationNearby) ? body.locationNearby : [],
    };
    rawCriteria = {
      version,
      confirmed: Boolean(body.criteria.confirmed ?? true),
      skills: Array.isArray(body.criteria.skills) ? body.criteria.skills : [],
      responsibilities: Array.isArray(body.criteria.responsibilities) ? body.criteria.responsibilities : [],
      experienceRequirements: Array.isArray(body.criteria.experienceRequirements)
        ? body.criteria.experienceRequirements
        : [],
      qualifications: Array.isArray(body.criteria.qualifications) ? body.criteria.qualifications : [],
      location: {
        enabled: Boolean(locObj.enabled && String(locObj.jobCity || '').trim()),
        jobCity: String(locObj.jobCity || '').trim(),
        nearbyCities: Array.isArray(locObj.nearbyCities)
          ? locObj.nearbyCities.map((c: any) => String(c).trim()).filter(Boolean)
          : [],
      },
    };
  } else {
    const locEnabled = Boolean(body.locationEnabled && String(body.locationCity || '').trim());
    const locCity = String(body.locationCity || '').trim();
    const locNearby = Array.isArray(body.locationNearby)
      ? body.locationNearby.map((c: any) => String(c).trim()).filter(Boolean)
      : [];

    rawCriteria = buildCriteriaFromLegacyFields({
      ideal_skills: Array.isArray(body.idealSkills) ? body.idealSkills : [],
      experience_range: body.experienceRange || null,
      qualifications: body.qualifications || null,
      must_haves: body.mustHaves || null,
      location_enabled: locEnabled,
      location_city: locCity || null,
      location_nearby: locNearby,
      criteria_version: version,
      criteria_confirmed: true,
    });
  }

  const { deduped } = deduplicateJobCriteria(rawCriteria);
  deduped.version = version;

  // Keep legacy summary fields synchronized without inventing defaults
  const idealSkills = deduped.skills.map((s) => s.name);
  const experienceRange =
    body.experienceRange !== undefined
      ? String(body.experienceRange || '').trim() || null
      : deduped.experienceRequirements.map((e) => e.text).join('; ') || null;
  const qualifications =
    body.qualifications !== undefined
      ? String(body.qualifications || '').trim() || null
      : deduped.qualifications.map((q) => q.label).join('; ') || null;
  const mustHaves =
    body.mustHaves !== undefined
      ? String(body.mustHaves || '').trim() || null
      : deduped.responsibilities
          .filter((r) => r.priority === 'required')
          .map((r) => r.text)
          .join('; ') || null;

  return {
    criteria: deduped,
    idealSkills,
    experienceRange,
    qualifications,
    mustHaves,
    locationEnabled: deduped.location.enabled,
    locationCity: deduped.location.jobCity || null,
    locationNearby: deduped.location.nearbyCities,
  };
}

function criteriaFingerprint(c: JobCriteria): string {
  return JSON.stringify({
    skills: (c.skills || []).map((s) => ({ name: s.name.trim().toLowerCase(), priority: s.priority })),
    responsibilities: (c.responsibilities || []).map((r) => ({
      text: r.text.trim().toLowerCase(),
      priority: r.priority,
    })),
    experienceRequirements: (c.experienceRequirements || []).map((e) => ({
      text: e.text.trim().toLowerCase(),
      minYears: e.minYears ?? null,
      maxYears: e.maxYears ?? null,
      priority: e.priority,
    })),
    qualifications: (c.qualifications || []).map((q) => ({
      label: q.label.trim().toLowerCase(),
      requirementType: q.requirementType,
      matchMode: q.matchMode,
      items: (q.items || []).map((i) => i.trim().toLowerCase()),
    })),
    location: {
      enabled: Boolean(c.location?.enabled),
      jobCity: (c.location?.jobCity || '').trim().toLowerCase(),
      nearbyCities: (c.location?.nearbyCities || []).map((n) => n.trim().toLowerCase()).sort(),
    },
  });
}

async function main() {
  await getDb(); // Initialize & migrate SQLite tables non-destructively
  const app = express();

  app.use(express.json({ limit: '50mb' }));
  app.use(express.urlencoded({ extended: true, limit: '50mb' }));

  // --- Shared-Password Auth Middleware & Endpoints (ZERO hardcoded passwords!) ---
  app.post('/api/auth/login', (req: Request, res: Response) => {
    const configuredPassword = getConfiguredAppPassword();
    if (!configuredPassword) {
      // Avoid HTTP 503 so reverse proxies with error_page 503 = /warmup.html do not replace this JSON message with HTML
      return res.status(500).json({
        error:
          'Access gate is not configured yet. Administrator action required: set APP_PASSWORD in AI Studio Settings > Secrets (or your server environment variables) and restart the server.',
        unconfigured: true,
      });
    }

    const { password } = req.body || {};
    if (!password || typeof password !== 'string') {
      return res.status(400).json({ error: 'Password is required' });
    }

    const cleanPw = password.trim();
    if (timingSafePasswordMatch(cleanPw, configuredPassword)) {
      const sessionToken = crypto.randomBytes(32).toString('hex');
      activeSessions.add(sessionToken);
      return res.json({ success: true, token: sessionToken });
    }

    return res.status(401).json({ error: 'Incorrect access password. Please try again.' });
  });

  app.get('/api/auth/check', (req: Request, res: Response) => {
    const configured = Boolean(getConfiguredAppPassword());
    const token = extractHeaderToken(req);
    const authenticated = Boolean(configured && token && activeSessions.has(token));
    res.json({ authenticated, configured });
  });

  app.post('/api/auth/logout', (req: Request, res: Response) => {
    const token = extractHeaderToken(req);
    if (token) {
      activeSessions.delete(token);
    }
    res.json({ success: true });
  });

  // Protect all other /api routes strictly via Authorization Bearer / x-app-token header (NEVER query string!)
  app.use('/api', (req: Request, res: Response, next: NextFunction) => {
    if (req.path.startsWith('/auth')) {
      return next();
    }
    if (!getConfiguredAppPassword()) {
      return res.status(401).json({
        error:
          'Server access control is not configured. Set APP_PASSWORD in AI Studio Settings > Secrets before accessing candidate data.',
        requiresAuth: true,
        unconfigured: true,
      });
    }
    const token = extractHeaderToken(req);
    if (token && activeSessions.has(token)) {
      return next();
    }

    return res.status(401).json({
      error: 'Unauthorized: Valid session header required to access candidate data.',
      requiresAuth: true,
    });
  });

  // --- API Routes ---

  // 0. Test Gemini Connection (routed through shared server-side pacer; never exposes API key)
  // Always return HTTP 200 with structured JSON (ok: true/false, httpStatus, errorCode, message)
  // so reverse proxies with `proxy_intercept_errors on; error_page 502 503 504 = /warmup.html;`
  // NEVER intercept an error result and replace it with an HTML warmup page!
  app.post('/api/gemini/test', async (_req: Request, res: Response) => {
    try {
      const result = await testGeminiConnection();
      res.status(200).json(result);
    } catch (err: any) {
      res.status(200).json({
        ok: false,
        model: getConfiguredGeminiModel(),
        latencyMs: 0,
        structuredValid: false,
        httpStatus: 500,
        errorCode: 'TEST_HANDLER_ERROR',
        message: err?.message || 'Gemini connection test failed',
      });
    }
  });

  // 0a. Gemini pacer status (read-only cooldown state)
  app.get('/api/gemini/status', (_req: Request, res: Response) => {
    res.json({
      model: getConfiguredGeminiModel(),
      maxConcurrency: getGeminiMaxConcurrency(),
      ...getGeminiCooldownInfo(),
    });
  });

  // 0b. Extract Structured Criteria from Job Description with Gemini
  app.post('/api/jobs/extract-criteria', async (req: Request, res: Response) => {
    try {
      const { title, description, manualCriteria, existingCriteria, existingLocation } = req.body || {};
      if (!description || !String(description).trim()) {
        return res.status(400).json({ error: 'Please paste a job description before extracting criteria.' });
      }

      // Accept both manualCriteria and existingCriteria/existingLocation shapes seamlessly
      const mergedManual: Partial<JobCriteria> | undefined =
        manualCriteria ||
        (existingCriteria
          ? {
              ...existingCriteria,
              location: existingLocation || existingCriteria.location,
            }
          : existingLocation
          ? { location: existingLocation }
          : undefined);

      const extracted = await extractCriteriaFromJd({
        title: title ? String(title) : undefined,
        description: String(description),
        manualCriteria: mergedManual,
      });
      res.json(extracted);
    } catch (err: any) {
      const isGeminiErr = err instanceof GeminiScreeningError;
      // Avoid 502/503/504/403 so nginx proxy_intercept_errors never replaces JSON errors with HTML
      const status =
        isGeminiErr && err.httpStatus === 429
          ? 429
          : isGeminiErr && !err.retryable
          ? 400
          : 500;
      res.status(status).json({
        error: err?.message || 'Failed to extract criteria with Gemini.',
        code: isGeminiErr ? err.code : 'EXTRACT_FAILED',
        upstreamStatus: isGeminiErr ? err.httpStatus : null,
        quotaScope: isGeminiErr ? err.quotaScope : null,
        retryAfterSeconds:
          isGeminiErr && err.retryAfterMs !== null ? Math.ceil(err.retryAfterMs / 1000) : null,
        resumeAt: isGeminiErr ? err.resumeAt : null,
      });
    }
  });

  // 1. List all job postings with aggregate metrics
  // Strictly excludes outdated, legacy/fallback, incomplete, and failed assessments from top_score and current_screened_resumes!
  app.get('/api/jobs', async (_req: Request, res: Response) => {
    try {
      const jobs = await queryAll(`
        SELECT 
          j.*,
          COUNT(r.id) as total_resumes,
          SUM(CASE WHEN r.assessment_status = 'current' AND r.status = 'screened' AND r.is_fallback = 0 AND r.scoring_rules_version >= ${SCORING_RULES_VERSION} THEN 1 ELSE 0 END) as current_screened_resumes,
          SUM(CASE WHEN r.status = 'screened' THEN 1 ELSE 0 END) as screened_resumes,
          SUM(CASE WHEN r.assessment_status IN ('outdated', 'legacy', 'incomplete') THEN 1 ELSE 0 END) as outdated_resumes,
          SUM(CASE WHEN r.assessment_status = 'failed' OR r.status = 'error' THEN 1 ELSE 0 END) as failed_resumes,
          SUM(CASE WHEN r.is_shortlisted = 1 THEN 1 ELSE 0 END) as shortlisted_resumes,
          MAX(CASE WHEN r.assessment_status = 'current' AND r.status = 'screened' AND r.is_fallback = 0 AND r.scoring_rules_version >= ${SCORING_RULES_VERSION} THEN r.match_score ELSE NULL END) as top_score
        FROM job_postings j
        LEFT JOIN resumes r ON r.job_id = j.id
        GROUP BY j.id
        ORDER BY j.created_at DESC
      `);

      res.json(jobs.map(formatJob));
    } catch (err: any) {
      console.error('Error fetching jobs:', err);
      res.status(500).json({ error: err?.message || 'Failed to fetch jobs' });
    }
  });

  // 2. Create a new job posting (preserves empty criteria; never injects CA defaults)
  app.post('/api/jobs', async (req: Request, res: Response) => {
    try {
      const { title, clientName, description } = req.body;

      if (!title || !description) {
        return res.status(400).json({ error: 'Job title and description are required.' });
      }

      const id = 'job_' + crypto.randomUUID().slice(0, 12);
      const now = new Date().toISOString();
      const norm = normalizeCriteriaForStorage(req.body, 1);

      await executeRun(
        `INSERT INTO job_postings (
          id, title, client_name, description, ideal_skills, experience_range, qualifications, must_haves,
          criteria_json, criteria_version, criteria_confirmed, location_enabled, location_city, location_nearby,
          created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
        [
          id,
          String(title).trim(),
          clientName?.trim() || null,
          String(description).trim(),
          JSON.stringify(norm.idealSkills),
          norm.experienceRange,
          norm.qualifications,
          norm.mustHaves,
          JSON.stringify(norm.criteria),
          1,
          norm.criteria.confirmed ? 1 : 0,
          norm.locationEnabled ? 1 : 0,
          norm.locationCity,
          JSON.stringify(norm.locationNearby),
          now,
          now,
        ]
      );

      const created = await queryOne('SELECT * FROM job_postings WHERE id = ?', [id]);
      res.status(201).json(
        formatJob({
          ...created,
          total_resumes: 0,
          screened_resumes: 0,
          current_screened_resumes: 0,
          outdated_resumes: 0,
          failed_resumes: 0,
          shortlisted_resumes: 0,
          top_score: null,
        })
      );
    } catch (err: any) {
      console.error('Error creating job:', err);
      res.status(500).json({ error: err?.message || 'Failed to create job posting' });
    }
  });

  // 3. Get single job posting with its resumes
  app.get('/api/jobs/:id', async (req: Request, res: Response) => {
    try {
      const job = await queryOne(
        `SELECT 
          j.*,
          COUNT(r.id) as total_resumes,
          SUM(CASE WHEN r.assessment_status = 'current' AND r.status = 'screened' AND r.is_fallback = 0 AND r.scoring_rules_version >= ${SCORING_RULES_VERSION} THEN 1 ELSE 0 END) as current_screened_resumes,
          SUM(CASE WHEN r.status = 'screened' THEN 1 ELSE 0 END) as screened_resumes,
          SUM(CASE WHEN r.assessment_status IN ('outdated', 'legacy', 'incomplete') THEN 1 ELSE 0 END) as outdated_resumes,
          SUM(CASE WHEN r.assessment_status = 'failed' OR r.status = 'error' THEN 1 ELSE 0 END) as failed_resumes,
          SUM(CASE WHEN r.is_shortlisted = 1 THEN 1 ELSE 0 END) as shortlisted_resumes,
          MAX(CASE WHEN r.assessment_status = 'current' AND r.status = 'screened' AND r.is_fallback = 0 AND r.scoring_rules_version >= ${SCORING_RULES_VERSION} THEN r.match_score ELSE NULL END) as top_score
        FROM job_postings j
        LEFT JOIN resumes r ON r.job_id = j.id
        WHERE j.id = ?
        GROUP BY j.id`,
        [req.params.id]
      );
      if (!job) {
        return res.status(404).json({ error: 'Job posting not found' });
      }

      const resumes = await queryAll(
        `SELECT * FROM resumes
         WHERE job_id = ?
         ORDER BY
           CASE WHEN assessment_status = 'current' THEN 0 ELSE 1 END ASC,
           match_score DESC NULLS LAST,
           created_at DESC`,
        [req.params.id]
      );

      res.json({
        job: formatJob(job),
        resumes: resumes.map(formatResume),
      });
    } catch (err: any) {
      console.error('Error fetching job details:', err);
      res.status(500).json({ error: err?.message || 'Failed to fetch job details' });
    }
  });

  // 4. Update job posting (marks existing current assessments as 'outdated' when criteria change!)
  app.put('/api/jobs/:id', async (req: Request, res: Response) => {
    try {
      const { title, clientName, description } = req.body;
      const existing = await queryOne('SELECT * FROM job_postings WHERE id = ?', [req.params.id]);
      if (!existing) {
        return res.status(404).json({ error: 'Job posting not found' });
      }

      const existingFormatted = formatJob(existing);
      const oldVersion = Number(existing.criteria_version) || 1;
      const candidateNorm = normalizeCriteriaForStorage(req.body, oldVersion);

      const criteriaChanged =
        criteriaFingerprint(existingFormatted.criteria) !== criteriaFingerprint(candidateNorm.criteria) ||
        existing.description.trim() !== String(description).trim();

      const nextVersion = criteriaChanged ? oldVersion + 1 : oldVersion;
      candidateNorm.criteria.version = nextVersion;

      const now = new Date().toISOString();

      await executeRun(
        `UPDATE job_postings SET 
          title = ?, client_name = ?, description = ?, ideal_skills = ?,
          experience_range = ?, qualifications = ?, must_haves = ?,
          criteria_json = ?, criteria_version = ?, criteria_confirmed = ?,
          location_enabled = ?, location_city = ?, location_nearby = ?,
          updated_at = ?
         WHERE id = ?`,
        [
          String(title).trim(),
          clientName?.trim() || null,
          String(description).trim(),
          JSON.stringify(candidateNorm.idealSkills),
          candidateNorm.experienceRange,
          candidateNorm.qualifications,
          candidateNorm.mustHaves,
          JSON.stringify(candidateNorm.criteria),
          nextVersion,
          candidateNorm.criteria.confirmed ? 1 : 0,
          candidateNorm.locationEnabled ? 1 : 0,
          candidateNorm.locationCity,
          JSON.stringify(candidateNorm.locationNearby),
          now,
          req.params.id,
        ]
      );

      // Mark affected current assessments as needing re-screening without deleting records or shortlists!
      let markedOutdated = 0;
      if (criteriaChanged) {
        const countRow = await queryOne(
          `SELECT COUNT(*) as cnt FROM resumes WHERE job_id = ? AND assessment_status = 'current'`,
          [req.params.id]
        );
        markedOutdated = Number(countRow?.cnt) || 0;
        await executeRun(
          `UPDATE resumes
           SET assessment_status = 'outdated'
           WHERE job_id = ? AND assessment_status = 'current'`,
          [req.params.id]
        );
      }

      const updated = await queryOne('SELECT * FROM job_postings WHERE id = ?', [req.params.id]);
      res.json({
        ...formatJob(updated),
        criteriaChanged,
        markedOutdated,
      });
    } catch (err: any) {
      console.error('Error updating job:', err);
      res.status(500).json({ error: err?.message || 'Failed to update job' });
    }
  });

  // 5. Delete job posting
  app.delete('/api/jobs/:id', async (req: Request, res: Response) => {
    try {
      const resumes = await queryAll('SELECT file_path FROM resumes WHERE job_id = ?', [req.params.id]);
      for (const r of resumes) {
        if (r.file_path && fs.existsSync(r.file_path)) {
          try {
            fs.unlinkSync(r.file_path);
          } catch {
            // ignore
          }
        }
      }

      await executeRun('DELETE FROM resumes WHERE job_id = ?', [req.params.id]);
      await executeRun('DELETE FROM job_postings WHERE id = ?', [req.params.id]);
      res.json({ success: true });
    } catch (err: any) {
      console.error('Error deleting job:', err);
      res.status(500).json({ error: err?.message || 'Failed to delete job' });
    }
  });

  // 6. Resume Intake: Upload multiple files (PDF with paced OCR support, DOCX, DOC, TXT)
  app.post(
    '/api/jobs/:id/resumes/upload',
    (req: Request, res: Response, next: NextFunction) => {
      upload.array('files', 50)(req, res, (err) => {
        if (err) {
          if (err.code === 'LIMIT_UNEXPECTED_FILE' || err.code === 'LIMIT_FILE_COUNT') {
            return res.status(400).json({
              error:
                'Batch upload limit exceeded: You attempted to upload more than 50 files. The maximum per batch is 50 files. Please upload your resumes in multiple batches.',
            });
          }
          return res.status(400).json({ error: err.message || 'File upload error' });
        }
        next();
      });
    },
    async (req: Request, res: Response) => {
      try {
        const jobId = req.params.id;
        const job = await queryOne('SELECT * FROM job_postings WHERE id = ?', [jobId]);
        if (!job) {
          return res.status(404).json({ error: 'Job posting not found' });
        }

        const files = (req.files as Express.Multer.File[]) || [];
        if (files.length === 0) {
          return res.status(400).json({ error: 'No files were uploaded.' });
        }

        if (files.length > 50) {
          return res.status(400).json({
            error: `Batch upload limit exceeded: You attempted to upload ${files.length} files. The maximum per batch is 50 files. Please upload your resumes in multiple batches.`,
          });
        }

        const addedResumes: any[] = [];
        const errors: { filename: string; error: string }[] = [];
        const outcomes: BatchUploadOutcomeItem[] = [];
        const duplicateWarnings: string[] = [];

        for (const file of files) {
          try {
            const buffer = fs.readFileSync(file.path);
            const parsed = await extractTextFromFile(buffer, file.originalname, file.mimetype);

            if (parsed.insufficientForScreening) {
              const reason =
                parsed.insufficientReason ||
                'Document contains insufficient readable text (only unreadable pages, headers, or page numbers). Please upload a clearer file or use Paste Resume Text.';
              errors.push({
                filename: file.originalname,
                error: reason,
              });
              outcomes.push({
                filename: file.originalname,
                outcome: 'failed',
                warnings: parsed.warnings,
                missingPages: parsed.missingPages,
                error: reason,
              });
              // Clean up unusable uploaded file
              try {
                fs.unlinkSync(file.path);
              } catch {
                // ignore
              }
              continue;
            }

            const candidateName = parsed.candidateNameGuess || guessCandidateName(parsed.text, file.originalname);
            const resumeId = 'res_' + crypto.randomUUID().slice(0, 12);
            const now = new Date().toISOString();
            const ext = path.extname(file.originalname).replace('.', '').toLowerCase();

            const existingDup = await findDuplicateResume(jobId, candidateName);
            let duplicateWarning: string | null = null;
            if (existingDup) {
              const formattedDate = new Date(existingDup.created_at).toLocaleDateString('en-US', {
                month: 'short',
                day: 'numeric',
                year: 'numeric',
              });
              duplicateWarning = `Possible duplicate of ${existingDup.candidate_name} added on ${formattedDate}`;
              duplicateWarnings.push(duplicateWarning);
            }

            const hasMissingPages =
              parsed.extractionStatus === 'incomplete' || (parsed.missingPages && parsed.missingPages.length > 0);
            const initialAssessmentStatus = hasMissingPages ? 'incomplete' : 'pending';
            const initialNote = hasMissingPages
              ? `Document extraction is incomplete (page(s) ${parsed.missingPages.join(', ')} lacked readable text). Retry OCR or supply replacement text before ranking.`
              : null;

            await executeRun(
              `INSERT INTO resumes (
                id, job_id, candidate_name, source_type, file_name, file_path, file_type, file_size,
                extracted_text, extraction_status, extraction_warnings, missing_pages,
                created_at, status, assessment_status, screening_notes, is_shortlisted, duplicate_warning
              ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
              [
                resumeId,
                jobId,
                candidateName,
                'file',
                file.originalname,
                file.path,
                ext,
                file.size,
                parsed.text,
                parsed.extractionStatus,
                JSON.stringify(parsed.warnings || []),
                JSON.stringify(parsed.missingPages || []),
                now,
                'pending',
                initialAssessmentStatus,
                initialNote,
                0,
                duplicateWarning,
              ]
            );

            const inserted = await queryOne('SELECT * FROM resumes WHERE id = ?', [resumeId]);
            const formatted = formatResume(inserted);
            addedResumes.push(formatted);

            const fileOutcome: BatchUploadOutcomeItem['outcome'] = hasMissingPages
              ? 'flagged_incomplete'
              : parsed.extractionStatus === 'ocr_applied'
              ? 'added_with_ocr'
              : 'added';

            outcomes.push({
              filename: file.originalname,
              outcome: fileOutcome,
              candidateName: formatted.candidate_name,
              resumeId: formatted.id,
              warnings: parsed.warnings,
              missingPages: parsed.missingPages,
            });
          } catch (fileErr: any) {
            console.error('Error parsing file:', file.originalname, fileErr);
            let errMsg = fileErr?.message || 'Failed to parse file';
            if (errMsg.startsWith(`Failed to parse ${file.originalname}: `)) {
              errMsg = errMsg.replace(`Failed to parse ${file.originalname}: `, '');
            }
            errors.push({
              filename: file.originalname,
              error: errMsg,
            });
            outcomes.push({
              filename: file.originalname,
              outcome: 'failed',
              error: errMsg,
            });
            try {
              if (fs.existsSync(file.path)) fs.unlinkSync(file.path);
            } catch {
              // ignore
            }
          }
        }

        res.json({
          added: addedResumes,
          errors,
          outcomes,
          duplicateWarnings,
          totalUploaded: files.length,
          successful: addedResumes.length,
        });
      } catch (err: any) {
        console.error('Upload handler error:', err);
        res.status(500).json({ error: err?.message || 'Upload failed' });
      }
    }
  );

  // 7. Resume Intake: Paste Resume Text
  app.post('/api/jobs/:id/resumes/paste', async (req: Request, res: Response) => {
    try {
      const jobId = req.params.id;
      const { candidateName, pastedText } = req.body;

      if (!pastedText || !pastedText.trim()) {
        return res.status(400).json({ error: 'Resume text is required.' });
      }

      const sufficiency = isDocumentTextSufficient(String(pastedText));
      if (!sufficiency.sufficient) {
        return res.status(400).json({
          error:
            sufficiency.reason ||
            'Pasted text is too short or contains only headers/page numbers. Please paste the full résumé content.',
        });
      }

      const job = await queryOne('SELECT * FROM job_postings WHERE id = ?', [jobId]);
      if (!job) {
        return res.status(404).json({ error: 'Job posting not found' });
      }

      const cleanText = String(pastedText).trim();
      const finalName = candidateName?.trim() || guessCandidateName(cleanText, 'Pasted_Resume');
      const resumeId = 'res_' + crypto.randomUUID().slice(0, 12);
      const now = new Date().toISOString();

      const existingDup = await findDuplicateResume(jobId, finalName);
      let duplicateWarning: string | null = null;
      if (existingDup) {
        const formattedDate = new Date(existingDup.created_at).toLocaleDateString('en-US', {
          month: 'short',
          day: 'numeric',
          year: 'numeric',
        });
        duplicateWarning = `Possible duplicate of ${existingDup.candidate_name} added on ${formattedDate}`;
      }

      await executeRun(
        `INSERT INTO resumes (
          id, job_id, candidate_name, source_type, pasted_text, extracted_text,
          extraction_status, extraction_warnings, missing_pages,
          created_at, status, assessment_status, is_shortlisted, duplicate_warning
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
        [
          resumeId,
          jobId,
          finalName,
          'pasted',
          cleanText,
          cleanText,
          'complete',
          '[]',
          '[]',
          now,
          'pending',
          'pending',
          0,
          duplicateWarning,
        ]
      );

      const inserted = await queryOne('SELECT * FROM resumes WHERE id = ?', [resumeId]);
      res.status(201).json({
        ...formatResume(inserted),
        duplicateWarning,
      });
    } catch (err: any) {
      console.error('Error saving pasted resume:', err);
      res.status(500).json({ error: err?.message || 'Failed to save pasted resume' });
    }
  });

  // 7b. Retry OCR on an incomplete PDF resume (routed through shared Gemini pacer)
  app.post('/api/resumes/:id/retry-ocr', async (req: Request, res: Response) => {
    try {
      const resume = await queryOne('SELECT * FROM resumes WHERE id = ?', [req.params.id]);
      if (!resume) {
        return res.status(404).json({ error: 'Resume not found' });
      }
      if (resume.source_type !== 'file' || !resume.file_path || !fs.existsSync(resume.file_path)) {
        return res.status(400).json({
          error: 'Original uploaded file is not available for OCR retry. Use Replace Text instead.',
        });
      }

      const buffer = fs.readFileSync(resume.file_path);
      const parsed = await extractTextFromFile(buffer, resume.file_name || 'resume.pdf', undefined, {
        allowOcr: true,
      });

      const hasMissingPages =
        parsed.insufficientForScreening ||
        parsed.extractionStatus === 'incomplete' ||
        parsed.missingPages.length > 0;

      const nextAssessmentStatus = hasMissingPages ? 'incomplete' : 'pending';
      const nextNote = hasMissingPages
        ? `OCR retry completed, but page(s) ${parsed.missingPages.join(', ') || '1+'} still lacked readable text. Supply replacement text before ranking.`
        : null;

      await executeRun(
        `UPDATE resumes SET
          extracted_text = ?,
          extraction_status = ?,
          extraction_warnings = ?,
          missing_pages = ?,
          status = 'pending',
          assessment_status = ?,
          match_score = NULL,
          screening_notes = ?
         WHERE id = ?`,
        [
          parsed.text,
          parsed.extractionStatus,
          JSON.stringify(parsed.warnings || []),
          JSON.stringify(parsed.missingPages || []),
          nextAssessmentStatus,
          nextNote,
          resume.id,
        ]
      );

      const updated = await queryOne('SELECT * FROM resumes WHERE id = ?', [resume.id]);
      res.json({
        success: !hasMissingPages,
        resume: formatResume(updated),
        warnings: parsed.warnings,
        missingPages: parsed.missingPages,
      });
    } catch (err: any) {
      res.status(500).json({ error: err?.message || 'Failed to retry OCR' });
    }
  });

  // 7c. Supply complete replacement text for an incomplete/scanned resume
  app.put('/api/resumes/:id/text', async (req: Request, res: Response) => {
    try {
      const { text, candidateName } = req.body || {};
      const resume = await queryOne('SELECT * FROM resumes WHERE id = ?', [req.params.id]);
      if (!resume) {
        return res.status(404).json({ error: 'Resume not found' });
      }
      if (!text || !String(text).trim()) {
        return res.status(400).json({ error: 'Replacement resume text is required.' });
      }

      const sufficiency = isDocumentTextSufficient(String(text));
      if (!sufficiency.sufficient) {
        return res.status(400).json({
          error:
            sufficiency.reason ||
            'Replacement text is too short or lacks readable content. Please paste the full résumé.',
        });
      }

      const cleanText = String(text).trim();
      const updatedName = candidateName?.trim() ? String(candidateName).trim() : resume.candidate_name;

      await executeRun(
        `UPDATE resumes SET
          candidate_name = ?,
          pasted_text = ?,
          extracted_text = ?,
          extraction_status = 'complete',
          extraction_warnings = '[]',
          missing_pages = '[]',
          status = 'pending',
          assessment_status = 'pending',
          match_score = NULL,
          screening_notes = NULL
         WHERE id = ?`,
        [updatedName, cleanText, cleanText, resume.id]
      );

      const updated = await queryOne('SELECT * FROM resumes WHERE id = ?', [resume.id]);
      res.json({
        success: true,
        resume: formatResume(updated),
      });
    } catch (err: any) {
      res.status(500).json({ error: err?.message || 'Failed to save replacement text' });
    }
  });

  // Helper to select target resumes for both screening routes
  async function selectResumesForScreening(
    jobId: string,
    resumeIds?: string[],
    rescreenAll?: boolean
  ): Promise<any[]> {
    if (Array.isArray(resumeIds) && resumeIds.length > 0) {
      const placeholders = resumeIds.map(() => '?').join(',');
      return queryAll(
        `SELECT * FROM resumes WHERE job_id = ? AND id IN (${placeholders})`,
        [jobId, ...resumeIds]
      );
    }
    if (rescreenAll) {
      return queryAll('SELECT * FROM resumes WHERE job_id = ?', [jobId]);
    }
    return queryAll(
      `SELECT * FROM resumes
       WHERE job_id = ?
         AND (assessment_status IN ('pending', 'outdated', 'legacy', 'failed') OR status != 'screened')
         AND assessment_status != 'incomplete'`,
      [jobId]
    );
  }

  // 8. Screening with Live Progress SSE Stream (shared paced coordinator, default 1 in-flight Gemini call)
  app.post('/api/jobs/:id/screen-stream', async (req: Request, res: Response) => {
    try {
      const jobId = req.params.id;
      const { resumeIds, rescreenAll } = req.body || {};

      const jobRow = await queryOne('SELECT * FROM job_postings WHERE id = ?', [jobId]);
      if (!jobRow) {
        return res.status(404).json({ error: 'Job posting not found' });
      }
      const formattedJob = formatJob(jobRow);

      const jobContext: JobContext = {
        title: formattedJob.title,
        clientName: formattedJob.client_name,
        description: formattedJob.description,
        criteria: formattedJob.criteria,
      };

      const resumesToScreen = await selectResumesForScreening(jobId, resumeIds, rescreenAll);
      const total = resumesToScreen.length;

      res.setHeader('Content-Type', 'text/event-stream');
      res.setHeader('Cache-Control', 'no-cache');
      res.setHeader('Connection', 'keep-alive');
      res.flushHeaders?.();

      if (total === 0) {
        res.write(
          `data: ${JSON.stringify({
            type: 'complete',
            screenedCount: 0,
            succeededCount: 0,
            failedCount: 0,
            total: 0,
            paused: false,
            resumes: [],
          })}\n\n`
        );
        return res.end();
      }

      res.write(`data: ${JSON.stringify({ type: 'start', total, screened: 0, succeeded: 0, failed: 0 })}\n\n`);

      const summary = await runPacedScreeningBatch({
        jobId,
        jobContext,
        resumes: resumesToScreen,
        onProgress: (ev) => {
          res.write(
            `data: ${JSON.stringify({
              type: 'progress',
              screened: ev.screened,
              succeeded: ev.succeeded,
              failed: ev.failed,
              total: ev.total,
              candidateName: ev.candidateName,
            })}\n\n`
          );
        },
        onPaused: (pauseInfo) => {
          res.write(
            `data: ${JSON.stringify({
              type: 'paused',
              ...pauseInfo,
            })}\n\n`
          );
        },
      });

      const updatedResumes = await queryAll(
        `SELECT * FROM resumes
         WHERE job_id = ?
         ORDER BY
           CASE WHEN assessment_status = 'current' THEN 0 ELSE 1 END ASC,
           match_score DESC NULLS LAST,
           created_at DESC`,
        [jobId]
      );

      res.write(
        `data: ${JSON.stringify({
          type: 'complete',
          scoringRulesVersion: SCORING_RULES_VERSION,
          screenedCount: summary.attemptedCount,
          succeededCount: summary.succeededCount,
          failedCount: summary.failedCount,
          incompleteCount: summary.incompleteCount,
          total,
          paused: summary.paused,
          pauseReason: summary.pauseReason,
          pauseCode: summary.pauseCode,
          quotaScope: summary.quotaScope,
          retryAfterSeconds: summary.retryAfterSeconds,
          resumeAt: summary.resumeAt,
          resumes: updatedResumes.map(formatResume),
        })}\n\n`
      );
      res.end();
    } catch (err: any) {
      console.error('Screening stream error:', err);
      res.write(`data: ${JSON.stringify({ type: 'error', error: err?.message || 'Screening failed' })}\n\n`);
      res.end();
    }
  });

  // 8b. Standard non-streaming screening route (EXACT SAME shared paced coordinator)
  app.post('/api/jobs/:id/screen', async (req: Request, res: Response) => {
    try {
      const jobId = req.params.id;
      const { resumeIds, rescreenAll } = req.body || {};

      const jobRow = await queryOne('SELECT * FROM job_postings WHERE id = ?', [jobId]);
      if (!jobRow) {
        return res.status(404).json({ error: 'Job posting not found' });
      }
      const formattedJob = formatJob(jobRow);

      const jobContext: JobContext = {
        title: formattedJob.title,
        clientName: formattedJob.client_name,
        description: formattedJob.description,
        criteria: formattedJob.criteria,
      };

      const resumesToScreen = await selectResumesForScreening(jobId, resumeIds, rescreenAll);

      if (resumesToScreen.length === 0) {
        return res.json({
          success: true,
          message: 'No resumes required screening.',
          scoringRulesVersion: SCORING_RULES_VERSION,
          screenedCount: 0,
          succeededCount: 0,
          failedCount: 0,
          paused: false,
          resumes: [],
        });
      }

      const summary = await runPacedScreeningBatch({
        jobId,
        jobContext,
        resumes: resumesToScreen,
      });

      const updatedResumes = await queryAll(
        `SELECT * FROM resumes
         WHERE job_id = ?
         ORDER BY
           CASE WHEN assessment_status = 'current' THEN 0 ELSE 1 END ASC,
           match_score DESC NULLS LAST,
           created_at DESC`,
        [jobId]
      );

      res.json({
        success: !summary.paused && summary.failedCount === 0,
        scoringRulesVersion: SCORING_RULES_VERSION,
        screenedCount: summary.attemptedCount,
        succeededCount: summary.succeededCount,
        failedCount: summary.failedCount,
        incompleteCount: summary.incompleteCount,
        paused: summary.paused,
        pauseReason: summary.pauseReason,
        pauseCode: summary.pauseCode,
        quotaScope: summary.quotaScope,
        retryAfterSeconds: summary.retryAfterSeconds,
        resumeAt: summary.resumeAt,
        resumes: updatedResumes.map(formatResume),
      });
    } catch (err: any) {
      console.error('Screening process error:', err);
      res.status(500).json({ error: err?.message || 'Screening failed' });
    }
  });

  // 9. Shortlist toggle
  app.patch('/api/resumes/:id/shortlist', async (req: Request, res: Response) => {
    try {
      const { shortlisted } = req.body;
      const val = shortlisted ? 1 : 0;
      await executeRun('UPDATE resumes SET is_shortlisted = ? WHERE id = ?', [val, req.params.id]);
      const updated = await queryOne('SELECT * FROM resumes WHERE id = ?', [req.params.id]);
      if (!updated) {
        return res.status(404).json({ error: 'Resume not found' });
      }

      res.json(formatResume(updated));
    } catch (err: any) {
      res.status(500).json({ error: err?.message || 'Failed to update shortlist status' });
    }
  });

  // 10. Update candidate name inline
  app.patch('/api/resumes/:id/name', async (req: Request, res: Response) => {
    try {
      const { candidateName } = req.body;
      if (!candidateName || !candidateName.trim()) {
        return res.status(400).json({ error: 'Candidate name cannot be empty' });
      }

      const existingResume = await queryOne('SELECT job_id FROM resumes WHERE id = ?', [req.params.id]);
      let duplicateWarning: string | null = null;
      if (existingResume) {
        const dup = await findDuplicateResume(existingResume.job_id, candidateName.trim());
        if (dup && dup.id !== req.params.id) {
          const formattedDate = new Date(dup.created_at).toLocaleDateString('en-US', {
            month: 'short',
            day: 'numeric',
            year: 'numeric',
          });
          duplicateWarning = `Possible duplicate of ${dup.candidate_name} added on ${formattedDate}`;
        }
      }

      await executeRun('UPDATE resumes SET candidate_name = ?, duplicate_warning = ? WHERE id = ?', [
        candidateName.trim(),
        duplicateWarning,
        req.params.id,
      ]);
      const updated = await queryOne('SELECT * FROM resumes WHERE id = ?', [req.params.id]);
      res.json(formatResume(updated));
    } catch (err: any) {
      res.status(500).json({ error: err?.message || 'Failed to update resume' });
    }
  });

  // 11. Delete resume record
  app.delete('/api/resumes/:id', async (req: Request, res: Response) => {
    try {
      const resume = await queryOne('SELECT file_path FROM resumes WHERE id = ?', [req.params.id]);
      if (resume?.file_path && fs.existsSync(resume.file_path)) {
        try {
          fs.unlinkSync(resume.file_path);
        } catch {
          // ignore
        }
      }
      await executeRun('DELETE FROM resumes WHERE id = ?', [req.params.id]);
      res.json({ success: true });
    } catch (err: any) {
      res.status(500).json({ error: err?.message || 'Failed to delete resume' });
    }
  });

  // 11b. Delete all resumes for a job posting
  app.delete('/api/jobs/:id/resumes', async (req: Request, res: Response) => {
    try {
      const jobId = req.params.id;
      const job = await queryOne('SELECT id FROM job_postings WHERE id = ?', [jobId]);
      if (!job) {
        return res.status(404).json({ error: 'Job posting not found' });
      }

      const resumes = await queryAll('SELECT file_path FROM resumes WHERE job_id = ?', [jobId]);
      for (const r of resumes) {
        if (r.file_path && fs.existsSync(r.file_path)) {
          try {
            fs.unlinkSync(r.file_path);
          } catch {
            // ignore
          }
        }
      }

      await executeRun('DELETE FROM resumes WHERE job_id = ?', [jobId]);
      res.json({ success: true, count: resumes.length });
    } catch (err: any) {
      res.status(500).json({ error: err?.message || 'Failed to delete all resumes' });
    }
  });

  // 12. Download Shortlisted CVs bundle (ZIP) — requires Authorization header (no query token!)
  app.get('/api/jobs/:id/download-shortlisted', async (req: Request, res: Response) => {
    try {
      const jobId = req.params.id;
      const job = await queryOne('SELECT * FROM job_postings WHERE id = ?', [jobId]);
      if (!job) {
        return res.status(404).send('Job posting not found');
      }

      const downloadAll = req.query.all === 'true';
      const query = downloadAll
        ? 'SELECT * FROM resumes WHERE job_id = ? ORDER BY match_score DESC NULLS LAST'
        : 'SELECT * FROM resumes WHERE job_id = ? AND is_shortlisted = 1 ORDER BY match_score DESC NULLS LAST';

      const resumes = await queryAll(query, [jobId]);

      if (resumes.length === 0) {
        return res.status(400).send('No shortlisted resumes found to download. Please shortlist candidates first.');
      }

      await bundleShortlistedResumesToZip(resumes, job.title, res);
    } catch (err: any) {
      console.error('Error generating ZIP download:', err);
      if (!res.headersSent) {
        res.status(500).send('Failed to generate ZIP: ' + (err?.message || 'Server error'));
      }
    }
  });

  // 13. Download single resume (original file or generated PDF) — requires Authorization header (no query token!)
  app.get('/api/resumes/:id/file', async (req: Request, res: Response) => {
    try {
      const resume = await queryOne(
        'SELECT r.*, j.title as job_title FROM resumes r JOIN job_postings j ON r.job_id = j.id WHERE r.id = ?',
        [req.params.id]
      );
      if (!resume) {
        return res.status(404).send('Resume not found');
      }

      if (resume.source_type === 'file' && resume.file_path && fs.existsSync(resume.file_path)) {
        return res.download(resume.file_path, resume.file_name || 'Resume');
      }

      const pdfBuffer = await generatePdfBufferForResume(resume, resume.job_title);
      const safeName = (resume.candidate_name || 'Candidate').replace(/[^a-zA-Z0-9_\-\s]/g, '').trim();
      res.setHeader('Content-Type', 'application/pdf');
      res.setHeader('Content-Disposition', `attachment; filename="Okos_TalentIQ_${safeName}_Dossier.pdf"`);
      res.send(pdfBuffer);
    } catch (err: any) {
      console.error('Error serving resume file:', err);
      if (!res.headersSent) {
        res.status(500).send('Error downloading resume');
      }
    }
  });

  // Ensure unmatched /api routes ALWAYS return JSON 404 and NEVER fall through to Vite/SPA index.html
  app.all('/api/*', (req: Request, res: Response) => {
    res.status(404).json({
      error: `API endpoint not found: ${req.method} ${req.originalUrl}`,
    });
  });

  // --- Serve Vite Frontend in Dev / Static Build in Prod ---
  if (!isProd) {
    const vite = await createViteServer({
      server: { middlewareMode: true, hmr: false },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.resolve(process.cwd(), 'dist');
    if (fs.existsSync(distPath)) {
      app.use(express.static(distPath));
      app.get('*', (_req: Request, res: Response) => {
        res.sendFile(path.join(distPath, 'index.html'));
      });
    }
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`\n======================================================`);
    console.log(` Okos TalentIQ Screener Server running on port ${PORT}`);
    console.log(` Public URL: http://localhost:${PORT}`);
    console.log(` Gemini Model: ${getConfiguredGeminiModel()} (max concurrency: ${getGeminiMaxConcurrency()})`);
    console.log(` Access Gate: ${getConfiguredAppPassword() ? 'Configured via APP_PASSWORD secret' : 'Awaiting APP_PASSWORD configuration'}`);
    console.log(`======================================================\n`);
  });
}

main().catch((err) => {
  console.error('Fatal server startup error:', err);
  process.exit(1);
});
