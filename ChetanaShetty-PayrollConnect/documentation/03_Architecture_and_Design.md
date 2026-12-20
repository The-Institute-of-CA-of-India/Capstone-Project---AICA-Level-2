# Architecture and Design

## 1. Layered architecture

```mermaid
flowchart TB
  subgraph UI["Presentation (PySide6)"]
    CA[ca_app screens]
    CL[client_app screens]
    UC[ui_common: shell, login/lock, widgets, shared pages]
  end
  subgraph SV["Services (orchestration)"]
    AUTH[auth]
    PS[payroll_service]
    XS[exchange_service]
    IS[import_service]
    RS[review_service]
    BS[backup_service]
  end
  subgraph CORE["Core (pure, deterministic)"]
    PE[payroll_engine]
    TE[tax_engine]
    TDS[tds_engine]
    TC[tax_config + JSON]
    VAL[validators]
    AD[anomaly_detection]
    CM[column_mapping]
    SEC[security]
  end
  subgraph DATA["Data"]
    REPO[repository]
    AUD[audit hash chain]
    DB[(SQLite)]
  end
  subgraph IO["Import / export / reports"]
    XI[excel_import]
    PX[payroll_exchange]
    REP[reports xlsx/pdf]
  end
  CA --> UC
  CL --> UC
  UC --> SV
  SV --> CORE
  SV --> REPO
  SV --> IO
  REPO --> DB
  REPO --> AUD
  AUD --> DB
  TDS --> TE
  TDS --> TC
  TE --> TC
```

The core modules have no UI or database dependencies, so they can be tested on their own. The 37 engine tests run without a database.

## 2. Data flow (monthly cycle)

```mermaid
sequenceDiagram
  participant HR as Client (HR)
  participant C as Payroll_Client
  participant F as .payroll file
  participant A as Payroll_CA
  participant CA as CA reviewer
  HR->>C: masters, attendance, incentives (or Excel import)
  C->>C: proration, validation
  C->>F: seal: X25519+HKDF+AES-GCM, Ed25519 signature, YTD history
  F->>A: delivered by the user's own channel
  A->>A: verify signature, sender key, hash, duplicate; preview
  CA->>A: approve tax configuration, declarations
  A->>A: projection + annual tax + monthly TDS (normal / incentive)
  A->>A: anomaly check, review summary
  CA->>A: override (with reason) / approve & lock
  A->>F: .approvedpayroll encrypted for client key, signed by CA
  F->>C: import, verify CA signature, lock
  C->>HR: payslips, bank payout, salary sheet
```

## 3. Entity-relationship model

```mermaid
erDiagram
  companies ||--o{ employees : employs
  companies ||--o{ payroll_runs : has
  companies ||--o{ company_settings : configures
  employees ||--o{ salary_structures : "paid per"
  salary_structures ||--o{ salary_structure_revisions : "revised by"
  payroll_runs ||--o{ monthly_salary : contains
  employees ||--o{ monthly_salary : "appears in"
  payroll_runs ||--o{ monthly_tds : "TDS of"
  payroll_runs ||--o{ payroll_approvals : "approved/reopened"
  payroll_runs ||--o{ payroll_anomalies : flags
  employees ||--o{ tax_declarations : declares
  employees ||--o{ previous_employer_details : "prior income"
  employees ||--o{ tax_regime_selections : "regime history"
  employees ||--o{ annual_tax_computations : "computed for"
  companies ||--o{ payroll_submissions : "packages in/out"
  companies ||--o{ import_history : imports
  companies ||--o{ column_mappings : remembers
  app_users }o--|| user_roles : has
  tax_config_versions }o--o{ annual_tax_computations : "calc_version"
  audit_log }o--o| companies : "scoped to"
```

Key rules enforced in the schema and repository:

- `UNIQUE(company_id, emp_code)`, so the same code can exist in different clients.
- `UNIQUE(company_id, fy, month_index, version)`. A correction or reopening creates a new version. The `locked` flag blocks writes to approved runs.
- Amounts are stored as exact decimal **TEXT**. PAN and bank account are stored as `*_enc` (AES-GCM) together with a masked copy. The PAN also has an HMAC blind index for duplicate detection.
- `audit_log.row_hash = SHA-256(prev_hash ‖ canonical row)`, which makes the log tamper-evident.

## 4. Security design

| Asset | Protection |
|---|---|
| Passwords | scrypt (n=2^14, r=8, p=1) with a per-user salt. Never stored in plain text |
| PAN, bank account | AES-256-GCM with a random 32-byte data key (DEK). The DEK is wrapped per user with a key derived from that user's password. No key is stored in source code or in clear on disk |
| Package confidentiality | Ephemeral X25519 key with the recipient's static X25519 key, then HKDF-SHA256, then AES-256-GCM. The header is authenticated as associated data |
| Package authenticity | Ed25519 signature over the header and ciphertext. Sender keys are registered on first use (TOFU) or in advance from a key card. A mismatch is refused |
| Replay / duplicates | Submission ID and file SHA-256 are registered. A second import is refused |
| Backups | The whole database is encrypted with AES-256-GCM under a scrypt key from the backup password |
| Session | Lockout after 5 failures for 15 minutes; idle lock with re-authentication |
| Audit | Append-only hash chain; integrity verification in the UI |

## 5. Statutory configuration

`tax_configs/<year>.json` is validated by Pydantic (`core/tax_config.py`; schema exported to `schema.json`). The validation checks:

- the year code matches the start year;
- slabs are strictly increasing and end open-ended;
- rates are between 0 and 100;
- both regimes are present;
- references and sources are mandatory.

The SHA-256 of each file is part of the calculation version. Approval is stored per year and fingerprint in `tax_config_versions`, so any edit to a file needs fresh approval.

## 6. Error handling

- Every UI action runs through `widgets.guarded`. Exceptions appear as messages and never crash the application.
- Multi-row operations (imports, approval, reopening, TDS computation) run inside SQLite transactions and roll back on error.
- Excel error cells (#N/A, #REF!) are read as blank and reported in the import warnings.
