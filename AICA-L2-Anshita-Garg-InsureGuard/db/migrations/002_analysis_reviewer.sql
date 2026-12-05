-- =============================================================================
-- Migration 002: reviewer sign-off on AI analyses (policy_analyses)
--
-- Adds who verified an analysis and when. Rows already marked verified get a
-- placeholder reviewer so they satisfy the new check. A fresh install gets these columns from
-- db/schema.sql and does not need this file. Safe to run more than once.
--
-- Run it in the Supabase SQL Editor: paste the whole file and click Run.
-- =============================================================================

begin;

alter table public.policy_analyses
  add column if not exists verified_by text,
  add column if not exists verified_at timestamptz;

-- Rows already marked verified before reviewers were recorded (the seed data
-- has some) get a placeholder reviewer, so they meet the new check.
update public.policy_analyses
   set verified_by = 'Risk cell (before reviewer tracking)',
       verified_at = created_at
 where verified and verified_by is null;

update public.policy_analyses
   set verified_at = null
 where not verified and verified_at is not null;

alter table public.policy_analyses drop constraint if exists policy_analyses_verified_by_check;
alter table public.policy_analyses
  add constraint policy_analyses_verified_by_check
  check (verified_by is null or length(btrim(verified_by)) between 2 and 100);

alter table public.policy_analyses drop constraint if exists policy_analyses_verified_chk;
alter table public.policy_analyses
  add constraint policy_analyses_verified_chk
  check ((verified and verified_by is not null and verified_at is not null)
         or (not verified and verified_by is null and verified_at is null));

comment on column public.policy_analyses.verified_by is 'Name of the reviewer who checked the AI output against the wording.';
comment on column public.policy_analyses.verified_at is 'When the reviewer marked the analysis verified.';

-- Make the new columns visible to the API straight away.
notify pgrst, 'reload schema';

commit;
