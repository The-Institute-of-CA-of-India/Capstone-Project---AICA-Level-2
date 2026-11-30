# Consolidated AI-assisted development record — Builds 1–7

CA Unmesh Bhome | ICAI Membership No. 125660 | AICA Level II, Batch 127 | Muscat, Oman | Build #7 | 30 November 2026

## Evidence and scope
This is a reconstructed development record, not a verbatim transcript. It combines the available prior handover and the recorded user feedback through Build 7. The original Claude conversation and some voice turns are unavailable. Claude generated initial requirements, not code. The participant defined the business workflow, challenged assumptions and performed manual UAT; ChatGPT generated and iterated the Python prototype. No claim is made that every requested feature is complete.

## Evolution and human decisions
| Build | Human feedback / decision | AI response / observed result |
|---|---|---|
| 1 | Freeze a single-department prototype; existing compliance software handles independence, acceptance, fee approval and KYC. | Local Python/SQLite design, simplified KYC, financial rules and initial proposal lifecycle. Enterprise roadmap separated. |
| 2 | Expand fictional scenarios, include competitor names, delegate to junior users, brand with Oman theme, add interactive ticker and report metadata. | Four roles, 80 sample proposals, client contacts, approval workflow and dashboard improvements. |
| 3 | Intake should not force final commercial data; capture sequential RFP, commercials, submission, revision and outcome; snooze, due dates, group names, activity history. | Five-stage workflow and validation, live reminders, preview, flexible date controls; manual testing exposed additional navigation defects. |
| 4 | Combine KPI/navigation cards; Go Back with state; ticker speed slider, global footer; export dropdown incl. screenshot; mandatory stars; integrated autocomplete; role-specific navigation; structured service dates/group master. | Independent data and port 8766, extensive UI changes. User still encountered literal expressions in workload and broken commercial tabs. |
| 5 | Make intake attachment optional; auto-open Commercial Planning; partial financial draft; smooth workflow. | Work mode reproduced malformed HTML and corrected workload interpolation; local port 8767. Historical Work record reports 11 regression checks and Chromium workflow checks. Cloud Browser live review failed. |
| 6 | User reported editing-access error, requested multi-document register with category/description/date, removal of demo banner, advanced register filters and email screenshot. | Single Python replacement retained existing data_5 and port. Editing-access handling, document register, header and filters changed; manual UAT remained. |
| 7 | Simplify FX label; include competitor intelligence during revisions; comprehensive register with fees, competitors, keywords and configurable columns. | Single Python replacement adds extensive register/exports, competitor history and browser-saved view. Fresh regression checks passed; new interactive functions require UAT. |

## Lessons and critical assessment
- AI accelerated drafting, code generation, iterative refinement and regression testing. It did not replace domain judgement, security review or UAT.
- Earlier backend tests did not detect a malformed browser navigation attribute. Later user reports exposed editing-access and attachment workflow gaps. Passing regression tests is not equivalent to verifying every screen.
- Work mode online preview could not reach the localhost application; local testing remained the practical approach.
- The latest prototype is rule-based at runtime. The use of AI is in the development process, not a claim of autonomous commercial advice.

## Earlier source record (historical)
The following retained handover content provides the historical prompts, decisions, source notes and Build 5 verification record. Historical proposals that conflict with the final scope (e.g. OCR or full compliance workflows) are superseded by the final consolidated prompt. Test claims in that source relate to the version indicated, not Build 7.

# AICA Level 2 Capstone — Build 5 Prompt and AI Discussion Record

**Project:** Proposal Management Tool for Unmesh Bhome, Chartered Accountants  
**Record date:** 30 November 2026, Muscat  
**Scope of this file:** Copy-ready Build 5 instructions, followed by the historical discussions and source prompts available in the project handover.

## 1. Copy-ready Build 5 prompt

Continue the AICA Level 2 Proposal Management Tool using the existing Python/SQLite application. Preserve Build 4 independently. If the completed Build 5 release is supplied, inspect and verify it before making changes. If only the handover is supplied, read `START_HERE_BUILD_5.md` first and work from a separate copy of Build 4. Use an independent Build 5 database, document folder and session identity. Serve the local demo on port 8767. Use fictional data only. The project covers Proposal Management.

1. **Intake.** Save a verbal inquiry without a file, commercial figures or final fee. Assign a reference automatically. Offer a separate document attachment action for an RFP or further files.
2. **Transition.** On successful creation, show **Proposal created — Shift to Commercials** and open Commercial Planning immediately. Carry forward the client, reference, service and engagement team. Navigation alone must leave the proposal status unchanged.
3. **Commercial planning.** Support partial drafts and later amendments. Preserve the distinction between blank and zero. Include save draft, skip, go back, and save and continue. Permit a foreign-currency draft with the exchange rate pending. Require the applicable rates before submission. Keep the agreed final fee mandatory only for Won.
4. **Economics and revision history.** Show estimates for discounted fee, payout, internal cost, reimbursement, VAT, NFR, contribution, recovery and margin. Report in OMR and validate amounts server-side. Preserve original and revised quotes separately. Progress to Discussions & Revisions after recording actual submission.
5. **Workload and permissions.** Replace the literal Python expressions in Manager Workload with scoped counts for active, total assigned and overdue bids. Open the selected manager’s portfolio. Observe role permissions, edit leases and delegated junior restrictions.
6. **Browser verification.** Test the real forms and navigation as admin, partner and manager. Verify no-file intake, commercial transition, partial save, dashboard reopen, submission, revision, discussion, delegated follow-up, snooze, inactivity approval, reactivation and closure. Check workload as admin and both partners. Report verified behavior and gaps. Use browser evidence rather than direct HTTP results alone.
7. **Release and approval.** Provide a ZIP containing source, dependencies, launch instructions, demo credentials, test results, enhancement register and UAT checklist. Prefer a private live demo if supported. Record any preview limitation and give local browser launch instructions. Keep presentation finalisation and external submission subject to the owner’s approval.

### Release status and correction

The separate Build 5 release exists as `AICA_Proposal_Tracker_Build_5.zip`. The later voice handoff reverted to Build 4 instructions and said the commercial transition remained unverified. The completed Build 5 release and its test record document that transition in Chromium. All 11 regression checks passed from the extracted release. Cloud Browser could not reach the Work server’s localhost, so live Work review and the owner’s Windows UAT remain pending. Local review uses `INSTALL_BUILD_5.bat`, `START_BUILD_5.bat` and `http://127.0.0.1:8767`. Demo account: `admin`. Demo password: `AicaDemo!2026`.

## 2. Build 4 feedback and Build 5 decisions

The following messages are available in the conversation history. The historical log in the appendix records earlier design discussions.

> why chose a file is mandatory in propsoal screen?

> i am still not able to update commerial detials after additing a proposal

> It should automatically move once the proposal is created. It should immediately say "Shift to Commercials." It should auto-open. It should not wait for me. Once I submit the save thing, auto-populate and start filling up financial. I might have some information, and I may not have some information. Anyways, I can edit the information later on. So have that smoothness in the usage

The user also reported that Manager Workload showed raw expressions such as `{E(user_name(c,x))}` and `{sum(r["manager"]==x for r in rows)}`. The assistant reproduced the raw expressions and confirmed that Build 4’s inactive tabs had malformed HTML that caused Chromium to omit their links. The file appearing mandatory came from the separate upload form appearing after an intake that already allowed a blank attachment. Build 5 clarified the file labels, repaired the tab links and moved users directly into Commercial Planning after creation.

The owner moved to Work mode to review the actual application and give feedback. During the deadline discussion, the owner also asked for guidance on recording a video and preparing submission files. The recorded browser connection refusal concerned access to the Work server, while the packaged release was tested in Chromium inside the app runtime. This distinction matters for reporting what was verified and what the owner could personally access.

## 3. Historical source record

The appendices preserve all proposal-management discussion material available in the supplied handover and the relevant Work conversation excerpts available above. The original Claude chat, missing voice questions and any unexported turns are unavailable. The original AI discussion log is a reconstructed summary. Historical prompts and roadmap items show how the requirements evolved and should be read in their original context.


---

## Appendix A. Original AI discussion and decision log

*Source: `AI_DISCUSSION_LOG.md`*

## AICA project — AI discussion and decision record
29–30 November 2026 | Reconstructed summary, not verbatim transcript

### Evidence and limitations
Source A: Claude builder prompt and recap pasted by the project owner, dated 29 November 2026. Source B: subsequent ChatGPT conversation and user decisions. Claude discussion link supplied: https://claude.ai/artifact/WT677e7PrVPq4DsQWt5ZnB#55207fd3-f05e . The original link was not independently accessible; voice questions 1–5 were missing. Claude produced a builder prompt only, not Python code. No claim is made that the full Claude transcript has been reviewed.

### Chronological discussion
1. Claude drafted a single-department proposal system with users, clients/groups, revisions, fees, payouts, KYC OCR, reminders, inactivity, competitors, documents, reporting, backups and sample data. It identified 13 open decisions: margin denominator; temporary KYC versus client inactivity; USD rate; KYC folder; original filename; service approval; service period; cancelled terminology; hold behavior; loss variance; demo size/timeline; branding; third-party payout policy. Suggested NFR margin, 0.3845 USD, original filenames, admin service approval, mandatory audit/tax period, Withdrawn terminology, paused hold, 20 proposals/5 clients and one-day demo. These were suggestions, not all confirmed.
2. ChatGPT reviewed commercial, risk and software gaps: independence, acceptance, fee approvals, KYC, security, concurrency, backups, recurring fees, final contracted fee, VAT/reimbursements, tender requirements, optional decision dates, communication history, reporting definitions and deployment. It corrected the margin example (33.33% of NFR, 30% of gross), distinguished budgeted contribution from actual profit and recommended centralized application architecture.
3. Human correction: existing firm software already handles independence, acceptance, fee approval and KYC. Remove detailed workflows and OCR; retain KYC completion and date. Application-level security still needed. User requested one editor at a time, recurring engagement analysis, final fee when won, separate VAT and fixed/percentage reimbursements, optional decision date, tender checklist (bond, separate technical/commercial submissions, references, registrations), and dated communication history.
4. ChatGPT proposed record-level locking, final contracted fee distinct from submitted revision, historical fee comparison, reimbursement exclusion from NFR as a recommendation, tender readiness and communication-to-reminder workflow. It raised further optional decisions (multi-service, partial wins, renewal copying, bond release, source, preparation costs, written acceptance).
5. Human expanded future scope to multiple departments with strict data segregation and main administrator visibility. ChatGPT proposed department master, permission matrix, common client master, consolidated analytics and department-specific numbering as a recommendation.
6. Human confirmed users may belong to multiple departments, at least one active partner or manager must remain, optional department administrator controlled by main admin (not initially rolled out), departmental and enterprise evening snapshots, Managing Partner consolidated report, one lead department per proposal, common client master. Asked about SharePoint storage and laptop-independent hosting.
7. ChatGPT distinguished document storage from transactional database, advised against a live SQLite file in SharePoint, proposed Graph integration and a central SQL database. Human asked for dynamic departments/users and cross-checks, and whether an EXE on SharePoint could run without laptop. ChatGPT explained SharePoint cannot host/execute a Python EXE; suggested Azure, dedicated server or Power Apps as alternatives, subject to IT permissions and licensing.
8. Human scope freeze: complete project by evening, one department, one laptop hosting LAN access. Keep enterprise features in a separate Build 2 specification. ChatGPT proposed modular architecture, local SQLite, local documents, simple launcher and explicit priorities. No cloud/SharePoint or detailed compliance in Build 1.
9. Human requested saved detailed prompt, AI discussion submission and Python code. Confirmed Claude did not generate code. ChatGPT therefore starts fresh rather than modifying a nonexistent file.

### Human judgement and AI contribution
The owner defined commercial requirements and narrowed scope to avoid duplication. Claude structured the initial requirements; ChatGPT challenged calculation definitions, missing commercial fields and deployment assumptions. Human decisions overrode AI suggestions where firm processes already existed. Remaining assumptions are marked in the builder prompt. This summary is suitable as a development decision log, but should not be represented as the full conversation transcript.

---

## Appendix B. Original project build prompt

*Source: `BUILD_PROMPT.md`*

## AICA Proposal Management — Build 1 specification
30 November 2026 | Scope freeze | Single department demonstration

### Mission and delivery
Act as a senior Python developer and professional-services commercial systems specialist. Build a working LAN application today, using dummy data only. Deliver source, one-click Windows launcher, sample data, installation guide, tests and a candid implemented/deferred matrix. Do not claim untested features work. Prioritize database, permissions, proposal lifecycle, economics and reminders before cosmetic improvements. Keep enterprise Build 2 separate.

### Architecture and controls
One host laptop runs a Python web server and local SQLite database; colleagues connect by browser to its LAN IP. No internet required. Host must stay awake. Use transactions, foreign keys, busy timeout, parameterized SQL, password hashing, CSRF protection, escaped output, authenticated document downloads and server-side authorization. Use immutable IDs, configurable storage, schema migrations and a single internal department identifier for future migration. Do not expose to the public internet; production TLS and IT review are required. Administrator has all access; partner and manager see/edit only assigned proposals, no deletion. Admin creates/deactivates users, resets passwords and reassigns records. At least one active assigned partner or manager must remain; block deactivation or reassignment that orphans a proposal. Preserve historical users. One editor per proposal; other users read only. Use transactional leases with expiry, explicit release and stale-write checks; log overrides.

### Client and proposal master
Common client/group master, contacts (name, designation, email, mobile), duplicate-name warning and explicit logged confirmation. Admin alone activates/inactivates clients; inactive clients excluded from ordinary search/analytics. Proposal reference AICA-YYYY-NNN, unique and allocated transactionally; revisions -R1 onward. Capture received/sent dates, client/group, service, editable description, period (mandatory audit/tax), partner/manager, contacts, notes, opportunity source (optional), expected decision date (optional). Services: Audit, Tax, Valuation, Agreed-upon procedures, Advisory, Internal audit, Due diligence, Accounting support, Liquidation, Others; admin approves new permanent services. Statuses Received, Drafting, Sent, Under negotiation, On hold, Withdrawn, Won, Lost, Inactive, Closed. Preserve status history. Each submitted version immutable with fee, discount, date, sender, key changes and document; never overwrite. No version comparison screen required.

### Commercial economics
Capture gross professional fee before discount, discount amount or percentage, reimbursement none/fixed/percentage/at actuals, VAT separately, internal budgeted cost and third-party payouts (payee, service, approver, currency, optional description). OMR reporting; any currency with explicit OMR per currency unit rate; USD default 0.3845 planning rate, editable; freeze rate per revision. Payouts may use different currencies. Use Decimal and OMR three decimal display. Net professional fee = gross less discount; NFR = net professional fee less payouts; recovery = NFR / internal cost × 100; contribution = NFR less internal cost; margin = contribution / NFR × 100. Undefined denominators display N/A. Reimbursements and VAT excluded from NFR by proposed default; reimbursement percentage on discounted fee; VAT treatment configurable. Final contracted professional fee separately mandatory when Won, never overwrite quote. Recompute contracted economics, distinguish contracted fee from accounting revenue. Test: 10000 fee, 1000 payout, 6000 cost => 9000 NFR, 150% recovery, 3000 contribution, 33.33% margin. Final fee 9500 => 8500 NFR, 141.67% recovery, 2500 contribution, 29.41% margin. Track original-to-final and latest-to-final fee reduction. Third-party payouts subject to external firm policy, not approved by this tool.

### KYC and external controls
Only KYC completed as per firm policy (Yes/No/Pending), completion date mandatory for Yes, updated by/time, optional external reference/remarks. No OCR, KYC scans, PEP, sanctions, independence, client acceptance or fee approval workflow; existing firm software handles these. Display incomplete status as informational, not clearance to commence.

### Reminders and status
Default follow-ups 3, 7, 14 days after send; editable; restart on revision. Stop on Won/Lost/Withdrawn/Inactive/Closed. On hold pauses reminders and inactivity clock (proposed default). Login pop-up plus permanent due/overdue dashboard; snooze 15 minutes/1 day/2 days/custom, dismiss individually/all; dismissal must not erase history. Green on track, amber within 3 days, red overdue. Inactive after 35 days from first send if no revision, 15 days from latest revision send otherwise; warn 5 days before. Exclude inactive from main analytics, retain separate view. Reactivate with mandatory logged comment; disable auto-inactivity until new revision. Bulk close inactive (admin). Scheduler on host, catch up after downtime. No email in Build 1.

### Tender and communication
Tender flag, reference, authority, deadline date/time, document purchase/cost, bid bond amount or percentage and validity/release, performance guarantee, separate technical/commercial submissions, two-envelope, references, registrations, licences, site visit, pre-bid meeting, clarification deadline, eligibility, validity, submission mode and confirmation. Configurable checklist with owner, due date, completion and supporting file; custom requirements. Communication timeline: date/time, recorded by, contact, mode, subject, critical discussion, client/our commitments, next action, owner, optional follow-up and attachment. Show client-level history subject to permissions.

### Documents and reporting
Drag/drop where practical; local client/proposal folders with RFP received, Proposals submitted, Tender, Correspondence, Other, Miscellaneous. Uniform safe filename including reference/version/date; preserve original filename and metadata; no overwrite. Global authorized search by client/group/reference/partner/contact; filters status/service/year. Dashboard pipeline (all active; dated/undated separately), wins/losses, fees, NFR, margin, reminders, KYC and tender exceptions. Win rate = won/(won+lost); weighted aggregate ratios from underlying amounts. Lost reason dropdown plus other/remarks, competitor growing list, winning amount, our final submitted fee less winning fee in OMR and % of winning fee (proposed denominator; N/A if unknown/zero). Historical recurring fee comparison by client/service/period; renewal links, year-on-year fee and margin, no double counting revisions. Summary screen/print/PDF/Excel/CSV with contacts, fees, revisions, status and notes; drill to source records. At 18:00 Oman time generate snapshot new/sent/revised/overdue/newly inactive today; sent/active/won/lost/withdrawn MTD/YTD/overall and comparable prior periods. Keep historical snapshots; admin sees all, assigned users only own portfolio. Pop-up on next login if offline.

### Data, backup and tests
Audit every change (actor/time/before/after), soft delete/restore admin only. Daily dated database-consistent backup including documents, manual backup and documented restore test. Excel import template, validate rows, show errors, correct/retry without duplicate imports. Seed 5 fictional clients and 20 proposals including revisions, group, lost competitor, KYC pending, tender and reminders. Test two sessions editing same proposal, direct unauthorized URLs, owner deactivation, concurrent references, revision immutability, zero denominator, foreign currency, final fee, reminder restart, hold/reactivation, backup restore and exports. Provide status of each test.

### Decisions not explicitly confirmed
For demo only adopt NFR margin, 0.3845 USD rate, gross input before discount, fixed/percentage reimbursement exclusive, reimbursement excluded from NFR, single service per proposal, no partial win workflow, original numbering, optional written acceptance, placeholder branding. Confirm these before live deployment. Original Claude voice questions 1–5 unavailable. Do not treat these defaults as approved policy. Build 2 is separate.

---

## Appendix C. Enterprise roadmap discussed for a separate build

*Source: `BUILD_2_ENTERPRISE_ROADMAP.md`*

## Build 2 — Enterprise deployment (deferred)
Preserve Build 1 records and immutable IDs. Add dynamic department master, many-to-many user/department assignments, department-specific roles, optional department admin enabled only by main admin, one lead department per proposal, optional participating departments without automatic access, common client master with restricted contacts/commercial records. Enforce authorization in queries, documents, search, exports, reminders and reports. Validate duplicate departments/users, active owners, department access revocation, bulk reassignment, deactivation, restore and transfers. No orphaned engagement; preserve historical users. Main admin sees all; Managing Partner receives consolidated read-only report (individual record access to confirm); departmental snapshots and enterprise snapshot at 18:00; prevent double counting. Consider department numbering only after approval; retain existing references.

Host Python application on approved always-on server or Azure; PostgreSQL/SQL Server central database; SharePoint Online for documents and backup copies via Microsoft Graph with least privilege and IT approval. SharePoint does not execute EXEs or host a live SQLite database. Optional EXE launcher only. Entra ID, TLS, scheduler independent of laptops, email reports/reminders, centralized updates, monitoring, retention, restore drills and access review. Verify tenant permissions, licences, cloud policy, hosting costs and data residency before implementation. Migrate Build 1 with reconciled counts, fee totals, document checksums and permissions; pilot one department then roll out. No enterprise functionality required for today's demonstration.

---

## Appendix D. Build 5 Work handover instructions

*Source: `START_HERE_BUILD_5.md`*

## Work mode handover — AICA Proposal Tracker Build #5

You are taking over an existing Python/SQLite browser application for ICAI AICA Level 2, not starting a new codebase. Owner: CA Unmesh Bhome; branding: Unmesh Bhome, Chartered Accountants. Only Proposal Tracker is in scope, not FS Review. Read the Build 4 source, UI assets, changelog, run guide, tests and reference requirements. Older documents are historical, not evidence of current implementation. Preserve Build 4 untouched; copy into Proposal_Tracker_5 and use separate data_5, storage and session identity, port 8767 (or the Work environment's supported preview port). Use fictional data only. Do not publish or expose a demo server publicly. 

### First objective: interactive review in Work
Extract package, inspect files, install dependencies in a virtual environment if appropriate, run baseline tests, launch the application in the Work computer, and open the actual running app in a supported browser/preview if available. If localhost is inaccessible from Cloud Browser, use a supported private preview mechanism if available; otherwise explain the limitation and provide actual screenshots plus local launch commands. Do not claim live interactive access without verifying. The user's local laptop localhost is not the Work computer. Show the user the running interface for immediate feedback and allow a review cycle; do not publish to GitHub or finalize presentation until authorized.

### Build 5 priority defects and acceptance criteria
1. Intake attachment optional. A verbal inquiry must be saveable without file, financial values or final fee. Separate upload validation; allow RFP and multiple documents now or later. Check actual browser form submission.
2. Manager workload currently renders literal Python expressions such as `{sum(r["manager"]==x for r in rows)}` and `{E(user_name(c,x))}` instead of values. Fix template generation; cards display manager name, active, total, overdue and open scoped proposals. Test admin and each partner.
3. Commercial Planning remains inaccessible/uneditable after proposal creation in user's real browser despite prior reported tests. Reproduce via real browser, investigate form routing, permissions, locks, JS and validation; fix root cause, not just backend. Create proposal as admin, partner and manager.
4. On successful intake save automatically generate reference and open Commercial Planning immediately, with visible confirmation 'Proposal created — Shift to Commercials'. No extra click. Carry forward client/reference/team/service, known data; commercial inputs can be blank and remain editable later. Distinguish zero from unknown. Do not advance commercial status by merely navigating. Save draft / skip for now / go back / save & continue where appropriate. Continue from commercial to submission, then discussions/revisions after actual submission. Do not force final outcome or attachments prematurely.
5. Dynamic commercial calculations: currency, fee, VAT %, discounts, third-party payout, cost, reimbursement, NFR, recovery and margin; final agreed fee required only when won. Preserve submitted and revised quote history. Verify decimal validation for blanks and formatted numbers.
6. Browser-based end-to-end tests: actual intake with no attachment, automatic commercial transition, partial save, edit later, submission, revision, communication, snooze, inactivity request by manager/partner, admin approval, reactivation and closure. Test permissions for delegated junior user and manager workload. Record actual results; don't equate HTTP tests or static HTML rendering with real browser workflows.

### Preserve Build 4 expectations
Merged clickable KPI/navigation cards, active selection, role-scoped dashboard and manager filters, snoozed register, Go Back restoring filters/scroll with unsaved changes protection, integrated autocomplete dropdowns, red asterisks and conditional validation, service from/to dates, KYC completion/date, persistent readable Oman-themed ticker with speed slider/pause and reserved bottom space, export dropdown at far right (Excel/PDF/CSV/PNG/clipboard/print), report title/date/user/currency, group master and group-client display, contacts, dummy records 5–10 per major scenario, approvals, revision history, chronological handover, follow-up owner and comments, direct dashboard actions, hover preview, configurable dates. Hide administration from non-admin. Preserve backend permissions and record locking. Keep junior access restricted to delegated activities. Preserve past build and separate new database. Earlier gaps (bulk Excel import, advanced renewal analysis, document-inclusive backup/restore, soft deletion, personal reminders, production security) are not verified complete; track separately rather than claim completion.

### Run baseline
From Proposal_Tracker_4: `python -m pip install -r requirements.txt`; `python -m unittest discover -s tests -v`; `python run_app.py`; open http://localhost:8766 in the same environment as server. Windows launchers included. Demo usernames admin, partner, partner2, manager, manager2, user, user2; password for all: AicaDemo!2026. Build 5 should have own launch commands and updated standalone run/demo guide, credentials, changelog, actual tests, UAT checklist and full ZIP including CSS/JS/assets. No real client data. Prior test results are historical; user-reported defects supersede previous pass claims.

### Working style
First establish runnable browser demo and show actual workflow. Take feedback and fix in iterations. State what is tested, what is not and any blockers. No changes to original Build 4. No submission or video upload without explicit instruction. Once product is accepted, update proposal-only submission documentation, presentation and GitHub package. Ignore FS Review references. Provide exact commands and credentials every release.

---

## Appendix E. Build 5 enhancement register

*Source: `ENHANCEMENT_REGISTER.md`*

## Consolidated enhancement register · Build #5

| ID | Requirement or defect | Build #5 disposition |
|---|---|---|
| B5-01 | Save verbal inquiries with no attachment or price | Initial upload labelled optional. File requirement is limited to the standalone Attach document action. Multiple documents can be attached individually after intake. |
| B5-02 | Manager Workload shows template expressions | Interpolation corrected. Role-scoped cards show active, assigned and overdue bid counts. Overdue means an active, unsubmitted bid with a past deadline, excluding On hold. |
| B5-03 | Commercial Planning inaccessible after creating records | Build #4 emitted an empty, unquoted class attribute that consumed the link's href in Chromium. Build #5 quotes the attribute on every tab and links directly to Commercial Planning for Received and Drafting rows. |
| B5-04 | Automatic transition and reference | Successful creation opens Commercial Planning with the generated reference, client, service, engagement team and confirmation. Skip changes the screen without changing proposal status. |
| B5-05 | Save and reopen partial commercial data | Blank fees, budgets and payouts can be saved. Explicit zero is retained. Discount can be captured before fee. An agreed final fee is required at Won. Foreign currency drafts allow a blank rate. Submission requires applicable exchange rates. |
| B5-06 | Commercial calculations and quote history | Live OMR estimate cards and server-side Decimal validation. Save & continue goes to Submission. Recording actual submission opens Discussions & revisions. Original and revised quotes remain separate records. |
| B5-07 | Professional workflow polish | Added contextual actions, estimate cards, optional document styling and focus indicators. User visual approval pending. |
| B5-08 | Separate release and data | Independent folder, SQLite and document paths, session cookie and port. Build #4 source files preserved. |
| B5-09 | Browser QA and interactive UAT | Chromium test results and manual checklist provided. Cloud Browser could not reach the Work localhost. Windows UAT pending. |
| B5-10 | Retained Build #4 expectations | See the 78 accumulated entries in [Build #4 history](history/BUILD_4_CHANGELOG.md). Existing features are carried forward, subject to manual UAT. |
| Backlog | Bulk import/correction, renewal analysis, comparative snapshots, personal reminders, soft delete/restore, document-inclusive backup/restore, production security | Deferred. |
| Approval gate | Presentation, video and GitHub submission | Pending product approval. |

---

## Appendix F. Build 5 verification record

*Source: `BUILD_5_TEST_RESULTS.md`*

## Build #5 · Verification results

30 November 2026 · Muscat time

Tests used isolated, freshly seeded SQLite databases and fictional data. All 17 files from the extracted Build #4 baseline matched the original handover byte for byte. Build #4 passed its 11 existing regression tests.

### Build #4 reproduction in Chromium

- Intake saved without a file and generated a proposal reference. The separate Attach document form displayed a required file input on the same intake screen.
- Manager Workload displayed literal Python expressions in its manager cards.
- Chromium parsed the inactive tabs as text after an empty, unquoted class attribute consumed the following href. Commercial Planning was visible as a label and absent from the browser's link tree. This explained why an HTTP test could open Commercial Planning directly while a user could not click into it.

### Build #5 results

- 11 automated Python/HTTP checks passed. These cover seed integrity, role scope, dashboard filters, client/KYC, lifecycle, reminders, exports, leases, junior restrictions, ticker assets and financial calculations.
- Chromium browser results follow. These checks used real sign-ins, dropdown selections, fields, links, buttons and form submissions.

```text
PASS workload: admin
PASS workload: partner
PASS workload: partner2
PASS create, skip, partial save and dashboard reopen: admin
PASS create, skip, partial save and dashboard reopen: partner
PASS explicit zero remains distinct from blank
PASS request inactivity: partner
PASS create, skip, partial save and dashboard reopen: manager
PASS blank foreign exchange draft and later rate entry
PASS request inactivity: manager
PASS two attachments added after intake
PASS live calculation, save and continue, submission, follow-up and revision history
PASS junior delegation and commercial masking
PASS admin approval, reactivation and closure
PASS snooze action and register
```

### Calculation cross-check

For an OMR quote with gross 10,000, discount 500, payout 1,000, budgeted cost 2,000, reimbursement 10% and VAT 5%, net fee is 9,500, net fee revenue is 8,500 and contribution is 6,500. Recovery is 425% and margin is 76.47% when rounded to two decimal places. Reimbursement is 950. VAT is 522.500, giving a total of 10,972.500. The browser asserted the net fee revenue and total. The foreign-currency draft check asserted OMR 346.050 on USD 900 net at 0.3845 OMR per USD.

### Pending verification

Cloud Browser returned connection refused for the Work local server. The available hosted preview targets static assets or a Worker, so no hosted Python/SQLite preview was established. Browser evidence is from Chromium inside the Work runtime. Local Windows user acceptance, browser clipboard/print/export appearance, full dashboard scroll and display scaling checks remain on the UAT checklist. The regression tests cover the two-session edit lease and authorization via HTTP. Release acceptance remains with the user.

---

## Appendix G. Expert-reviewed builder prompt V2

*Source: `AICA_Proposal_Management_Builder_Prompt_V2.docx`, text extracted from the supplied Word file.*

### AICA Proposal Management

Expert-reviewed builder prompt | Version 2.0 | 29 November 2026

Status: proposed specification, not approved business rules. Prepared for use with Claude Code, Codex or another coding agent.

### Part A — Review findings and decisions

Source: user-supplied Claude draft and coverage recap. The linked Claude discussion was inaccessible; voice questions 1–5 and unseen documents cannot be independently reconciled. Obtain the exported discussion before signing off completeness. All additions below are recommendations, not confirmed user decisions.

- Separate commercial outcomes from KYC, independence and acceptance clearance; an administrator is not automatically a risk approver.

- Define fee approval, service-level awards, renewal history, deadlines, actual versus budgeted economics, VAT and reimbursements.

- Centralize database and document storage; enforce row-level authorization, immutable submitted versions, concurrency controls and backup restoration.

- Define KPI denominators, event dates and historical snapshots. Do not erase inactive clients from historical performance.

- One-day demo is feasible only as a constrained prototype; OCR, production security and regulatory workflows require validation before live data.

### Original decisions — confirm before implementation

C1 — Margin denominator: NFR primary, gross fee secondary. Pending confirmation.

C2 — Temporary KYC / inactive client: Temporary pending review; warning persists; admin-only client activation. Pending confirmation.

C3 — USD rate: 0.3845 planning rate; editable per revision. Pending confirmation.

C4 — KYC location: Client-level restricted vault. Pending confirmation.

C5 — Original names: Preserve original name and bytes. Pending confirmation.

C6 — New service: Admin-approved master entry. Pending confirmation.

C7 — Service period: Mandatory audit and tax. Pending confirmation.

C8 — Cancelled: Map to Withdrawn; preserve original imported label. Pending confirmation.

C9 — On hold: Pause follow-up and inactivity clocks. Pending confirmation.

C10 — Lost-price variance: Our final comparable fee minus winning fee; percentage of winning fee. Pending confirmation.

C11 — Demo: One day; 20 proposals, five clients. Pending confirmation.

C12 — Branding: User to supply name, logo, company. Pending confirmation.

C13 — Third-party payout: Permitted only under approved firm policy and applicable ethics rules. Pending confirmation.

### Additional decisions — recommended defaults

D01 Platform: office-hosted Django/PostgreSQL; admin desktop wrapper; confirm Windows/server ownership, LAN access, users and firm/branch scope.

D02 Approval matrix: confirm risk approver, partner/manager authority, fee/discount/margin thresholds, delegation and whether maker-checker is mandatory.

D03 Pricing: gross entry before discount; VAT and reimbursements separate; define cost basis (direct or fully loaded), rates, rounding and zero/negative NFR handling.

D04 Lifecycle: multi-service partial awards, revised scope, renewal linking, cancellation after win, close reason, reactivation authority and evidence of award.

D05 Scheduling: calendar days, Muscat timezone, weekend rules, on-hold resume policy, reminder dismissal and bulk closure authority.

D06 Risk: required KYC document types, PEP/sanctions workflow, beneficial ownership thresholds, retention, privacy and independence policy; define hard versus soft gates.

D07 Analytics: access to firm-wide aggregates, pipeline probability model, loss percentage denominator, fiscal year, historical comparisons and export permissions.

D08 Operations: backup destination, retention, recovery targets, permitted OCR engine, upload limits, production security and testing responsibilities.

D09 Import: legacy reference handling, duplicate rules, mandatory fields, historic dates and approved Excel template.

D10 Scope: confirm whether engagement letters, actual time/cost, invoicing and email integration are future releases; no assumption that proposal values equal recognized revenue.

### Part B — Copy-ready builder prompt

ROLE: Act as a senior Python architect, business analyst, QA engineer and professional-services workflow specialist. Build a secure, auditable proposal management application. Optimize winning suitable work and timely follow-up, not blame. Treat all C and D decisions as pending until answered. Ask a consolidated set of clarification questions before coding; show recommended defaults and obtain approval. Do not silently replace original requirements or claim unimplemented features work.

### 1. Architecture and delivery

Use Python, preferably Django with PostgreSQL for production. One central server/database and protected document vault; browser access over office LAN, desktop window for administrator via thin wrapper to same app. Do not put SQLite on a shared network drive. A local SQLite demo is acceptable only if explicitly approved and documented as non-production. Use migrations, environment-based secrets, modular apps, dependency lock, installation scripts, health checks and structured logs. Run scheduler as a separate persistent service with idempotent jobs. Store UTC timestamps and display Asia/Muscat. No external cloud processing of client data without approval. Deliver source, README, schema/ERD, permission matrix, tests, sample data and setup/backup/restore instructions. No hardcoded credentials.

### 2. Users and access

Administrator creates, disables and resets users; manages masters and restores soft-deleted records. Engagement Partner and Manager can view/edit assigned proposals only, no deletion. Enforce server-side authorization on every query, export, search, attachment and API, not merely screens. Separate system administrator permissions from professional risk approval; add risk approver capability subject to D02. Restrict KYC to authorized persons; define shared-client access without exposing other proposals. Support assignment history, temporary delegation, account deactivation and reassignment. Password hashing (Argon2 or equivalent), rate limits, CSRF protection, TLS, secure sessions, timeout, optional MFA and access logging. Audit privileged activity; no ordinary user may edit logs.

### 3. Client and group master

Unique internal ID; legal and trading names, Arabic name optional, CR number, tax/VAT ID, country, address, industry, website, prospective/existing client flag, group and parent relationship. Multiple contacts with name, designation, email, mobile, primary contact and active/former status. Normalize names and check CR, country and fuzzy matches; explicit duplicate confirmation with reason, user/time. Admin-only client deactivate/reactivate, reason required; prevent new proposals for inactive clients; warn on open proposals and resolve explicitly. Exclude inactive clients from default current searches/active analytics but preserve historical reports. Group hierarchy cannot contain cycles. Roll up proposal fees and budgeted cost by company/group without counting duplicates; keep group history. Client actual revenue is out of scope unless separately integrated.

### 4. Proposals and workflow

Unique AICA-YYYY-NNN reference generated transactionally, never reused; allow expansion beyond 999. Store client/group, opportunity title, received date, RFP reference, source/referral, deadline and timezone, expected decision date, priority, partner, manager, contacts, scope, assumptions, exclusions, commercial notes, next action and owner. Services: Audit, Tax, Valuation, Agreed-upon procedures, Advisory, Internal audit, Due diligence, Accounting support, Liquidation, Others/free text. Admin approves permanent new services. Editable service descriptions, period start/end or FY; required for audit/tax pending C7. Support multiple service lines with fee/cost/period per line and partial wins subject to approval; distinguish alternate options from additive scope. Link previous-year proposal/renewal and show fee changes. Capture tender eligibility, submission checklist and proposal validity date.

Commercial states: Received, Drafting, Sent, Under negotiation, On hold, Withdrawn, Won, Lost, Inactive, Closed; proposed additional approval substate and partially won outcome. Define allowed transitions, mandatory fields and role permissions. Sent requires actual date, sender and submitted document; Won requires accepted version, date and written evidence or approved exception; Lost requires reason, date and competitor if known. Closed requires reason and preserves prior outcome. On hold requires reason and review date. Maintain event history and prohibit impossible dates. Corrections require authorized reason and audit log. Separate commercial status, compliance status and engagement readiness; do not automatically treat Won as authorization to begin work.

### 5. Revision and approval control

Initial version AICA-YYYY-NNN, then -R1, -R2, etc. Draft revisions editable; submitted version immutable, including service lines, quoted fee, discount, FX rates, costing, payouts, dates, sender and document links. New versions clone prior data, prompt for change note and never overwrite source. No side-by-side comparison screen required. A draft revision must not replace the latest submitted version in reporting. Approval rules by fee, discount, contribution, risk and authority; significant changes invalidate prior commercial approval. Record decision, approver, reason and time. Prevent self-approval where policy requires. Use optimistic concurrency/version checks and unique constraints; alert on stale edits.

### 6. Currency and proposal economics

Base OMR; each fee, cost and payout line has ISO currency, original amount, rate expressed as OMR per foreign unit, rate date/source and converted amount. USD planning default 0.3845 (C3); OMR rate 1; no missing/zero FX rate allowed. Preserve rates in submitted versions. Use Decimal, not binary float, with currency precision and OMR three-decimal presentation; approve rounding policy. Gross fee before discount recommended; discount amount or percentage with one authoritative input, validate 0–100%. Fees exclude VAT and separately identified reimbursements. Capture VAT treatment/rate, tax amount, total payable and disbursements; do not assume all services taxable at same rate. Multiple payout lines: payee, service, approver, currency, purpose, optional description, policy clearance. Separate referral/commission, subcontract and pass-through costs; prevent double deduction.

Budgeted internal cost: manual total or hours by grade × approved cost rate, with cost-rate snapshot and override reason. NFR = gross professional fee − discount − approved third-party payouts. Recovery = NFR/internal cost × 100. Budgeted contribution = NFR − internal cost. Margin = contribution/NFR × 100; secondary gross margin = contribution/gross fee × 100. Zero cost or nonpositive NFR: relevant ratio N/A, flag exceptions; retain negative contribution. Validate gross 10,000, discount 0, payout 1,000, cost 6,000: NFR 9,000; recovery 150%; contribution 3,000; NFR margin 33.33%; gross margin 30%. Calculate live, persist version inputs and reconcile totals. Do not label quoted value actual accounting revenue or contribution actual profit.

### 7. KYC, independence and acceptance

Client-level KYC document vault with required checklist by client/service/risk; CR, authorized signatories, directors/promoters and ultimate beneficial owners as applicable; effective dates and former persons retained. Store doc type, masked ID, issuing country, expiry, verification, version, current flag, reviewer and source. Upload PDFs/scans; local OCR in first-version target, reuse earlier OCR only after user supplies it. Extract fields into staging, confidence and page reference; user validates before updating master. Never silently overwrite data. Handle unreadable and non-expiring documents. Warn at proposal creation/sending and daily for expired/within 45 days; prompt renewal request.

Capture PEP, sanctions/AML screening evidence, risk rating, risk team comments, review date, follow-up and periodic review policy. Separate independence/conflict check at client/group/service level, existing audit relationships, prohibited services, safeguards and evidence; separate acceptance/continuance decision, predecessor communication where applicable and resources/competence review. KYC complete requires approved checklist, valid documents and risk comment under original rule; Partner/Manager temporary mark remains pending until authorized approval, warning persists. Original draft allows all three roles to override KYC warnings at status changes with comment: retain only for policy-authorized commercial soft warnings; never bypass mandatory legal, sanctions, independence or engagement acceptance gates. Record exception, approver, rationale, expiry and remediation. Show scoped exception dashboard for all three roles. A commercial win may be recorded but engagement release requires mandatory clearances. Third-party payouts require ethics/policy approval; no blanket authorization.

### 8. Follow-ups and inactivity

Default follow-ups 3, 7, 14 calendar days after each actual send, editable; restart on each submitted revision, not draft. Admin, assigned partner and manager receive per-user reminders. Login pop-up plus permanent due/overdue list; close popup without completing task; snooze 15 minutes, 1 day, 2 days, custom; dismiss/snooze all and per item. Dismiss affects notification only, not outstanding follow-up; completion requires action/result. Record call/email/meeting notes, contacts, commitments, attachments, owner and next date. Green on track, amber from 3 days before due, red overdue. Stop commercial follow-ups at Won, Lost, Withdrawn, Inactive, Closed; compliance remediation remains independent.

No submitted revisions and no result: inactive 35 days after first send; with revisions 15 days after latest submitted revision; fixed limits and warning 5 days before. On hold pauses clocks, recommended resume remaining time; record hold intervals. Manual reactivation requires reason and log; inactivity clock disabled until next actual revision submission then fresh 15-day count. No automatic Lost or Closed. Inactive leaves active pipeline but remains searchable/history. Provide authorized bulk close preview, selection, reason and audit event per record. Scheduler must process missed runs on restart without duplicates. Email phase later.

### 9. Outcomes, competitor and conversion

Win/loss/withdrawal/close reasons: price, relationship, timing, scope, capacity, risk, client cancelled, no decision, Others text; outcome date and remarks. Competitor master with duplicate check, aliases and unknown option; winning amount, currency, FX rate, source/date and reliability (confirmed/estimated/unknown). Compare like-for-like fees excluding VAT and normalize period/scope; flag non-comparable values. Loss gap = our final submitted comparable fee − winning comparable fee; percentage = gap/winning fee ×100 (proposed C10). Missing or zero denominator: N/A. Example 10,000 vs 8,000 gives 2,000 and 25%. Report losses by competitor, frequency, known comparable sample size and gap. Capture accepted service lines, negotiated final fees, acceptance evidence, engagement letter/PO status, engagement ID and handover owner; no billing or revenue posting unless future integration approved.

### 10. Documents and privacy

Drag/drop multi-file uploads with preview. Client stable-ID folder / KYC; Client / Proposal reference / RFP received, Proposals submitted, Other, Miscellaneous. Uniform display names: KYC type/person or company/masked number/expiry; proposal reference/version/date. Preserve original filename, immutable bytes, uploader/time, size, MIME and SHA-256. Do not put full personal ID in exposed paths. Avoid path traversal, unsafe extensions, executable uploads and collisions; enforce size limits and malware screening before production. Store outside public web root; authenticated downloads only. Support versioning, search metadata, preview and download audit. Retention, legal hold, authorized deletion, export masking and encryption at rest/in transit subject to firm policy and applicable Oman privacy law. No real KYC in demo.

### 11. Dashboard and reports

Role-scoped global search on all screens: client, group, reference, partner, manager, contact; filters status, service, year, owner, risk, due dates and currency. Dashboard cards drill into filtered records and authorized source documents. Pipeline value = latest submitted active fee excluding VAT, separately show unsent draft and on-hold amounts; weighted pipeline = eligible fee × approved probability; label estimates. Win rate = Won/(Won+Lost) by outcome date; partial award rules pending D07. Show counts and values, median time to award, overdue follow-ups, pending approvals, KYC exceptions, ageing, renewal and deadline alerts, discount and fee trends, partner/service/group breakdown. Aggregate margin = sum contribution/sum NFR, recovery = sum NFR/sum cost; never arithmetic average of individual rates. Distinguish deal count, revision count and service count. Preserve historical outcomes even if clients later inactive.

At 6 pm Muscat generate daily snapshot, display on login if offline; new, sent, revised, overdue, newly inactive; performance sent, active, won, lost, withdrawn for month/YTD/overall and equivalent prior-year periods. Define sent by first send date, revisions by revision send date, outcome by outcome event date, active as-of period end; store snapshots or reconstruct from events, no hindsight bias. Overall comparison use explicit equal cutoffs, not ambiguous lifetime prior year. Summary report client, contacts, fees, revisions, status and key notes, no document attachments; consistent screen/print/export layout. Export Excel/PDF/CSV with filter parameters, as-of time and totals; prevent CSV formula injection; enforce scope and masking. Email delivery future phase.

### 12. Data model, backup and audit

Normalized entities: users/roles, groups, clients, contacts, persons/ownership, services, proposals, service lines, revisions, FX rates, cost grades/lines, payouts, approvals, risk checks, documents, outcomes, competitors, communications, tasks, per-user notifications, status events, snapshots, import batches and audit events. Use FK constraints, indexes, atomic transactions, uniqueness, soft delete and optimistic locking. Append-only audit events: actor, timestamp, action, entity, before/after changes (mask sensitive values), reason and correlation ID. Admin restore with conflict checks. Protect audit logs from ordinary admin edits; do not promise absolute immutability against database superuser. Daily dated consistent DB+vault backup and admin one-click backup; encrypted separate device/location in addition to working folder. Manifest and checksums, retention settings, documented restore test and failure alert. Confirm recovery objectives; reconcile DB and document references.

### 13. Import, demo and branding

Manual entry plus downloadable Excel template for clients, groups, contacts, proposals and versions; staging preview, row-level validation/errors, on-screen correction, import valid rows only, idempotent re-upload and batch reconciliation (read/valid/rejected/created/updated). No silent duplicates or overwrites; historical dates preserved and import audit logged. Demo: five fictitious clients, one group, about 20 proposals across all states, R1–R3, competing bids, multiple currencies, KYC exceptions, overdue/hold/reactivation examples and prior-year records. Two or three manual entry demonstrations. Branding name/company/logo supplied by user; accessible responsive interface, consistent navigation and no hardcoded production identity.

### 14. Delivery stages and acceptance tests

Day-one target: runnable synthetic-data demo with login, scoped CRUD, group/client master, proposal revisions, economics, basic document upload, reminders, outcomes and dashboard; show actual implemented features and limitations. OCR is requested in first version: demonstrate local OCR if feasible, otherwise explicitly mark as incomplete and obtain approval; do not pass off mock OCR as functional. Phase 1 completion requires all approved requirements, risk gates, import/export, tests, security, backup/restore and user acceptance. Phase 2: email, integrations, engagement/time/billing links only if agreed. Production release requires firm risk/IT sign-off.

- Role isolation: partner cannot open another partner’s proposal through direct URL, export or file download; disabled account denied.

- Two simultaneous creates get unique refs; stale update rejected; submitted revision unchanged; draft revision not counted in sent pipeline.

- Finance: baseline test above; discount 500 gives NFR 8,500, contribution 2,500, recovery 141.67%, margin 29.41%; USD 1,000 at 0.3845 gives OMR 384.500. Test zero cost, negative NFR, multiple currencies and rounding.

- Risk: incomplete KYC stays visible after temporary mark; unauthorized override blocked; Won does not release engagement with failed mandatory check.

- Time: simulate day 3/7/14, day 30 warning/day 35 inactivity, revision day 10 warning/day 15 inactivity, hold/resume, manual reactivation and server restart; no duplicate reminders.

- Reports: partial award and repeated revisions do not double count; prior-year as-of report unchanged by later edits; group totals reconcile; competitor fee unknown excluded from gap.

- Import same batch twice; invalid rows correct/reload; malicious filename and spreadsheet formula handled; restore backup to clean environment and verify records/doc hashes.

Before declaring completion: provide test evidence, known limitations, assumptions approved/unapproved, deployment instructions and feature-by-feature traceability to original sections 1–13 plus C/D decisions. Do not claim legal compliance or production readiness solely because a checkbox exists.

### Part C — Reference and validation notes

Central Bank of Oman, Fixed Peg: https://cbo.gov.om/Pages/FixedPeg.aspx — USD 2.6008 per OMR. Daily rates: https://cbo.gov.om/Pages/DFESearch.aspx — 29 Nov 2026 buying 0.384, selling 0.385 OMR per USD. Planning midpoint 0.3845 is reasonable, not a mandatory transaction rate.

IESBA Code: https://www.ethicsboard.org/iesba-code — consult applicable edition, particularly conflicts, professional appointments, fees and other remuneration, confidentiality and independence standards. Firm-specific policy and Oman legal requirements remain to be verified. No legal opinion is asserted.

Original discussion link (not accessible during review): https://claude.ai/artifact/WT677e7PrVPq4DsQWt5ZnB#55207fd3-f05e . Obtain export and voice Q1–5 before final approval.
