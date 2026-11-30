import initSqlJs, { Database, SqlJsStatic } from 'sql.js';
import fs from 'fs';
import path from 'path';

const DATA_DIR = path.resolve(process.cwd(), 'data');
const DB_PATH = path.join(DATA_DIR, 'screener.sqlite');
const UPLOADS_DIR = path.resolve(process.cwd(), 'uploads');

if (!fs.existsSync(DATA_DIR)) {
  fs.mkdirSync(DATA_DIR, { recursive: true });
}

if (!fs.existsSync(UPLOADS_DIR)) {
  fs.mkdirSync(UPLOADS_DIR, { recursive: true });
}

let dbInstance: Database | null = null;
let SQL: SqlJsStatic | null = null;

export async function getDb(): Promise<Database> {
  if (dbInstance) {
    return dbInstance;
  }

  SQL = await initSqlJs();

  if (fs.existsSync(DB_PATH)) {
    const fileBuffer = fs.readFileSync(DB_PATH);
    dbInstance = new SQL.Database(fileBuffer);
  } else {
    dbInstance = new SQL.Database();
  }

  initTables(dbInstance);
  saveDb();
  return dbInstance;
}

export function saveDb(): void {
  if (!dbInstance) return;
  try {
    const data = dbInstance.export();
    const buffer = Buffer.from(data);
    fs.writeFileSync(DB_PATH, buffer);
  } catch (err) {
    console.error('Error saving SQLite database to disk:', err);
  }
}

function safeAddColumn(db: Database, sql: string): void {
  try {
    db.run(sql);
  } catch {
    // Column already exists
  }
}

function initTables(db: Database): void {
  db.run(`
    CREATE TABLE IF NOT EXISTS job_postings (
      id TEXT PRIMARY KEY,
      title TEXT NOT NULL,
      client_name TEXT,
      description TEXT NOT NULL,
      ideal_skills TEXT,
      experience_range TEXT,
      qualifications TEXT,
      must_haves TEXT,
      criteria_json TEXT,
      criteria_version INTEGER NOT NULL DEFAULT 1,
      criteria_confirmed INTEGER NOT NULL DEFAULT 0,
      location_enabled INTEGER NOT NULL DEFAULT 0,
      location_city TEXT,
      location_nearby TEXT,
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );
  `);

  db.run(`
    CREATE TABLE IF NOT EXISTS resumes (
      id TEXT PRIMARY KEY,
      job_id TEXT NOT NULL,
      candidate_name TEXT NOT NULL,
      source_type TEXT NOT NULL,
      file_name TEXT,
      file_path TEXT,
      file_type TEXT,
      file_size INTEGER,
      pasted_text TEXT,
      extracted_text TEXT NOT NULL,
      created_at TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'pending',
      assessment_status TEXT NOT NULL DEFAULT 'pending',
      match_score INTEGER,
      summary TEXT,
      matching_skills TEXT,
      missing_skills TEXT,
      recommendation TEXT,
      mandatory_eligibility TEXT,
      location_status TEXT,
      detected_city TEXT,
      willingness_to_relocate TEXT,
      is_provisional INTEGER NOT NULL DEFAULT 0,
      unconfirmed_points REAL NOT NULL DEFAULT 0,
      criteria_version INTEGER,
      scoring_rules_version INTEGER,
      assessment_json TEXT,
      extraction_status TEXT NOT NULL DEFAULT 'complete',
      extraction_warnings TEXT,
      missing_pages TEXT,
      assessment_history TEXT,
      active_attempt_id TEXT,
      is_shortlisted INTEGER NOT NULL DEFAULT 0,
      screening_notes TEXT,
      experience_detected TEXT,
      qualifications_detected TEXT,
      duplicate_warning TEXT,
      is_fallback INTEGER NOT NULL DEFAULT 0,
      FOREIGN KEY (job_id) REFERENCES job_postings(id) ON DELETE CASCADE
    );
  `);

  // Non-destructive migrations for existing databases (preserves all jobs, resumes, files, and shortlists)
  safeAddColumn(db, 'ALTER TABLE job_postings ADD COLUMN criteria_json TEXT;');
  safeAddColumn(db, 'ALTER TABLE job_postings ADD COLUMN criteria_version INTEGER NOT NULL DEFAULT 1;');
  safeAddColumn(db, 'ALTER TABLE job_postings ADD COLUMN criteria_confirmed INTEGER NOT NULL DEFAULT 0;');
  safeAddColumn(db, 'ALTER TABLE job_postings ADD COLUMN location_enabled INTEGER NOT NULL DEFAULT 0;');
  safeAddColumn(db, 'ALTER TABLE job_postings ADD COLUMN location_city TEXT;');
  safeAddColumn(db, 'ALTER TABLE job_postings ADD COLUMN location_nearby TEXT;');

  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN duplicate_warning TEXT;');
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN is_fallback INTEGER DEFAULT 0;');
  safeAddColumn(db, "ALTER TABLE resumes ADD COLUMN assessment_status TEXT NOT NULL DEFAULT 'pending';");
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN mandatory_eligibility TEXT;');
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN location_status TEXT;');
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN detected_city TEXT;');
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN willingness_to_relocate TEXT;');
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN is_provisional INTEGER NOT NULL DEFAULT 0;');
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN unconfirmed_points REAL NOT NULL DEFAULT 0;');
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN criteria_version INTEGER;');
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN scoring_rules_version INTEGER;');
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN assessment_json TEXT;');
  safeAddColumn(db, "ALTER TABLE resumes ADD COLUMN extraction_status TEXT NOT NULL DEFAULT 'complete';");
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN extraction_warnings TEXT;');
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN missing_pages TEXT;');
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN assessment_history TEXT;');
  safeAddColumn(db, 'ALTER TABLE resumes ADD COLUMN active_attempt_id TEXT;');

  // Migrate pre-existing assessments without deleting any records or shortlists:
  // 0. Ensure pasted resumes always use their full pasted_text instead of shortened seeded summaries
  db.run(`
    UPDATE resumes
    SET extracted_text = pasted_text
    WHERE source_type = 'pasted'
      AND pasted_text IS NOT NULL
      AND LENGTH(TRIM(pasted_text)) > 0
      AND (extracted_text IS NULL OR LENGTH(pasted_text) > LENGTH(extracted_text));
  `);

  // 1. Old screened rows (no structured assessment_json, or legacy keyword fallback scores) -> 'legacy'
  db.run(`
    UPDATE resumes
    SET assessment_status = 'legacy'
    WHERE status = 'screened'
      AND (assessment_json IS NULL OR assessment_json = '' OR is_fallback = 1)
      AND assessment_status != 'legacy';
  `);

  // 2. Failed rows -> 'failed' and ensure no stale numeric score is shown
  db.run(`
    UPDATE resumes
    SET assessment_status = 'failed', match_score = NULL
    WHERE status = 'error' AND assessment_status != 'failed';
  `);

  // 3. Current rows evaluated under older scoring rules version (< 3) -> 'outdated'
  db.run(`
    UPDATE resumes
    SET assessment_status = 'outdated'
    WHERE assessment_status = 'current'
      AND (scoring_rules_version IS NULL OR scoring_rules_version < 3);
  `);

  // Seed sample job posting if empty
  const countRes = db.exec("SELECT COUNT(*) as cnt FROM job_postings");
  const count = countRes.length > 0 && countRes[0].values.length > 0 ? (countRes[0].values[0][0] as number) : 0;
  if (count === 0) {
    seedInitialData(db);
    // Mark seeded sample scores as previous/legacy assessments until screened live with Gemini
    db.run(`UPDATE resumes SET assessment_status = 'legacy' WHERE status = 'screened' AND assessment_json IS NULL;`);
  }
}

function seedInitialData(db: Database): void {
  const sampleJobId = 'job_sample_stat_audit_01';
  const now = new Date().toISOString();

  const insertJob = `
    INSERT INTO job_postings (
      id, title, client_name, description, ideal_skills, experience_range, qualifications, must_haves, created_at, updated_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
  `;

  db.run(insertJob, [
    sampleJobId,
    'Senior Executive - Statutory Audit & Ind AS',
    'Sterling Capital Advisory (Internal CA Firm Client)',
    `Responsible for executing statutory audits, tax audits, and limited reviews for listed and mid-market private limited companies under Indian Accounting Standards (Ind AS).
Candidate will lead audit teams of 2-3 Article Assistants, manage vouching, internal financial controls (IFC) testing, CARO 2020 reporting, and draft financial statements notes.
Will coordinate directly with client finance controllers and audit partners for closing remarks.`,
    JSON.stringify([
      'Statutory Audit',
      'Ind AS Compliance',
      'CARO 2020 Reporting',
      'Internal Financial Controls (IFC)',
      'Tax Audit (Form 3CD)',
      'Team Supervision & Review',
      'Tally Prime & SAP'
    ]),
    '1 - 3 Years Post-Qualification',
    'Chartered Accountant (ICAI Member) / CA Finalist',
    'Completed articleship from mid/top tier CA firm; solid grasp of Schedule III and auditing standards (SAs); immediate joiner preferred.',
    now,
    now
  ]);

  // Seed 3 sample resumes (one strong fit, one moderate fit, one junior/gap)
  const sampleResumes = [
    {
      id: 'res_sample_01',
      candidate_name: 'Priya Sharma (CA)',
      source_type: 'pasted',
      pasted_text: `Priya Sharma, ACA
Chartered Accountant (Membership No: 542890)
Contact: priya.sharma.ca@email.com | +91 98201 12345 | Mumbai, India

PROFESSIONAL SUMMARY
Qualified Chartered Accountant with 2 years of post-qualification experience in Statutory Audit and Financial Reporting at B.K. Kapadia & Associates (Top 20 CA Firm). Strong domain expertise in Ind AS adoption, IFC testing, CARO 2020, and leading audit engagements for manufacturing and retail clients.

QUALIFICATIONS
- Qualified Chartered Accountant (ICAI) - Nov 2023 attempt
- Bachelor of Commerce (B.Com) - Mumbai University (First Class with Distinction)

CORE SKILLS
Statutory Audit, Ind AS 115 & 116, CARO 2020, Internal Financial Controls (IFC), Tax Audit u/s 44AB, SAP FICO ERP, Tally Prime, Financial Statement Drafting, Advanced MS Excel (VLOOKUP, Pivot, Macros).

EXPERIENCE
Assistant Audit Manager | B.K. Kapadia & Associates (Dec 2023 - Present)
- Led team of 3 article trainees across 6 statutory audit assignments for private & public entities with turnover up to INR 250 Crores.
- Verified compliance with Ind AS, SA standards, and Section 143(3) of Companies Act.
- Managed end-to-end Tax Audit reporting (Form 3CA/3CB and Form 3CD) and GST annual reconciliations.

Article Assistant | S.N. Mehta & Co. (2020 - 2023)
- Conducted stock audits, bank branch statutory audits, and ledger scrutiny.`,
      extracted_text: `Priya Sharma, ACA - Qualified Chartered Accountant with 2 years of post-qualification experience in Statutory Audit and Financial Reporting...`,
      status: 'screened',
      match_score: 94,
      summary: 'Exceptional fit for the Senior Statutory Audit position. Qualified CA with 2 years relevant experience leading audit teams under Ind AS, CARO 2020, and IFC at a mid-tier firm. Meets all core requirements.',
      matching_skills: JSON.stringify(['Statutory Audit', 'Ind AS Compliance', 'CARO 2020 Reporting', 'Internal Financial Controls (IFC)', 'Tax Audit (Form 3CD)', 'Team Supervision & Review', 'Tally Prime & SAP']),
      missing_skills: JSON.stringify([]),
      recommendation: 'Strong Fit',
      is_shortlisted: 1,
      experience_detected: '2 years post-qualification + 3 years articleship',
      qualifications_detected: 'Chartered Accountant (ICAI Member) + B.Com'
    },
    {
      id: 'res_sample_02',
      candidate_name: 'Rahul K. Mehta',
      source_type: 'pasted',
      pasted_text: `Rahul K. Mehta
CA Final (Both Groups Pending) | Semi-Qualified
Phone: +91 97110 55432 | Delhi NCR

PROFILE
Semi-qualified CA with completed 3 years of mandatory articleship at Singhania & Co., Chartered Accountants. 1.5 years experience in internal audit, bank audit, and statutory vouching.

EDUCATION
- CA Inter / IPCC - Cleared Both Groups
- B.Com (Hons) - Delhi University
- Pursuing CA Final

SKILLS & TOOLS
Statutory Audit assistance, Bank Audit, Physical Inventory verification, TDS returns, GST filing, Tally ERP 9, MS Excel.

EXPERIENCE
Senior Audit Assistant | Singhania & Co. (2022 - Present)
- Assisted audit manager in statutory audit checks, voucher verification, fixed asset registers.
- Tested IFC controls for mid-sized automotive supplier.
- Coordinated with client accounts team for trial balance finalization.`,
      extracted_text: `Rahul K. Mehta - CA Final (Both Groups Pending) | Semi-Qualified...`,
      status: 'screened',
      match_score: 72,
      summary: 'Good potential semi-qualified candidate. Has solid statutory audit articleship and IFC testing experience, but is not yet a qualified CA and has limited independent team leadership experience on listed Ind AS accounts.',
      matching_skills: JSON.stringify(['Statutory Audit', 'Internal Financial Controls (IFC)', 'Tax Audit assistance', 'Tally ERP', 'Excel Scrutiny']),
      missing_skills: JSON.stringify(['Qualified CA Membership', 'Direct Ind AS Schedule III closing', 'Leading Article Teams']),
      recommendation: 'Moderate Fit',
      is_shortlisted: 0,
      experience_detected: '1.5 years semi-qualified + 3 years articleship',
      qualifications_detected: 'CA Inter / Semi-Qualified + B.Com'
    },
    {
      id: 'res_sample_03',
      candidate_name: 'Amit Patel',
      source_type: 'pasted',
      pasted_text: `Amit Patel
Accountant & Tax Consultant
Email: amit.patel@gmail.com | Ahmedabad

SUMMARY
Experienced bookkeeper and direct tax assistant with 4 years in small proprietary firm managing TDS, GST return filings (GSTR-1, GSTR-3B) and routine ledger data entry in Busy Accounting and Tally.

SKILLS
GST compliance, Income Tax return ITR-1 to ITR-4, Bank Reconciliation, Tally Prime, Busy.

EDUCATION
B.Com - Gujarat University (2020)

EXPERIENCE
Accounts Executive | Patel & Associates Bookkeeping (2020 - 2024)
- Prepared client invoices, ledger reconciliation, TDS challans.`,
      extracted_text: `Amit Patel - Accountant & Tax Consultant...`,
      status: 'screened',
      match_score: 38,
      summary: 'Candidate has general bookkeeping and basic tax filing background, but lacks statutory audit experience, CA qualifications, Ind AS expertise, and audit team leadership skills required for this senior statutory audit role.',
      matching_skills: JSON.stringify(['Tally Prime', 'Basic Tax Knowledge']),
      missing_skills: JSON.stringify(['Chartered Accountant qualification', 'Statutory Audit', 'Ind AS', 'CARO 2020', 'IFC Testing', 'Audit Supervision']),
      recommendation: 'Not Recommended',
      is_shortlisted: 0,
      experience_detected: '4 years general accounting/bookkeeping',
      qualifications_detected: 'B.Com (Non-CA)'
    }
  ];

  const insertResume = `
    INSERT INTO resumes (
      id, job_id, candidate_name, source_type, pasted_text, extracted_text, created_at, status,
      match_score, summary, matching_skills, missing_skills, recommendation, is_shortlisted,
      experience_detected, qualifications_detected
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
  `;

  for (const r of sampleResumes) {
    db.run(insertResume, [
      r.id,
      sampleJobId,
      r.candidate_name,
      r.source_type,
      r.pasted_text,
      r.pasted_text,
      now,
      r.status,
      r.match_score,
      r.summary,
      r.matching_skills,
      r.missing_skills,
      r.recommendation,
      r.is_shortlisted,
      r.experience_detected,
      r.qualifications_detected
    ]);
  }
}

// Helper methods for clean querying
export async function queryAll<T = any>(sql: string, params: any[] = []): Promise<T[]> {
  const db = await getDb();
  const stmt = db.prepare(sql);
  stmt.bind(params);
  const results: T[] = [];
  while (stmt.step()) {
    results.push(stmt.getAsObject() as T);
  }
  stmt.free();
  return results;
}

export async function queryOne<T = any>(sql: string, params: any[] = []): Promise<T | null> {
  const rows = await queryAll<T>(sql, params);
  return rows.length > 0 ? rows[0] : null;
}

function cleanCandidateName(n: string): string {
  return n
    .toLowerCase()
    .replace(/[()[\].,_\-]/g, ' ')
    .replace(/\b(ca|aca|fca|cpa|mr|ms|mrs|dr)\b/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

export async function findDuplicateResume(
  jobId: string,
  candidateName: string
): Promise<{ id: string; candidate_name: string; created_at: string } | null> {
  const rawNormalized = candidateName.trim().toLowerCase();
  if (!rawNormalized) return null;
  const cleaned = cleanCandidateName(candidateName);

  const rows = await queryAll<{ id: string; candidate_name: string; created_at: string }>(
    `SELECT id, candidate_name, created_at FROM resumes WHERE job_id = ?`,
    [jobId]
  );

  // 1. Exact case-insensitive trimmed match
  const exact = rows.find((r) => r.candidate_name.trim().toLowerCase() === rawNormalized);
  if (exact) return exact;

  // 2. Cleaned name match (e.g. "Priya Sharma" vs "Priya Sharma (CA)")
  if (cleaned.length >= 3) {
    const match = rows.find((r) => cleanCandidateName(r.candidate_name) === cleaned);
    if (match) return match;
  }

  return null;
}

export async function executeRun(sql: string, params: any[] = []): Promise<void> {
  const db = await getDb();
  db.run(sql, params);
  saveDb();
}

/**
 * Returns the complete canonical text for a resume record.
 * - For pasted resumes: ALWAYS prefers full pasted_text (never a truncated summary).
 * - For file resumes: uses replacement pasted_text if the recruiter supplied one, otherwise extracted_text.
 */
export function getCanonicalResumeText(resume: {
  source_type?: string | null;
  pasted_text?: string | null;
  extracted_text?: string | null;
}): string {
  const pasted = typeof resume?.pasted_text === 'string' ? resume.pasted_text.trim() : '';
  const extracted = typeof resume?.extracted_text === 'string' ? resume.extracted_text.trim() : '';

  if (resume?.source_type === 'pasted') {
    if (pasted && pasted.length >= extracted.length) return pasted;
    return pasted || extracted;
  }

  // File resume: if recruiter supplied replacement text in pasted_text, prefer it
  if (pasted) {
    return pasted;
  }
  return extracted;
}

