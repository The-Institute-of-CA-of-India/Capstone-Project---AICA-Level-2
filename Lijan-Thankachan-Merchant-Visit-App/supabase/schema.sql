-- =====================================================================
--  Merchandiser Visit App — Supabase schema
--  Run once in Supabase → SQL Editor → New query → paste → Run
-- =====================================================================

create extension if not exists "pgcrypto";

-- ---------- Roles & profiles ----------------------------------------
do $$ begin
  create type user_role as enum ('salesman', 'director');
exception when duplicate_object then null; end $$;

create table if not exists public.profiles (
  id          uuid primary key references auth.users(id) on delete cascade,
  full_name   text not null default '',
  phone       text,
  role        user_role not null default 'salesman',
  active      boolean not null default true,
  created_at  timestamptz not null default now()
);

-- Auto-create a profile when a user is created in Supabase Auth
create or replace function public.handle_new_user()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, full_name, role)
  values (
    new.id,
    coalesce(new.raw_user_meta_data->>'full_name', split_part(new.email, '@', 1)),
    'salesman'  -- never trust a role sent from the client; promote directors with SQL (see seed.sql)
  )
  on conflict (id) do nothing;
  return new;
end $$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

create or replace function public.is_director()
returns boolean language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.profiles where id = auth.uid() and role = 'director' and active);
$$;

-- ---------- Master data ---------------------------------------------
create table if not exists public.chains (
  id          uuid primary key default gen_random_uuid(),
  name        text not null unique,
  name_ar     text,
  color       text not null default '#0f766e',
  sort_order  int  not null default 0
);

create table if not exists public.branches (
  id          uuid primary key default gen_random_uuid(),
  chain_id    uuid not null references public.chains(id) on delete cascade,
  name        text not null,
  name_ar     text,
  area        text,
  lat         double precision,
  lng         double precision,
  radius_m    int not null default 200,          -- GPS check-in radius
  pinned_by   uuid references public.profiles(id),
  pinned_at   timestamptz,
  active      boolean not null default true,
  created_at  timestamptz not null default now(),
  unique (chain_id, name)
);

create table if not exists public.products (
  id          uuid primary key default gen_random_uuid(),
  name        text not null,
  name_ar     text,
  size_ml     int  not null,                      -- 200, 330 …
  sort_order  int  not null default 0,
  active      boolean not null default true
);

-- ---------- Transactions --------------------------------------------
create table if not exists public.visits (
  id               uuid primary key,              -- generated on the phone (offline-safe, idempotent)
  salesman_id      uuid not null references public.profiles(id) default auth.uid(),
  branch_id        uuid not null references public.branches(id),
  visit_date       date not null,                 -- Kuwait local date
  checkin_at       timestamptz not null,
  checkout_at      timestamptz,
  checkin_lat      double precision,
  checkin_lng      double precision,
  checkin_accuracy_m double precision,
  distance_m       double precision,              -- distance to branch pin at check-in
  location_status  text not null default 'verified'
                   check (location_status in ('verified','first_pin','unverified')),
  notes            text,
  status           text not null default 'completed' check (status in ('in_progress','completed')),
  submitted_at     timestamptz not null default now(),
  synced_offline   boolean not null default false
);
create index if not exists visits_date_idx     on public.visits (visit_date desc);
create index if not exists visits_salesman_idx on public.visits (salesman_id, visit_date desc);
create index if not exists visits_branch_idx   on public.visits (branch_id, visit_date desc);

create table if not exists public.stock_checks (
  id          uuid primary key default gen_random_uuid(),
  visit_id    uuid not null references public.visits(id) on delete cascade,
  product_id  uuid not null references public.products(id),
  status      text not null check (status in ('available','low','out_of_stock')),
  facings     int,
  note        text,
  unique (visit_id, product_id)
);

create table if not exists public.visit_photos (
  id           uuid primary key,
  visit_id     uuid not null references public.visits(id) on delete cascade,
  storage_path text not null,
  kind         text not null default 'shelf' check (kind in ('shelf','display','price','other')),
  taken_at     timestamptz not null,
  lat          double precision,
  lng          double precision,
  accuracy_m   double precision
);
create index if not exists visit_photos_visit_idx on public.visit_photos (visit_id);

create table if not exists public.alerts (
  id          uuid primary key default gen_random_uuid(),
  visit_id    uuid not null references public.visits(id) on delete cascade,
  branch_id   uuid not null references public.branches(id),
  product_id  uuid not null references public.products(id),
  kind        text not null default 'out_of_stock',
  created_at  timestamptz not null default now(),
  resolved_at timestamptz,
  unique (visit_id, product_id)
);

-- Out-of-stock → alert (fires instantly; dashboard listens in realtime)
create or replace function public.raise_oos_alert()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  if new.status = 'out_of_stock' then
    insert into public.alerts (visit_id, branch_id, product_id)
    select new.visit_id, v.branch_id, new.product_id from public.visits v where v.id = new.visit_id
    on conflict (visit_id, product_id) do nothing;
  end if;
  return new;
end $$;

drop trigger if exists stock_checks_oos on public.stock_checks;
create trigger stock_checks_oos
  after insert or update on public.stock_checks
  for each row execute function public.raise_oos_alert();

-- First visit to a branch with no GPS pin sets the pin (director can correct later)
create or replace function public.pin_branch_if_empty(p_branch uuid, p_lat double precision, p_lng double precision)
returns boolean language plpgsql security definer set search_path = public as $$
declare updated int;
begin
  update public.branches
     set lat = p_lat, lng = p_lng, pinned_by = auth.uid(), pinned_at = now()
   where id = p_branch and lat is null and lng is null;
  get diagnostics updated = row_count;
  return updated > 0;
end $$;

-- ---------- Row Level Security --------------------------------------
alter table public.profiles     enable row level security;
alter table public.chains       enable row level security;
alter table public.branches     enable row level security;
alter table public.products     enable row level security;
alter table public.visits       enable row level security;
alter table public.stock_checks enable row level security;
alter table public.visit_photos enable row level security;
alter table public.alerts       enable row level security;

-- profiles
drop policy if exists "profiles: self or director read" on public.profiles;
create policy "profiles: self or director read" on public.profiles
  for select using (id = auth.uid() or public.is_director());
drop policy if exists "profiles: director write" on public.profiles;
create policy "profiles: director write" on public.profiles
  for update using (public.is_director());

-- master data: everyone signed-in reads, director writes
do $$ declare t text; begin
  foreach t in array array['chains','branches','products'] loop
    execute format('drop policy if exists "%1$s: read" on public.%1$s', t);
    execute format('create policy "%1$s: read" on public.%1$s for select using (auth.role() = ''authenticated'')', t);
    execute format('drop policy if exists "%1$s: director write" on public.%1$s', t);
    execute format('create policy "%1$s: director write" on public.%1$s for all using (public.is_director()) with check (public.is_director())', t);
  end loop;
end $$;

-- visits: salesman sees/creates own, director sees all
drop policy if exists "visits: read" on public.visits;
create policy "visits: read" on public.visits
  for select using (salesman_id = auth.uid() or public.is_director());
drop policy if exists "visits: insert own" on public.visits;
create policy "visits: insert own" on public.visits
  for insert with check (salesman_id = auth.uid());
drop policy if exists "visits: update own same day" on public.visits;
create policy "visits: update own same day" on public.visits
  for update using (salesman_id = auth.uid() and submitted_at > now() - interval '24 hours');
drop policy if exists "visits: director delete" on public.visits;
create policy "visits: director delete" on public.visits
  for delete using (public.is_director());

-- child tables follow their visit
drop policy if exists "stock: read" on public.stock_checks;
create policy "stock: read" on public.stock_checks for select using (
  exists (select 1 from public.visits v where v.id = visit_id and (v.salesman_id = auth.uid() or public.is_director())));
drop policy if exists "stock: write own" on public.stock_checks;
create policy "stock: write own" on public.stock_checks for all using (
  exists (select 1 from public.visits v where v.id = visit_id and v.salesman_id = auth.uid()))
  with check (exists (select 1 from public.visits v where v.id = visit_id and v.salesman_id = auth.uid()));

drop policy if exists "photos: read" on public.visit_photos;
create policy "photos: read" on public.visit_photos for select using (
  exists (select 1 from public.visits v where v.id = visit_id and (v.salesman_id = auth.uid() or public.is_director())));
drop policy if exists "photos: write own" on public.visit_photos;
create policy "photos: write own" on public.visit_photos for all using (
  exists (select 1 from public.visits v where v.id = visit_id and v.salesman_id = auth.uid()))
  with check (exists (select 1 from public.visits v where v.id = visit_id and v.salesman_id = auth.uid()));

drop policy if exists "alerts: director" on public.alerts;
create policy "alerts: director" on public.alerts for all using (public.is_director()) with check (public.is_director());

-- ---------- Photo storage (private bucket) --------------------------
insert into storage.buckets (id, name, public)
values ('visit-photos', 'visit-photos', false)
on conflict (id) do nothing;

-- path format: <salesman_id>/<visit_id>/<photo_id>.jpg
drop policy if exists "photos bucket: salesman upload own folder" on storage.objects;
create policy "photos bucket: salesman upload own folder" on storage.objects
  for insert to authenticated
  with check (bucket_id = 'visit-photos' and (storage.foldername(name))[1] = auth.uid()::text);
drop policy if exists "photos bucket: salesman update own folder" on storage.objects;
create policy "photos bucket: salesman update own folder" on storage.objects
  for update to authenticated
  using (bucket_id = 'visit-photos' and (storage.foldername(name))[1] = auth.uid()::text);
drop policy if exists "photos bucket: read own or director" on storage.objects;
create policy "photos bucket: read own or director" on storage.objects
  for select to authenticated
  using (bucket_id = 'visit-photos' and ((storage.foldername(name))[1] = auth.uid()::text or public.is_director()));

-- ---------- Realtime for the live dashboard -------------------------
do $$ begin
  alter publication supabase_realtime add table public.visits;
exception when others then null; end $$;
do $$ begin
  alter publication supabase_realtime add table public.alerts;
exception when others then null; end $$;
