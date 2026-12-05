# InsureGuard data model

Entity-relationship diagram for the Supabase Postgres schema in [`db/schema.sql`](../db/schema.sql). All data is synthetic and fictional.

```mermaid
erDiagram
    insurers {
        uuid id PK
        text name UK
        text type "public | private | standalone | reinsurer"
        timestamptz created_at
    }
    brokers {
        uuid id PK
        text name UK
        timestamptz created_at
    }
    policy_classes {
        uuid id PK
        text name UK
        timestamptz created_at
    }
    policies {
        uuid id PK
        text policy_no UK
        uuid class_id FK
        uuid broker_id FK "nullable"
        text insured_entity
        date period_start
        date period_end
        char currency "default INR"
        text status "draft | active | expired | cancelled | renewed"
        text territory
        text description
        int claim_notification_days "nullable, days to notify a loss"
        timestamptz created_at
    }
    policy_layers {
        uuid id PK
        uuid policy_id FK
        uuid insurer_id FK
        text role "lead | follower"
        numeric share_pct "0-100"
        numeric layer_from "INR"
        numeric layer_to "INR"
        timestamptz created_at
    }
    premium_history {
        uuid id PK
        uuid policy_id FK
        text financial_year "FY2024-25"
        numeric premium "INR"
        numeric sum_insured "INR"
        numeric deductible "INR"
        numeric rate_on_line "fraction"
        numeric tax "INR"
        timestamptz created_at
    }
    claims {
        uuid id PK
        text claim_no UK
        uuid policy_id FK
        date date_of_loss
        date intimation_date "empty only for draft"
        text cause_of_loss
        text location
        text description
        numeric reserve "INR, total incurred estimate"
        numeric paid "INR"
        text status "draft | intimated | under_survey | open | settled | closed | repudiated | withdrawn"
        text surveyor
        date closed_date
        numeric estimated_loss "INR, first estimate (drafts)"
        int notification_days
        text notification_basis
        date notification_deadline
        text source_ref UK "email Message-ID"
        jsonb ai_extraction "value + source_clause + page"
        timestamptz created_at
    }
    claim_payments {
        uuid id PK
        uuid claim_id FK
        date payment_date
        numeric amount "INR"
        text type "interim | final | fee | recovery"
        timestamptz created_at
    }
    documents {
        uuid id PK
        uuid policy_id FK "nullable"
        uuid claim_id FK "nullable"
        text name
        text storage_path
        text doc_type
        timestamptz created_at
    }
    policy_analyses {
        uuid id PK
        uuid policy_id FK
        jsonb extracted "value + source_clause + page per key"
        text source_clause
        int page
        text risk_rating "low | medium | high | critical"
        boolean verified
        text verified_by "reviewer name, set with verified"
        timestamptz verified_at
        timestamptz created_at
    }
    alerts {
        uuid id PK
        uuid policy_id FK
        text alert_type
        date due_date
        timestamptz sent_at "null = pending"
        text channel
        timestamptz created_at
    }
    renewal_tasks {
        uuid id PK
        uuid policy_id FK
        date term_end "expiry being renewed"
        text step "6 checklist steps"
        boolean done
        timestamptz done_at "null while open"
        text note
        timestamptz created_at
        timestamptz updated_at
    }

    policy_classes ||--o{ policies : classifies
    brokers |o--o{ policies : places
    policies ||--o{ policy_layers : "is shared in"
    insurers ||--o{ policy_layers : underwrites
    policies ||--o{ premium_history : "is priced in"
    policies ||--o{ claims : "has"
    claims ||--o{ claim_payments : "is paid by"
    policies |o--o{ documents : "has"
    claims |o--o{ documents : "has"
    policies ||--o{ policy_analyses : "is analysed in"
    policies ||--o{ alerts : triggers
    policies ||--o{ renewal_tasks : "is renewed through"
```

## Notes

**Money.** Every amount is stored in whole INR rupees as `numeric(18,0)` and shown in crore in the UI (₹1 Cr = ₹1,00,00,000). `policies.currency` records the policy's original currency only.

**Financial year.** 1 April to 31 March, labelled `FY2024-25`. `premium_history.financial_year` is checked by `is_valid_fy()`, and `fy_label(date)` derives the label from a date.

**AI provenance.** `policy_analyses.extracted` must be an object where every key carries its own source clause and page, enforced by `has_value_provenance()`:

```json
{
  "sum_insured": { "value": 2500000000, "source_clause": "Schedule, Item 4: Sum Insured", "page": 2 },
  "deductible":  { "value": 500000,     "source_clause": "Clause 7.1 Excess",            "page": 9 }
}
```

The row-level `source_clause` and `page` hold the main clause the analysis is based on.

**Loss ratio.** `v_loss_ratio_by_year` gives, per financial year:

- `outstanding = greatest(reserve - paid, 0)`, because `claims.reserve` is the total incurred estimate.
- `incurred = paid + outstanding`.
- `loss_ratio = incurred / premium`.

Claims fall in the FY of their date of loss. Premium is summed from `premium_history`. Draft claims are left out.

**Draft claims.** The n8n incident intake workflow saves claims with status `draft` from incident report emails. A draft has no `intimation_date`, `reserve` and `paid` are 0, and the first estimate is in `estimated_loss`. `notification_deadline = date_of_loss + notification_days`; `notification_basis` says where the days came from. `ai_extraction` keeps each AI-extracted value with its verbatim source text from the email (`page` is 1). Drafts are left out of the web app's claim totals and of `db/checks.sql`.

**Access.** Row level security is on for every table:

- `authenticated` users can read everything.
- Only `service_role` (the backend services) can write.
- `anon` has no access.
