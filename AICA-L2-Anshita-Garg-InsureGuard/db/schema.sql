-- =============================================================================
-- InsureGuard: Supabase Postgres schema
--
-- Conventions (see CLAUDE.md):
--   * All data is synthetic and fictional.
--   * Money is stored in whole INR rupees (numeric(18,0)); the UI shows crore.
--   * Financial year runs 1 Apr - 31 Mar and is labelled like 'FY2024-25'.
--   * Every AI-extracted value carries its source clause and page number.
--
-- Access model: authenticated users can read everything; only the service role
-- (backend services: ai-api, mcp-server, n8n) writes. anon has no access.
-- =============================================================================

begin;

-- -----------------------------------------------------------------------------
-- Helper functions
-- -----------------------------------------------------------------------------

-- Financial-year label for a date: 2024-05-10 -> 'FY2024-25', 2025-02-01 -> 'FY2024-25'.
create or replace function public.fy_label(d date)
returns text
language sql
immutable
set search_path = ''
as $$
  select 'FY' || y::text || '-' || lpad(((y + 1) % 100)::text, 2, '0')
  from (
    select extract(year from d)::int
           - case when extract(month from d) < 4 then 1 else 0 end as y
  ) s;
$$;

-- True when t is a well-formed, consistent FY label ('FY2024-25' yes, 'FY2024-26' no).
create or replace function public.is_valid_fy(t text)
returns boolean
language sql
immutable
set search_path = ''
as $$
  select case
    when t ~ '^FY[0-9]{4}-[0-9]{2}$'
      then (substr(t, 3, 4)::int + 1) % 100 = substr(t, 8, 2)::int
    else false
  end;
$$;

-- True when j is an object whose every value looks like
--   {"value": <any>, "source_clause": "<non-empty text>", "page": <integer >= 1>}
create or replace function public.has_value_provenance(j jsonb)
returns boolean
language plpgsql
immutable
set search_path = ''
as $$
declare
  item record;
  p    numeric;
begin
  if j is null or jsonb_typeof(j) <> 'object' then
    return false;
  end if;

  for item in select key, value from jsonb_each(j) loop
    if jsonb_typeof(item.value) <> 'object'
       or not (item.value ? 'value')
       or jsonb_typeof(item.value -> 'source_clause') is distinct from 'string'
       or length(btrim(item.value ->> 'source_clause')) = 0
       or jsonb_typeof(item.value -> 'page') is distinct from 'number' then
      return false;
    end if;

    p := (item.value ->> 'page')::numeric;
    if p < 1 or p <> trunc(p) then
      return false;
    end if;
  end loop;

  return true;
end;
$$;

-- -----------------------------------------------------------------------------
-- Reference tables
-- -----------------------------------------------------------------------------

create table public.insurers (
  id         uuid primary key default gen_random_uuid(),
  name       text not null unique,
  type       text not null check (type in ('public', 'private', 'standalone', 'reinsurer')),
  created_at timestamptz not null default now()
);

create table public.brokers (
  id         uuid primary key default gen_random_uuid(),
  name       text not null unique,
  created_at timestamptz not null default now()
);

create table public.policy_classes (
  id         uuid primary key default gen_random_uuid(),
  name       text not null unique,
  created_at timestamptz not null default now()
);

-- -----------------------------------------------------------------------------
-- Policies
-- -----------------------------------------------------------------------------

create table public.policies (
  id             uuid primary key default gen_random_uuid(),
  policy_no      text not null unique,
  class_id       uuid not null references public.policy_classes (id) on delete restrict,
  broker_id      uuid references public.brokers (id) on delete restrict,
  insured_entity text not null,
  period_start   date not null,
  period_end     date not null,
  currency       char(3) not null default 'INR',
  status         text not null default 'active'
                 check (status in ('draft', 'active', 'expired', 'cancelled', 'renewed')),
  territory      text,
  description    text,
  claim_notification_days integer
                 check (claim_notification_days is null or claim_notification_days between 1 and 365),
  created_at     timestamptz not null default now(),
  constraint policies_period_chk check (period_end > period_start)
);

comment on column public.policies.claim_notification_days is
  'Days the policy wording allows for notifying insurers of a loss, counted from the date of loss. Null if not recorded.';

comment on column public.policies.currency is
  'Original policy currency (ISO 4217). All amounts in InsureGuard are stored in INR rupees regardless.';

create table public.policy_layers (
  id         uuid primary key default gen_random_uuid(),
  policy_id  uuid not null references public.policies (id) on delete cascade,
  insurer_id uuid not null references public.insurers (id) on delete restrict,
  role       text not null check (role in ('lead', 'follower')),
  share_pct  numeric(5, 2) not null check (share_pct > 0 and share_pct <= 100),
  layer_from numeric(18, 0) not null default 0 check (layer_from >= 0),
  layer_to   numeric(18, 0) not null,
  created_at timestamptz not null default now(),
  constraint policy_layers_range_chk check (layer_to > layer_from)
);

comment on column public.policy_layers.layer_from is 'Layer attachment point, INR rupees.';
comment on column public.policy_layers.layer_to   is 'Layer exhaustion point, INR rupees.';

create table public.premium_history (
  id             uuid primary key default gen_random_uuid(),
  policy_id      uuid not null references public.policies (id) on delete cascade,
  financial_year text not null check (public.is_valid_fy(financial_year)),
  premium        numeric(18, 0) not null check (premium >= 0),
  sum_insured    numeric(18, 0) check (sum_insured >= 0),
  deductible     numeric(18, 0) check (deductible >= 0),
  rate_on_line   numeric(9, 6) check (rate_on_line >= 0),
  tax            numeric(18, 0) check (tax >= 0),
  created_at     timestamptz not null default now(),
  constraint premium_history_policy_fy_key unique (policy_id, financial_year)
);

comment on column public.premium_history.premium is 'Net premium excluding tax, INR rupees.';
comment on column public.premium_history.rate_on_line is 'Premium / limit, as a fraction (0.0125 = 1.25%).';

-- -----------------------------------------------------------------------------
-- Claims
-- -----------------------------------------------------------------------------

create table public.claims (
  id              uuid primary key default gen_random_uuid(),
  claim_no        text not null unique,
  policy_id       uuid not null references public.policies (id) on delete restrict,
  date_of_loss    date not null,
  intimation_date date,  -- empty only while status = 'draft' (not yet notified)
  cause_of_loss   text,
  location        text,
  description     text,
  reserve         numeric(18, 0) not null default 0 check (reserve >= 0),
  paid            numeric(18, 0) not null default 0 check (paid >= 0),
  status          text not null default 'intimated'
                  check (status in ('draft', 'intimated', 'under_survey', 'open', 'settled',
                                    'closed', 'repudiated', 'withdrawn')),
  surveyor        text,
  closed_date     date,
  estimated_loss        numeric(18, 0) check (estimated_loss is null or estimated_loss >= 0),
  notification_days     integer check (notification_days is null or notification_days between 1 and 365),
  notification_basis    text,
  notification_deadline date,
  source_ref            text,
  ai_extraction         jsonb check (ai_extraction is null or public.has_value_provenance(ai_extraction)),
  created_at      timestamptz not null default now(),
  constraint claims_intimation_chk check (intimation_date >= date_of_loss),
  constraint claims_intimation_required_chk check (status = 'draft' or intimation_date is not null),
  constraint claims_closed_chk     check (closed_date is null or closed_date >= date_of_loss),
  constraint claims_notification_deadline_chk
    check (notification_deadline is null or notification_deadline >= date_of_loss),
  constraint claims_source_ref_key unique (source_ref)
);

comment on column public.claims.status is
  'draft = made from an incident report and not yet notified to insurers; left out of claim totals.';
comment on column public.claims.estimated_loss is
  'First estimate of the loss from the incident report, INR rupees. Not a reserve: reserve stays 0 until the claim is opened.';
comment on column public.claims.notification_days is 'Days allowed to notify insurers, used for notification_deadline.';
comment on column public.claims.notification_basis is
  'Where notification_days came from: policy register, AI analysis (verified or unverified), or a default.';
comment on column public.claims.notification_deadline is 'Last day to notify insurers: date_of_loss + notification_days.';
comment on column public.claims.source_ref is 'Message-ID of the incident email the draft was made from (one draft per email).';
comment on column public.claims.ai_extraction is
  'AI-extracted incident facts. Each key maps to {"value": ..., "source_clause": "<verbatim email text>", "page": 1}.';

comment on column public.claims.reserve is
  'Total incurred estimate (including amounts already paid), INR rupees. Outstanding = greatest(reserve - paid, 0).';
comment on column public.claims.paid is
  'Total paid to date, INR rupees. Kept in sync with claim_payments by the API layer.';

create table public.claim_payments (
  id           uuid primary key default gen_random_uuid(),
  claim_id     uuid not null references public.claims (id) on delete cascade,
  payment_date date not null,
  amount       numeric(18, 0) not null check (amount > 0),
  type         text not null check (type in ('interim', 'final', 'fee', 'recovery')),
  created_at   timestamptz not null default now()
);

-- -----------------------------------------------------------------------------
-- Documents and AI analyses
-- -----------------------------------------------------------------------------

create table public.documents (
  id           uuid primary key default gen_random_uuid(),
  policy_id    uuid references public.policies (id) on delete cascade,
  claim_id     uuid references public.claims (id) on delete cascade,
  name         text not null,
  storage_path text not null,
  doc_type     text,
  created_at   timestamptz not null default now(),
  constraint documents_parent_chk check (policy_id is not null or claim_id is not null)
);

comment on column public.documents.storage_path is 'Path within Supabase Storage.';

create table public.policy_analyses (
  id            uuid primary key default gen_random_uuid(),
  policy_id     uuid not null references public.policies (id) on delete cascade,
  extracted     jsonb not null check (public.has_value_provenance(extracted)),
  source_clause text not null check (length(btrim(source_clause)) > 0),
  page          integer not null check (page >= 1),
  risk_rating   text check (risk_rating in ('low', 'medium', 'high', 'critical')),
  verified      boolean not null default false,
  verified_by   text check (verified_by is null or length(btrim(verified_by)) between 2 and 100),
  verified_at   timestamptz,
  created_at    timestamptz not null default now(),
  constraint policy_analyses_verified_chk
    check ((verified and verified_by is not null and verified_at is not null)
           or (not verified and verified_by is null and verified_at is null))
);

comment on column public.policy_analyses.extracted is
  'AI-extracted fields. Each key maps to {"value": ..., "source_clause": "...", "page": n}.';
comment on column public.policy_analyses.source_clause is 'Primary clause the analysis is based on.';
comment on column public.policy_analyses.page is 'Page number of the primary clause.';
comment on column public.policy_analyses.verified_by is 'Name of the reviewer who checked the AI output against the wording.';
comment on column public.policy_analyses.verified_at is 'When the reviewer marked the analysis verified.';

-- -----------------------------------------------------------------------------
-- Alerts
-- -----------------------------------------------------------------------------

create table public.alerts (
  id         uuid primary key default gen_random_uuid(),
  policy_id  uuid not null references public.policies (id) on delete cascade,
  alert_type text not null,
  due_date   date not null,
  sent_at    timestamptz,
  channel    text,
  created_at timestamptz not null default now()
);

comment on column public.alerts.sent_at is 'Null while the alert is pending.';

-- -----------------------------------------------------------------------------
-- Renewal checklist
-- -----------------------------------------------------------------------------

-- One row per checklist step for one renewal of a policy. term_end is the
-- expiry date being renewed, so each year's renewal gets a fresh checklist.
-- Rows are created when a step is first ticked or annotated; a missing row
-- means "not started".
create table public.renewal_tasks (
  id         uuid primary key default gen_random_uuid(),
  policy_id  uuid not null references public.policies (id) on delete cascade,
  term_end   date not null,
  step       text not null check (step in ('info_to_broker', 'quotes_received', 'terms_finalised',
                                           'approval', 'cover_note', 'premium_paid')),
  done       boolean not null default false,
  done_at    timestamptz,
  note       text check (note is null or length(note) <= 500),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint renewal_tasks_policy_term_step_key unique (policy_id, term_end, step),
  constraint renewal_tasks_done_chk check (done = (done_at is not null))
);

comment on column public.renewal_tasks.term_end is 'Expiry date (policies.period_end) of the term being renewed.';
comment on column public.renewal_tasks.done_at  is 'When the step was marked done; null while open.';

-- -----------------------------------------------------------------------------
-- Indexes
-- -----------------------------------------------------------------------------

create index policies_class_id_idx          on public.policies (class_id);
create index policies_broker_id_idx         on public.policies (broker_id);
create index policies_period_end_idx        on public.policies (period_end);
create index policies_status_idx            on public.policies (status);

create index policy_layers_policy_id_idx    on public.policy_layers (policy_id);
create index policy_layers_insurer_id_idx   on public.policy_layers (insurer_id);
create unique index policy_layers_one_lead_idx
  on public.policy_layers (policy_id, layer_from, layer_to)
  where role = 'lead';

create index premium_history_fy_idx         on public.premium_history (financial_year);

create index claims_policy_id_idx           on public.claims (policy_id);
create index claims_status_idx              on public.claims (status);
create index claims_notification_deadline_idx
  on public.claims (notification_deadline) where status = 'draft';
create index claims_date_of_loss_idx        on public.claims (date_of_loss);

create index claim_payments_claim_id_idx    on public.claim_payments (claim_id);

create index documents_policy_id_idx        on public.documents (policy_id);
create index documents_claim_id_idx         on public.documents (claim_id);

create index policy_analyses_policy_id_idx  on public.policy_analyses (policy_id);
create index policy_analyses_extracted_idx  on public.policy_analyses using gin (extracted);

create index alerts_policy_id_idx           on public.alerts (policy_id);
create index alerts_pending_due_idx         on public.alerts (due_date) where sent_at is null;

create index renewal_tasks_term_end_idx     on public.renewal_tasks (term_end);

-- -----------------------------------------------------------------------------
-- Row level security: authenticated read, service role write, anon nothing.
-- (service_role bypasses RLS in Supabase; its policy documents intent.)
-- -----------------------------------------------------------------------------

do $$
declare
  t text;
begin
  foreach t in array array[
    'insurers', 'brokers', 'policy_classes', 'policies', 'policy_layers',
    'premium_history', 'claims', 'claim_payments', 'documents',
    'policy_analyses', 'alerts', 'renewal_tasks'
  ] loop
    execute format('alter table public.%I enable row level security', t);
    execute format(
      'create policy %I on public.%I for select to authenticated using (true)',
      t || ': authenticated read', t);
    execute format(
      'create policy %I on public.%I for all to service_role using (true) with check (true)',
      t || ': service role write', t);
    execute format('grant select on public.%I to authenticated', t);
    execute format('grant all on public.%I to service_role', t);
  end loop;
end;
$$;

-- -----------------------------------------------------------------------------
-- Views
-- -----------------------------------------------------------------------------

-- Loss ratio by financial year: (paid + outstanding) / premium.
-- Claims are attributed to the FY of their date of loss. Uses claims.paid.
-- Draft claims (not yet notified to insurers) are left out.
create view public.v_loss_ratio_by_year
with (security_invoker = true)
as
with prem as (
  select financial_year, sum(premium) as premium
  from public.premium_history
  group by financial_year
),
clm as (
  select public.fy_label(date_of_loss)       as financial_year,
         count(*)                            as claim_count,
         sum(paid)                           as paid,
         sum(greatest(reserve - paid, 0))    as outstanding
  from public.claims
  where status <> 'draft'  -- drafts are not yet claims
  group by public.fy_label(date_of_loss)
)
select
  coalesce(p.financial_year, c.financial_year)               as financial_year,
  coalesce(p.premium, 0)                                     as premium,
  coalesce(c.claim_count, 0)                                 as claim_count,
  coalesce(c.paid, 0)                                        as paid,
  coalesce(c.outstanding, 0)                                 as outstanding,
  coalesce(c.paid, 0) + coalesce(c.outstanding, 0)           as incurred,
  round((coalesce(c.paid, 0) + coalesce(c.outstanding, 0))
        / nullif(p.premium, 0), 4)                           as loss_ratio
from prem p
full outer join clm c on c.financial_year = p.financial_year
order by 1;

grant select on public.v_loss_ratio_by_year to authenticated;
grant select on public.v_loss_ratio_by_year to service_role;

commit;
