-- =============================================================================
-- Migration 001: renewal checklist (renewal_tasks)
--
-- For a database created from an earlier db/schema.sql. A fresh install gets
-- the same table from schema.sql and does not need this file.
-- Safe to run more than once.
--
-- Run it in the Supabase SQL Editor: paste the whole file and click Run.
-- =============================================================================

begin;

create table if not exists public.renewal_tasks (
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

create index if not exists renewal_tasks_term_end_idx on public.renewal_tasks (term_end);

-- Same access model as every other table: authenticated read, service role write.
alter table public.renewal_tasks enable row level security;

drop policy if exists "renewal_tasks: authenticated read" on public.renewal_tasks;
create policy "renewal_tasks: authenticated read" on public.renewal_tasks
  for select to authenticated using (true);

drop policy if exists "renewal_tasks: service role write" on public.renewal_tasks;
create policy "renewal_tasks: service role write" on public.renewal_tasks
  for all to service_role using (true) with check (true);

grant select on public.renewal_tasks to authenticated;
grant all on public.renewal_tasks to service_role;

-- Make the new table visible to the API straight away.
notify pgrst, 'reload schema';

commit;
