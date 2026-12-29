You are a senior Python engineer. Build the backend and web application for a Funds Utilisation Certificate (CSR UC) system for Indian CA firms, using the attached specification FUC-App-Client-Requirements.docx as the single source of truth. Read the whole document first (sections 1-7) and the reference files in the folder: Vilayadu-FUC-AnnxA.xlsx (Annexure A), Vilayadu Foundation.xlsx (workings), Vilayadu FUC.docx (report) and Vilayadu-MRL-FUC.docx (MRL). Do not invent requirements; if something is unclear, list it under "Questions" and continue with a stated assumption.

STACK
- Python 3.12, FastAPI, SQLAlchemy 2 + Alembic, PostgreSQL, Pydantic v2.
- Auth: JWT with refresh tokens, OTP login for client users, role-based access (client, staff, manager, partner, firm admin, super admin).
- Multi-tenant: every table carries firm_id; enforce tenant isolation in a single data-access layer and add tests proving no cross-firm reads.
- Documents: openpyxl for Annexure A (Excel), python-docx or docxtpl for the report and MRL from templates, LibreOffice headless for PDF.
- Files: S3-compatible storage with signed URLs; virus scan hook; versioning.
- Web UI: server-rendered or React; keep it simple, with a checklist dashboard, import screen, vouching grid, query register and document generator.
- Mobile: expose a versioned REST API (/api/v1) and OpenAPI schema suitable for a Flutter or React Native client (camera upload, offline queue with idempotency keys, push notification hooks).
- Tests: pytest, with at least 80% coverage on the calculation engine.

DOMAIN MODEL (section 2 of the spec)
Firm, User, Entity (implementing agency incl. CSR-1), Donor (Company and Foundation), Agreement/MoU, Project, BudgetLine (code, quarterly phasing), Receipt, OpeningBalance, ExpenseLine (all vouching columns), Document, Query, Engagement, Representation items, CertificateVersion, MrlVersion, AuditLog.

CALCULATION ENGINE (section 3)
Implement as a pure, tested Python module. No figure may be typed by a user into Annexure A or the MRL.
- Statement A items 1-8, Statement B (opening, receipts, fee, fund balance, spend by head i-vi with Schedule VII item, balance available / (excess spent), closing balance), Statement C.
- Mapping of budget codes to Statement B heads (Props and Program Design to Material; Resource and Program Manager to Resource cost; M&E to Monitoring; Travel to Travel and conveyance; Admin to fee).
- Summary reconciliation per budget code: total per invoices, total per Annexure 2, paid, pending (Annex 2 minus paid), difference (invoices minus Annex 2).
- Admin cost reconciliation (total x months / 12).
- Blocking reconciliation checks listed in section 3; issuing a certificate must be impossible while any check fails.
- Regression test: loading the Vilayadu data must reproduce Annexure A exactly: receipts 6,53,702; fee 50,382; fund balance 6,03,320; spend 6,54,998 (material 3,09,950, travel 28,576, resource 2,58,056, monitoring 58,416); excess spent 51,678.

IMPORT
- Excel import for budget, receipts and vouching with column mapping, row-level error report, duplicate detection (party + invoice number + amount), period check, GST total check (taxable + CGST + SGST + IGST).

OUTPUT GENERATION (section 4)
- Annexure A: Statements A, B, C in Excel and PDF, matching the layout of Vilayadu-FUC-AnnxA.xlsx.
- MRL: built from the paragraph set of the existing letter (tax-audit wording stays) with fields populated from the data; no placeholders or other-engagement text may remain; fail generation if any "{{" or "(name of" text is left.
- UC report: ICAI 2020 format; audited/unaudited switch drives reasonable vs limited assurance, Opinion vs Conclusion, the financial-statements paragraph and the procedures wording. Addressee is the Governing Body of the entity. Parties are defined once (Company, Foundation, entity, Project). SQC 1 is referenced.
- Consistency validator: the period, engagement letter date, entity name, amounts and next financial year must agree across Annexure A, MRL and report; block issue on any mismatch.

CONTROLS (section 5)
- Maker-checker, partner approval lock, audit trail with old and new values, document hash at issue.
- Client confirmation of the MRL in-app by OTP, time-stamped; no eSign needed.
- Per-firm templates, letterhead, firm master, onboarding and plan limits (section 6).

DELIVERABLES
1. Project structure and README with setup and run instructions (docker-compose for app + Postgres).
2. Database schema and Alembic migrations.
3. API with OpenAPI docs; list of endpoints grouped by module.
4. Calculation engine, import module, document generators, with tests and the Vilayadu regression fixture.
5. A short "Questions and assumptions" file.

WORKING METHOD
Plan first and show the plan. Build in phases: (1) models, auth, tenancy; (2) import and calculation engine with tests; (3) Annexure A generation; (4) MRL and UC generation with the consistency validator; (5) queries, documents, roles and audit; (6) mobile API hardening. Stop after each phase, run the tests, and report results before starting the next.
