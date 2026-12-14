-- CA Compliance Desk: tables.
-- "Overdue" is never stored: it is derived from due_date and status.

create type public.user_role as enum ('owner', 'staff');
create type public.compliance_frequency as enum ('monthly', 'quarterly', 'annual', 'per_client');
create type public.filing_status as enum ('pending', 'filed', 'not_applicable');
create type public.reminder_kind as enum ('compliance', 'payment');
create type public.reminder_status as enum ('queued', 'sent', 'cancelled');
create type public.bill_kind as enum ('opening', 'fee', 'other');

create table public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  full_name text not null default '',
  email text not null default '',
  role public.user_role not null default 'staff',
  -- New accounts have no access until the owner (server side) activates them.
  active boolean not null default false,
  created_at timestamptz not null default now()
);

create table public.client_types (
  id uuid primary key default gen_random_uuid(),
  name text not null unique,
  created_at timestamptz not null default now()
);

create table public.compliance_types (
  id uuid primary key default gen_random_uuid(),
  code text not null unique,
  name text not null,
  frequency public.compliance_frequency not null default 'monthly',
  due_day smallint check (due_day between 1 and 31),
  -- Months between the end of the period and the due month.
  due_month_offset smallint not null default 1 check (due_month_offset between 0 and 12),
  active boolean not null default true,
  sort_order smallint not null default 0,
  check (frequency = 'per_client' or due_day is not null)
);

-- Month-specific rules, e.g. a period whose due day differs from the usual one.
create table public.compliance_due_exceptions (
  compliance_id uuid not null references public.compliance_types (id) on delete cascade,
  period_month smallint not null check (period_month between 1 and 12),
  due_day smallint not null check (due_day between 1 and 31),
  due_month_offset smallint not null default 1 check (due_month_offset between 0 and 12),
  primary key (compliance_id, period_month)
);

create table public.type_compliances (
  type_id uuid not null references public.client_types (id) on delete cascade,
  compliance_id uuid not null references public.compliance_types (id) on delete cascade,
  primary key (type_id, compliance_id)
);

create table public.clients (
  id uuid primary key default gen_random_uuid(),
  firm_name text not null check (length(trim(firm_name)) > 0),
  proprietor_name text not null default '',
  type_id uuid references public.client_types (id) on delete restrict,
  mobile text check (mobile ~ '^91[6-9][0-9]{9}$'),
  email text,
  gstin text,
  pan text,
  gst_scheme text,
  active boolean not null default true,
  enrol_month date check (extract(day from enrol_month) = 1),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index clients_firm_name_idx on public.clients (lower(firm_name));

-- Per-client additions, removals and own due dates (e.g. ROC).
create table public.client_compliances (
  client_id uuid not null references public.clients (id) on delete cascade,
  compliance_id uuid not null references public.compliance_types (id) on delete cascade,
  applies boolean not null default true,
  due_day smallint check (due_day between 1 and 31),
  due_month smallint check (due_month between 1 and 12),
  primary key (client_id, compliance_id)
);

create table public.client_notes (
  id uuid primary key default gen_random_uuid(),
  client_id uuid not null references public.clients (id) on delete cascade,
  body text not null,
  link text,
  created_by uuid default auth.uid() references public.profiles (id) on delete set null,
  created_at timestamptz not null default now()
);

create table public.filings (
  id uuid primary key default gen_random_uuid(),
  client_id uuid not null references public.clients (id) on delete cascade,
  compliance_id uuid not null references public.compliance_types (id) on delete restrict,
  period_start date not null check (extract(day from period_start) = 1),
  rule_due_date date not null,
  due_date date not null,
  status public.filing_status not null default 'pending',
  filed_on date,
  filed_at timestamptz,
  filed_by uuid references public.profiles (id),
  ack_no text,
  override_reason text,
  created_at timestamptz not null default now(),
  unique (client_id, compliance_id, period_start),
  unique (id, client_id)
);
create index filings_pending_due_idx on public.filings (due_date) where status = 'pending';

-- A deadline extension for every client; also applied to filings generated later.
create table public.due_overrides (
  compliance_id uuid not null references public.compliance_types (id) on delete cascade,
  period_start date not null check (extract(day from period_start) = 1),
  due_date date not null,
  reason text not null,
  created_by uuid default auth.uid() references public.profiles (id) on delete set null,
  created_at timestamptz not null default now(),
  primary key (compliance_id, period_start)
);

-- Shown next to due dates. Dates are never shifted automatically.
create table public.holidays (
  holiday_date date primary key,
  name text not null
);

create table public.templates (
  id uuid primary key default gen_random_uuid(),
  key text not null unique,
  kind public.reminder_kind not null,
  name text not null,
  body text not null,
  updated_at timestamptz not null default now()
);

create table public.reminders (
  id uuid primary key default gen_random_uuid(),
  client_id uuid not null references public.clients (id) on delete cascade,
  filing_id uuid,
  kind public.reminder_kind not null,
  message text not null,
  phone text not null check (phone ~ '^91[6-9][0-9]{9}$'),
  channel text not null default 'wa_link',
  status public.reminder_status not null default 'queued',
  queued_by uuid references public.profiles (id),
  queued_at timestamptz not null default now(),
  sent_by uuid references public.profiles (id),
  sent_at timestamptz,
  foreign key (filing_id, client_id) references public.filings (id, client_id) on delete cascade,
  check ((kind = 'compliance') = (filing_id is not null))
);
create unique index reminders_one_queued_per_filing on public.reminders (filing_id) where status = 'queued';

create table public.client_billing (
  client_id uuid primary key references public.clients (id) on delete cascade,
  monthly_fee numeric(12, 2) not null default 0 check (monthly_fee >= 0),
  bill_day smallint not null default 2 check (bill_day between 1 and 31)
);

create table public.bills (
  id uuid primary key default gen_random_uuid(),
  client_id uuid not null references public.clients (id) on delete restrict,
  kind public.bill_kind not null default 'fee',
  bill_date date not null,
  period_start date check (extract(day from period_start) = 1),
  amount numeric(12, 2) not null,
  description text,
  created_at timestamptz not null default now(),
  -- An opening balance may be negative (advance received).
  check (kind = 'opening' or amount > 0)
);
create unique index bills_one_opening_per_client on public.bills (client_id) where kind = 'opening';

create table public.receipts (
  id uuid primary key default gen_random_uuid(),
  client_id uuid not null references public.clients (id) on delete restrict,
  received_on date not null,
  amount numeric(12, 2) not null check (amount > 0),
  mode text,
  reference text,
  created_at timestamptz not null default now()
);

-- Username and password are encrypted together by the app (AES-256-GCM).
-- The database never sees plain text or the key.
create table public.vault_entries (
  id uuid primary key default gen_random_uuid(),
  client_id uuid not null references public.clients (id) on delete cascade,
  label text not null,
  ciphertext text not null,
  iv text not null,
  auth_tag text not null,
  key_version smallint not null default 1,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.audit_log (
  id bigint generated always as identity primary key,
  at timestamptz not null default now(),
  actor_id uuid,
  action text not null,
  entity text not null,
  entity_id text,
  details jsonb not null default '{}'::jsonb
);
create index audit_log_at_idx on public.audit_log (at desc);

create table public.job_runs (
  run_date date primary key,
  status text not null,
  summary jsonb not null default '{}'::jsonb,
  ran_at timestamptz not null default now()
);
