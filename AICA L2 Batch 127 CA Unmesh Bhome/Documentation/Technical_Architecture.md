# Technical architecture and controls

CA Unmesh Bhome | ICAI Membership No. 125660 | AICA Level II, Batch 127 | Muscat, Oman | Build #7 | 30 November 2026

## 1. Design boundary
Single-department, locally hosted commercial management demonstration. The runtime does not call an LLM, email provider, external exchange-rate service or SharePoint. AI is used in development. The app is bound to loopback 127.0.0.1:8767; office LAN rollout is not enabled in the supplied code.

```text
Chrome / Edge (local browser)
  | HTTP 127.0.0.1:8767; HTML forms, JS, CSS
  v
run_app.py / ThreadingHTTPServer / Handler
  |-- Authentication, session, CSRF and scope checks
  |-- Dashboard, client master, proposal lifecycle, reports
  |-- Decimal economics, revisions, events, competitor intelligence
  |-- Edit locks, optimistic versions, validation
  |-- Scheduler thread: periodic reminders / inactivity / snapshots / backup
  v
SQLite: data_5/aica.sqlite       Local document store: data_5/documents/
  |                                   |
  +-- database-only backup           +-- stored safe filenames + metadata
```

## 2. Modules and files
`run_app.py` contains server, schema/migrations, seed, calculations, HTML rendering, routes and embedded current CSS/JavaScript. `ui.css` and `ui.js` are retained inherited files; current `/ui.css` and `/ui.js` endpoints serve embedded assets. Python standard-library HTTP/SQLite handles application/storage. openpyxl provides XLSX exports; ReportLab provides PDF exports; CSV uses standard library. No external API key required. Data location may be overridden with `AICA_DATA`. Local demo credentials seeded only if users table empty.

## 3. Logical data model
| Entity | Relationship / purpose |
|---|---|
| users | Role, salted password hash, activation |
| groups, clients, contacts | Group → companies → contacts; client KYC flag/date |
| proposals | Client, partner, manager, delegated user, service, lifecycle, dates, financial inputs, status, version |
| revisions | Unique (proposal, revision) immutable submitted snapshot |
| competitor_intel, competitors | Dated competitor observations and master names |
| comm, events, audit | Communication, timeline and audit records |
| reminders, tender_items | Due dates, snooze status and tender checklist |
| documents | Linked original/stored filename, category, date, uploader and revision |
| locks | One active editing token and expiry per proposal |
| snapshots | Daily status-count snapshot |

## 4. Access model
Admin unrestricted proposal scope and administrative actions. Partner/Manager scope based on assigned partner or manager ID; Junior scope via delegated assistant ID, with restricted routes and activity rendering. Route-level checks supplement hidden controls. Password hashing uses PBKDF2-HMAC-SHA256 with per-password salt; session token stored in memory, CSRF checks on forms, SQL parameters used for record queries. Locks expire after 900 seconds; optimistic record versions detect changes. Existing editing heartbeat and save handling need real-browser validation, including multiple windows. Do not claim penetration testing or comprehensive security assurance.

## 5. Calculation and reporting design
Decimal arithmetic for financial rules; OMR per quotation unit and independent payout conversion rate. Net fee and payout converted to base OMR; cost is OMR. NFR, contribution, recovery and margin computed from budget inputs; not actual revenue/profit. VAT and reimbursement separately calculated. Submitted quote inputs snapshot in revisions. Dashboard and register query authorised rows; register applies further filters, column choices and sort. CSV, XLSX and PDF exports include header metadata. Browser-saved view stored locally, not centrally synced. Screenshot sharing is browser-dependent; masking is limited.

## 6. Operating risks and future architecture
Prototype uses local SQLite, loopback HTTP and in-memory sessions. Host must stay awake for scheduler; restart reinitialises session state. Backup covers SQLite only; document restoration not implemented comprehensively. Future: approved always-on server, central database, multi-department common master and access segregation, Entra ID/TLS, audited document vault or SharePoint via Graph, reliable scheduling and recovery drills. No live database on shared drive; no production rollout without IT/security/privacy review.
