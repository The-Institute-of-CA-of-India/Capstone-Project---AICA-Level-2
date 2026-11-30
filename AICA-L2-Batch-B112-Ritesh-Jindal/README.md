# Okos TalentIQ — CA Firm Candidate Screening Engine

Okos TalentIQ is a specialized recruitment screening web application built for Chartered Accountant (CA) firms and financial audit practices. It provides structured job requirement tracking, multi-resume intake (PDF, Word DOCX, text), automated AI candidate evaluations, duplicate detection, and candidate dossier exports.

## Core Capabilities

1. **Job Requirement Architecture**
   - Create and maintain active recruitment mandates (Statutory Audit, Direct Tax, Transfer Pricing, Internal Audit, etc.).
   - Pre-configured CA templates with ICAI qualifications, experience ranges, and core competencies.
   - Ongoing postings that can accept incoming candidate resumes continuously.

2. **Multi-Source Resume Intake**
   - Bulk upload of up to 50 candidate resumes per batch (PDF, DOCX, TXT) with in-memory parsing.
   - Direct text paste intake for candidates applying via WhatsApp, email, or LinkedIn messages.
   - Automatic candidate duplicate detection (case-insensitive and title-aware) that warns recruiters without blocking pipeline submissions.

3. **Intelligent Screening with Gemini 3.5 Flash**
   - Concurrent batch processing (4 resumes at a time) for speed and throughput.
   - Live real-time streaming progress updates (Server-Sent Events) showing processed count and candidate evaluations.
   - Multi-dimensional scoring (0–100 match score), 3-4 sentence analytical fit summaries, matching skills, credential gaps, and hiring recommendations.

4. **Recruitment Decision Workspace & Shortlisting**
   - Interactive candidate dossiers, skill match filters, and threshold sliders.
   - One-click shortlisting with star indicators.
   - Full ZIP export bundling candidate resumes, generated PDF dossiers, and executive summary CSV (`00_Okos_TalentIQ_Candidate_Summary.csv`).

5. **Security & Data Protection Gate**
   - Shared firm password protection gate protecting all sensitive candidate information and API routes.
   - Configurable access password via `APP_PASSWORD` environment variable.

## Tech Stack

- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS, Lucide Icons
- **Backend**: Node.js, Express, `sql.js` (SQLite engine)
- **AI Intelligence**: Google Gemini 3.5 Flash (`@google/genai`)
- **Document & PDF Processing**: `pdf-parse`, `mammoth`, `pdfkit`, `archiver`
