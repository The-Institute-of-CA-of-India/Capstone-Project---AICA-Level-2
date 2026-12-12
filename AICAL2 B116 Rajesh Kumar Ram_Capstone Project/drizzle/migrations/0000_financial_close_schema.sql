create type public.app_role as enum ('admin','employee');

create table public.user_roles (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade not null,
  role app_role not null,
  unique (user_id, role)
);
grant select on public.user_roles to authenticated;
grant all on public.user_roles to service_role;
alter table public.user_roles enable row level security;

create or replace function public.has_role(_user_id uuid, _role app_role)
returns boolean language sql stable security definer set search_path = public
as $$ select exists (select 1 from public.user_roles where user_id = _user_id and role = _role) $$;
revoke execute on function public.has_role(uuid, public.app_role) from public, anon;
grant execute on function public.has_role(uuid, public.app_role) to authenticated, service_role;

create policy "Read own roles" on public.user_roles for select to authenticated
  using (user_id = auth.uid() or public.has_role(auth.uid(),'admin'));

create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text not null,
  full_name text,
  created_at timestamptz not null default now()
);
grant select, update on public.profiles to authenticated;
grant all on public.profiles to service_role;
alter table public.profiles enable row level security;
create policy "Own or admin read profiles" on public.profiles for select to authenticated
  using (id = auth.uid() or public.has_role(auth.uid(),'admin'));
create policy "Own profile update" on public.profiles for update to authenticated
  using (id = auth.uid()) with check (id = auth.uid());

create table public.employees (
  id uuid primary key default gen_random_uuid(),
  full_name text not null,
  email text not null unique,
  job_role text not null,
  user_id uuid,
  created_at timestamptz not null default now()
);
grant select, insert, update, delete on public.employees to authenticated;
grant all on public.employees to service_role;
alter table public.employees enable row level security;
create policy "Admin manages employees" on public.employees for all to authenticated
  using (public.has_role(auth.uid(),'admin')) with check (public.has_role(auth.uid(),'admin'));
create policy "Employee reads self" on public.employees for select to authenticated
  using (user_id = auth.uid());

create or replace function public.normalize_employee_email() returns trigger language plpgsql set search_path = public as $$
begin new.email := lower(trim(new.email)); return new; end $$;
create trigger employees_normalize before insert or update on public.employees
  for each row execute function public.normalize_employee_email();

create or replace function public.current_employee_id() returns uuid
language sql stable security definer set search_path = public
as $$ select id from public.employees where user_id = auth.uid() limit 1 $$;
revoke execute on function public.current_employee_id() from public, anon;
grant execute on function public.current_employee_id() to authenticated, service_role;

create table public.tasks (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  description text,
  category text not null default 'General',
  assignee_id uuid references public.employees(id) on delete set null,
  due_date date,
  priority text not null default 'Medium',
  status text not null default 'Pending',
  notes text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
grant select, insert, update, delete on public.tasks to authenticated;
grant all on public.tasks to service_role;
alter table public.tasks enable row level security;
create policy "Admin manages tasks" on public.tasks for all to authenticated
  using (public.has_role(auth.uid(),'admin')) with check (public.has_role(auth.uid(),'admin'));
create policy "Employee reads own tasks" on public.tasks for select to authenticated
  using (assignee_id = public.current_employee_id());
create policy "Employee updates own tasks" on public.tasks for update to authenticated
  using (assignee_id = public.current_employee_id())
  with check (assignee_id = public.current_employee_id());

create or replace function public.touch_task() returns trigger language plpgsql set search_path = public as $$
begin new.updated_at := now(); return new; end $$;
create trigger tasks_touch before update on public.tasks for each row execute function public.touch_task();

create table public.task_templates (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  category text not null default 'General',
  created_at timestamptz not null default now()
);
grant select, insert, update, delete on public.task_templates to authenticated;
grant all on public.task_templates to service_role;
alter table public.task_templates enable row level security;
create policy "Admin manages templates" on public.task_templates for all to authenticated
  using (public.has_role(auth.uid(),'admin')) with check (public.has_role(auth.uid(),'admin'));

insert into public.task_templates (title, category) values
('Bank reconciliation','Treasury'),
('Accounts payable cut-off and accruals','Payables'),
('Accounts receivable ageing and provisioning','Receivables'),
('Fixed asset register update and depreciation run','Fixed Assets'),
('Inventory valuation and costing review','Costing'),
('Intercompany reconciliation and eliminations','Consolidation'),
('Prepaid expenses amortisation','General Ledger'),
('Payroll accrual and reconciliation','Payroll'),
('GST / indirect tax reconciliation','Tax'),
('TDS / withholding tax reconciliation','Tax'),
('Provision for income tax and deferred tax','Tax'),
('Revenue recognition review (Ind AS 115)','Revenue'),
('Lease accounting entries (Ind AS 116)','General Ledger'),
('Foreign exchange revaluation','Treasury'),
('Trial balance review and journal approval','General Ledger'),
('Consolidation of subsidiaries','Consolidation'),
('Related party transactions disclosure','Reporting'),
('Prepare quarterly financial results for SEBI (LODR)','Reporting'),
('Variance analysis vs budget','Reporting'),
('Audit committee and board pack preparation','Reporting');

create table public.auth_events (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  email text not null,
  event text not null,
  created_at timestamptz not null default now()
);
grant select, insert on public.auth_events to authenticated;
grant all on public.auth_events to service_role;
alter table public.auth_events enable row level security;
create policy "Insert own events" on public.auth_events for insert to authenticated
  with check (user_id = auth.uid());
create policy "Admin reads events" on public.auth_events for select to authenticated
  using (public.has_role(auth.uid(),'admin'));

-- Signup gate: first user becomes admin, others must be pre-added employees
create or replace function public.check_signup_allowed() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if exists (select 1 from public.user_roles where role = 'admin') then
    if not exists (select 1 from public.employees where email = lower(trim(new.email))) then
      raise exception 'This email has not been added by the admin. Please contact your admin.';
    end if;
  end if;
  return new;
end $$;
create trigger before_auth_user_signup before insert on auth.users
  for each row execute function public.check_signup_allowed();

create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
declare emp public.employees%rowtype;
begin
  select * into emp from public.employees where email = lower(trim(new.email)) limit 1;
  insert into public.profiles (id, email, full_name)
    values (new.id, lower(new.email), coalesce(emp.full_name, new.raw_user_meta_data->>'full_name'));
  if not exists (select 1 from public.user_roles where role = 'admin') then
    insert into public.user_roles (user_id, role) values (new.id, 'admin');
  else
    insert into public.user_roles (user_id, role) values (new.id, 'employee');
    update public.employees set user_id = new.id where id = emp.id;
  end if;
  insert into public.auth_events (user_id, email, event) values (new.id, lower(new.email), 'sign_up');
  return new;
end $$;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();