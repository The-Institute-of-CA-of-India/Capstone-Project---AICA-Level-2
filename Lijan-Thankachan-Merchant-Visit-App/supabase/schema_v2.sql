-- =====================================================================
--  Merch Visits v2: visit planner, packs of 20, expiry, price, order
--  requests, store review, finance (viewer) role.
--  Run AFTER schema.sql (new installs) or on its own if v1 is already live.
--  Safe to run more than once.
-- =====================================================================

-- ---------- Finance / viewer role ----------------------------------
alter type user_role add value if not exists 'viewer';

-- Director or finance viewer may READ everything
create or replace function public.can_view_all()
returns boolean language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.profiles
                 where id = auth.uid() and active and role::text in ('director','viewer'));
$$;

-- ---------- Products: packs -----------------------------------------
alter table public.products add column if not exists pack_size int not null default 20;   -- bottles per pack
alter table public.products add column if not exists sku_code  text;

-- ---------- Stock check: packs, expiry, price, order ----------------
alter table public.stock_checks add column if not exists shelf_packs    int;            -- packs on shelf
alter table public.stock_checks add column if not exists store_packs    int;            -- packs in backstore
alter table public.stock_checks add column if not exists order_packs    int;            -- packs the store wants to order
alter table public.stock_checks add column if not exists nearest_expiry date;           -- earliest expiry seen
alter table public.stock_checks add column if not exists shelf_price    numeric(8,3);   -- KD per pack

-- ---------- Visit: review fields ------------------------------------
alter table public.visits add column if not exists plan_id           uuid;
alter table public.visits add column if not exists shelf_rating      smallint check (shelf_rating between 1 and 5);
alter table public.visits add column if not exists promo_display     boolean;
alter table public.visits add column if not exists competitor_notes  text;
alter table public.visits add column if not exists manager_feedback  text;
alter table public.visits add column if not exists director_comment  text;
alter table public.visits add column if not exists reviewed_by       uuid references public.profiles(id);
alter table public.visits add column if not exists reviewed_at       timestamptz;

-- ---------- Visit plan (daily schedule) ------------------------------
create table if not exists public.visit_plans (
  id           uuid primary key default gen_random_uuid(),
  plan_date    date not null,
  salesman_id  uuid not null references public.profiles(id) on delete cascade,
  branch_id    uuid not null references public.branches(id) on delete cascade,
  seq          int  not null default 0,          -- visiting order for the day
  note         text,                             -- instruction from director ("check new display")
  created_by   uuid references public.profiles(id) default auth.uid(),
  created_at   timestamptz not null default now(),
  unique (plan_date, salesman_id, branch_id)
);
create index if not exists visit_plans_day_idx on public.visit_plans (plan_date, salesman_id);

-- Weekly routine: "Ahmed visits these branches every Sunday"
create table if not exists public.plan_templates (
  id           uuid primary key default gen_random_uuid(),
  salesman_id  uuid not null references public.profiles(id) on delete cascade,
  weekday      smallint not null check (weekday between 0 and 6),   -- 0 = Sunday
  branch_id    uuid not null references public.branches(id) on delete cascade,
  seq          int not null default 0,
  unique (salesman_id, weekday, branch_id)
);

-- Fill daily plans from the weekly routine for a date range (keeps manual edits)
create or replace function public.generate_plans(p_from date, p_to date)
returns int language plpgsql security definer set search_path = public as $$
declare n int;
begin
  if not public.is_director() then raise exception 'not allowed'; end if;
  insert into public.visit_plans (plan_date, salesman_id, branch_id, seq, created_by)
  select d::date, t.salesman_id, t.branch_id, t.seq, auth.uid()
  from generate_series(p_from, p_to, interval '1 day') d
  join public.plan_templates t on t.weekday = extract(dow from d)::int
  join public.profiles p on p.id = t.salesman_id and p.active
  on conflict (plan_date, salesman_id, branch_id) do nothing;
  get diagnostics n = row_count;
  return n;
end $$;

-- ---------- Row Level Security (v2) ----------------------------------
alter table public.visit_plans    enable row level security;
alter table public.plan_templates enable row level security;

drop policy if exists "plans: read" on public.visit_plans;
create policy "plans: read" on public.visit_plans
  for select using (salesman_id = auth.uid() or public.can_view_all());
drop policy if exists "plans: director write" on public.visit_plans;
create policy "plans: director write" on public.visit_plans
  for all using (public.is_director()) with check (public.is_director());

drop policy if exists "templates: read" on public.plan_templates;
create policy "templates: read" on public.plan_templates
  for select using (salesman_id = auth.uid() or public.can_view_all());
drop policy if exists "templates: director write" on public.plan_templates;
create policy "templates: director write" on public.plan_templates
  for all using (public.is_director()) with check (public.is_director());

-- Finance viewer gets read access everywhere the director has it
drop policy if exists "profiles: self or director read" on public.profiles;
create policy "profiles: self or director read" on public.profiles
  for select using (id = auth.uid() or public.can_view_all());

drop policy if exists "visits: read" on public.visits;
create policy "visits: read" on public.visits
  for select using (salesman_id = auth.uid() or public.can_view_all());
-- Director writes the review on any visit
drop policy if exists "visits: director review" on public.visits;
create policy "visits: director review" on public.visits
  for update using (public.is_director()) with check (public.is_director());

drop policy if exists "stock: read" on public.stock_checks;
create policy "stock: read" on public.stock_checks for select using (
  exists (select 1 from public.visits v where v.id = visit_id and (v.salesman_id = auth.uid() or public.can_view_all())));

drop policy if exists "photos: read" on public.visit_photos;
create policy "photos: read" on public.visit_photos for select using (
  exists (select 1 from public.visits v where v.id = visit_id and (v.salesman_id = auth.uid() or public.can_view_all())));

drop policy if exists "alerts: director" on public.alerts;
drop policy if exists "alerts: read" on public.alerts;
create policy "alerts: read" on public.alerts for select using (public.can_view_all());
drop policy if exists "alerts: director write" on public.alerts;
create policy "alerts: director write" on public.alerts for all using (public.is_director()) with check (public.is_director());

drop policy if exists "photos bucket: read own or director" on storage.objects;
create policy "photos bucket: read own or director" on storage.objects
  for select to authenticated
  using (bucket_id = 'visit-photos' and ((storage.foldername(name))[1] = auth.uid()::text or public.can_view_all()));

do $$ begin
  alter publication supabase_realtime add table public.visit_plans;
exception when others then null; end $$;
