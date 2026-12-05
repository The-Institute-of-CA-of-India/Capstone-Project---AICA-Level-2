-- =============================================================================
-- Migration 003: draft claims from incident report emails
--
-- The n8n "incident intake" workflow (n8n/incident-intake.workflow.json) reads
-- an incident email, extracts the facts with the AI API and saves a claim with
-- status 'draft'. A draft is not yet notified to insurers, so:
--   * status 'draft' is allowed, and intimation_date may be empty for a draft;
--   * the notification deadline, the days it is based on and where those days
--     came from are stored on the claim;
--   * the AI-extracted values are kept with their source text (ai_extraction);
--   * source_ref (the email Message-ID) stops one email creating two drafts.
-- Policies get claim_notification_days, the days the wording allows to notify
-- a loss. Drafts are left out of the loss ratio view.
--
-- A fresh install gets all of this from db/schema.sql and does not need this
-- file. Safe to run more than once.
-- Run it in the Supabase SQL Editor: paste the whole file and click Run.
-- =============================================================================

begin;

-- Policies: notification period ----------------------------------------------

alter table public.policies
  add column if not exists claim_notification_days integer;

alter table public.policies drop constraint if exists policies_claim_notification_days_check;
alter table public.policies
  add constraint policies_claim_notification_days_check
  check (claim_notification_days is null or claim_notification_days between 1 and 365);

comment on column public.policies.claim_notification_days is
  'Days the policy wording allows for notifying insurers of a loss, counted from the date of loss. Null if not recorded.';

-- Synthetic seed data only: fill the notification period for the seeded
-- policies (the same values db/seed.py now writes). Rows already set are kept.
update public.policies p
   set claim_notification_days = v.days
  from (values ('OFF', 30), ('MC', 7), ('MH', 14), ('CGL', 30), ('TER', 7), ('EAR', 14),
               ('DO', 30), ('CY', 3), ('GH', 30), ('MOT', 7), ('MON', 7), ('FID', 30)) as v(code, days)
 where p.claim_notification_days is null
   and split_part(p.policy_no, '/', 2) = v.code
   and p.policy_no like 'IG/%';

-- Claims: draft status and intimation date -------------------------------------

alter table public.claims drop constraint if exists claims_status_check;
alter table public.claims
  add constraint claims_status_check
  check (status in ('draft', 'intimated', 'under_survey', 'open', 'settled',
                    'closed', 'repudiated', 'withdrawn'));

alter table public.claims alter column intimation_date drop not null;
alter table public.claims drop constraint if exists claims_intimation_required_chk;
alter table public.claims
  add constraint claims_intimation_required_chk
  check (status = 'draft' or intimation_date is not null);

-- Claims: deadline, estimate, source email, AI values ------------------------

alter table public.claims
  add column if not exists estimated_loss        numeric(18, 0),
  add column if not exists notification_days     integer,
  add column if not exists notification_basis    text,
  add column if not exists notification_deadline date,
  add column if not exists source_ref            text,
  add column if not exists ai_extraction         jsonb;

alter table public.claims drop constraint if exists claims_estimated_loss_check;
alter table public.claims
  add constraint claims_estimated_loss_check check (estimated_loss is null or estimated_loss >= 0);

alter table public.claims drop constraint if exists claims_notification_days_check;
alter table public.claims
  add constraint claims_notification_days_check
  check (notification_days is null or notification_days between 1 and 365);

alter table public.claims drop constraint if exists claims_notification_deadline_chk;
alter table public.claims
  add constraint claims_notification_deadline_chk
  check (notification_deadline is null or notification_deadline >= date_of_loss);

alter table public.claims drop constraint if exists claims_ai_extraction_check;
alter table public.claims
  add constraint claims_ai_extraction_check
  check (ai_extraction is null or public.has_value_provenance(ai_extraction));

alter table public.claims drop constraint if exists claims_source_ref_key;
alter table public.claims add constraint claims_source_ref_key unique (source_ref);

comment on column public.claims.estimated_loss is
  'First estimate of the loss from the incident report, INR rupees. Not a reserve: reserve stays 0 until the claim is opened.';
comment on column public.claims.notification_days is 'Days allowed to notify insurers, used for notification_deadline.';
comment on column public.claims.notification_basis is
  'Where notification_days came from: policy register, AI analysis (verified or unverified), or a default.';
comment on column public.claims.notification_deadline is 'Last day to notify insurers: date_of_loss + notification_days.';
comment on column public.claims.source_ref is 'Message-ID of the incident email the draft was made from (one draft per email).';
comment on column public.claims.ai_extraction is
  'AI-extracted incident facts. Each key maps to {"value": ..., "source_clause": "<verbatim email text>", "page": 1}.';

create index if not exists claims_notification_deadline_idx
  on public.claims (notification_deadline) where status = 'draft';

-- Loss ratio view: drafts are not claims yet -----------------------------------

create or replace view public.v_loss_ratio_by_year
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
  where status <> 'draft'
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

notify pgrst, 'reload schema';

commit;
