-- Roles are enforced here, in the database. The UI only mirrors these rules.

-- ---------------------------------------------------------------------------
-- Role helpers. An inactive or unknown user has no role at all.
-- ---------------------------------------------------------------------------
create function public.app_role() returns public.user_role
language sql stable security definer set search_path = '' as $$
  select role from public.profiles where id = auth.uid() and active
$$;

create function public.is_owner() returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce(public.app_role() = 'owner', false)
$$;

create function public.is_member() returns boolean
language sql stable security definer set search_path = '' as $$
  select public.app_role() is not null
$$;

-- ---------------------------------------------------------------------------
-- New auth users get an inactive staff profile. Sign-up metadata is user
-- controlled, so it is never trusted for role or activation.
-- ---------------------------------------------------------------------------
create function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (id, email) values (new.id, coalesce(new.email, ''));
  return new;
end $$;

create trigger on_auth_user_created after insert on auth.users
for each row execute function public.handle_new_user();

-- ---------------------------------------------------------------------------
-- Audit log: written only by triggers and the server, never edited.
-- ---------------------------------------------------------------------------
create function public.log_audit(p_action text, p_entity text, p_entity_id text, p_details jsonb)
returns void language sql security definer set search_path = '' as $$
  insert into public.audit_log (actor_id, action, entity, entity_id, details)
  values (auth.uid(), p_action, p_entity, p_entity_id, coalesce(p_details, '{}'::jsonb))
$$;

create function public.audit_is_append_only() returns trigger
language plpgsql set search_path = '' as $$
begin
  raise exception 'audit_log is append-only' using errcode = '42501';
end $$;

create trigger audit_log_no_change before update or delete on public.audit_log
for each row execute function public.audit_is_append_only();

-- There must always be at least one active owner.
create function public.guard_last_owner() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if old.role = 'owner' and old.active
     and (tg_op = 'DELETE' or new.role <> 'owner' or not new.active)
     and not exists (select 1 from public.profiles
                     where id <> old.id and role = 'owner' and active) then
    raise exception 'At least one active owner is required' using errcode = '23514';
  end if;
  if tg_op = 'DELETE' then return old; end if;
  return new;
end $$;

create trigger profiles_guard_last_owner before update or delete on public.profiles
for each row execute function public.guard_last_owner();

create function public.audit_profile() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if new.role is distinct from old.role or new.active is distinct from old.active then
    perform public.log_audit('user.access_changed', 'profile', new.id::text,
      jsonb_build_object('role', new.role, 'active', new.active));
  end if;
  return new;
end $$;

create trigger profiles_audit after update on public.profiles
for each row execute function public.audit_profile();

-- ---------------------------------------------------------------------------
-- Filings
-- ---------------------------------------------------------------------------
create function public.guard_filing() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is not null and not public.is_owner()
     and (new.client_id, new.compliance_id, new.period_start, new.rule_due_date,
          new.due_date, new.override_reason)
         is distinct from
         (old.client_id, old.compliance_id, old.period_start, old.rule_due_date,
          old.due_date, old.override_reason) then
    raise exception 'Only the owner can change filing dates' using errcode = '42501';
  end if;

  if new.status = 'filed' and old.status <> 'filed' then
    -- Who and when come from the session, not from the request.
    new.filed_at := now();
    new.filed_by := auth.uid();
    new.filed_on := coalesce(new.filed_on, (now() at time zone 'Asia/Kolkata')::date);
  elsif new.status = 'filed' then
    new.filed_at := old.filed_at;
    new.filed_by := old.filed_by;
  else
    new.filed_at := null;
    new.filed_by := null;
    new.filed_on := null;
    new.ack_no := null;
  end if;
  return new;
end $$;

create trigger filings_guard before update on public.filings
for each row execute function public.guard_filing();

create function public.after_filing_status() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if new.status is distinct from old.status then
    -- Filed or not applicable: nothing more should go out for this item.
    if new.status <> 'pending' then
      update public.reminders set status = 'cancelled'
      where filing_id = new.id and status = 'queued';
    end if;
    perform public.log_audit('filing.' || new.status::text, 'filing', new.id::text,
      jsonb_build_object('from', old.status, 'ack_no', new.ack_no, 'filed_on', new.filed_on));
  end if;
  return new;
end $$;

create trigger filings_after_status after update on public.filings
for each row execute function public.after_filing_status();

-- ---------------------------------------------------------------------------
-- Reminders
-- ---------------------------------------------------------------------------
create function public.guard_reminder() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if tg_op = 'INSERT' then
    if new.filing_id is not null and exists (
         select 1 from public.filings where id = new.filing_id and status <> 'pending') then
      raise exception 'This filing is no longer pending' using errcode = '23514';
    end if;
    if auth.uid() is not null then
      new.queued_by := auth.uid();
      new.queued_at := now();
    end if;
  else
    if old.status <> 'queued' then
      raise exception 'A sent or cancelled reminder cannot be changed' using errcode = '42501';
    end if;
    if (new.client_id, new.filing_id, new.kind, new.queued_by, new.queued_at)
       is distinct from (old.client_id, old.filing_id, old.kind, old.queued_by, old.queued_at) then
      raise exception 'Only the message and status of a reminder can change' using errcode = '42501';
    end if;
  end if;

  if new.status = 'sent' then
    new.sent_at := now();
    new.sent_by := auth.uid();
  else
    new.sent_at := null;
    new.sent_by := null;
  end if;
  return new;
end $$;

create trigger reminders_guard before insert or update on public.reminders
for each row execute function public.guard_reminder();

create function public.audit_reminder() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if new.status = 'sent' then
    perform public.log_audit('reminder.sent', 'reminder', new.id::text,
      jsonb_build_object('kind', new.kind, 'client_id', new.client_id, 'channel', new.channel));
  end if;
  return new;
end $$;

create trigger reminders_audit after insert or update on public.reminders
for each row execute function public.audit_reminder();

-- Vault changes are logged without any secret material.
create function public.audit_vault() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  r public.vault_entries;
begin
  if tg_op = 'DELETE' then r := old; else r := new; end if;
  perform public.log_audit('vault.' || lower(tg_op), 'vault_entry', r.id::text,
    jsonb_build_object('client_id', r.client_id, 'label', r.label));
  return r;
end $$;

create trigger vault_audit after insert or update or delete on public.vault_entries
for each row execute function public.audit_vault();

create function public.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;

create trigger clients_touch before update on public.clients
for each row execute function public.touch_updated_at();
create trigger templates_touch before update on public.templates
for each row execute function public.touch_updated_at();
create trigger vault_touch before update on public.vault_entries
for each row execute function public.touch_updated_at();

-- ---------------------------------------------------------------------------
-- Privileges: start from nothing, then grant only what each policy needs.
-- ---------------------------------------------------------------------------
revoke all on all tables in schema public from anon, authenticated;
revoke execute on all functions in schema public from public, anon, authenticated;

grant usage on schema public to anon, authenticated, service_role;
grant all on all tables in schema public to service_role;
grant usage, select on all sequences in schema public to service_role;
grant execute on all functions in schema public to service_role;
grant execute on function public.app_role(), public.is_owner(), public.is_member() to authenticated;

grant select, update on public.profiles to authenticated;
grant select, insert, update, delete on
  public.client_types, public.compliance_types, public.compliance_due_exceptions,
  public.type_compliances, public.clients, public.client_compliances, public.client_notes,
  public.filings, public.due_overrides, public.holidays, public.templates,
  public.client_billing, public.bills, public.receipts
to authenticated;
grant select, insert, update on public.reminders to authenticated;
grant select on public.audit_log, public.job_runs to authenticated;
-- vault_entries: no grant. Only server code (service_role) can reach it, after
-- checking that the caller is the owner.

-- ---------------------------------------------------------------------------
-- Row-level security
-- ---------------------------------------------------------------------------
alter table public.profiles enable row level security;
alter table public.client_types enable row level security;
alter table public.compliance_types enable row level security;
alter table public.compliance_due_exceptions enable row level security;
alter table public.type_compliances enable row level security;
alter table public.clients enable row level security;
alter table public.client_compliances enable row level security;
alter table public.client_notes enable row level security;
alter table public.filings enable row level security;
alter table public.due_overrides enable row level security;
alter table public.holidays enable row level security;
alter table public.templates enable row level security;
alter table public.reminders enable row level security;
alter table public.client_billing enable row level security;
alter table public.bills enable row level security;
alter table public.receipts enable row level security;
alter table public.vault_entries enable row level security;
alter table public.audit_log enable row level security;
alter table public.job_runs enable row level security;

-- Users: staff see only themselves; the owner manages everyone.
create policy profiles_read on public.profiles for select to authenticated
  using (id = (select auth.uid()) or (select public.is_owner()));
create policy profiles_owner_update on public.profiles for update to authenticated
  using ((select public.is_owner())) with check ((select public.is_owner()));

-- Rules and reference data: members read, owner writes.
do $$
declare t text;
begin
  foreach t in array array['client_types', 'compliance_types', 'compliance_due_exceptions',
                           'type_compliances', 'client_compliances', 'due_overrides', 'holidays']
  loop
    execute format('create policy %I on public.%I for select to authenticated
      using ((select public.is_member()))', t || '_read', t);
    execute format('create policy %I on public.%I for all to authenticated
      using ((select public.is_owner())) with check ((select public.is_owner()))', t || '_owner', t);
  end loop;

  -- Money: owner only.
  foreach t in array array['client_billing', 'bills', 'receipts']
  loop
    execute format('create policy %I on public.%I for all to authenticated
      using ((select public.is_owner())) with check ((select public.is_owner()))', t || '_owner', t);
  end loop;
end $$;

-- Clients: members read, add and edit; only the owner deletes.
create policy clients_read on public.clients for select to authenticated
  using ((select public.is_member()));
create policy clients_insert on public.clients for insert to authenticated
  with check ((select public.is_member()));
create policy clients_update on public.clients for update to authenticated
  using ((select public.is_member())) with check ((select public.is_member()));
create policy clients_delete on public.clients for delete to authenticated
  using ((select public.is_owner()));

create policy notes_read on public.client_notes for select to authenticated
  using ((select public.is_member()));
create policy notes_insert on public.client_notes for insert to authenticated
  with check ((select public.is_member()) and created_by = (select auth.uid()));
create policy notes_update on public.client_notes for update to authenticated
  using ((select public.is_member())) with check ((select public.is_member()));
create policy notes_delete on public.client_notes for delete to authenticated
  using ((select public.is_owner()));

-- Filings: members read and update status (dates are guarded by trigger).
create policy filings_read on public.filings for select to authenticated
  using ((select public.is_member()));
create policy filings_update on public.filings for update to authenticated
  using ((select public.is_member())) with check ((select public.is_member()));
create policy filings_insert on public.filings for insert to authenticated
  with check ((select public.is_owner()));
create policy filings_delete on public.filings for delete to authenticated
  using ((select public.is_owner()));

-- Templates: staff cannot read payment templates.
create policy templates_read on public.templates for select to authenticated
  using ((select public.is_owner()) or ((select public.is_member()) and kind = 'compliance'));
create policy templates_owner on public.templates for all to authenticated
  using ((select public.is_owner())) with check ((select public.is_owner()));

-- Reminders: staff handle compliance reminders only. Nobody deletes the log.
create policy reminders_read on public.reminders for select to authenticated
  using ((select public.is_owner()) or ((select public.is_member()) and kind = 'compliance'));
create policy reminders_insert on public.reminders for insert to authenticated
  with check ((select public.is_owner()) or ((select public.is_member()) and kind = 'compliance'));
create policy reminders_update on public.reminders for update to authenticated
  using ((select public.is_owner()) or ((select public.is_member()) and kind = 'compliance'))
  with check ((select public.is_owner()) or ((select public.is_member()) and kind = 'compliance'));

create policy audit_owner_read on public.audit_log for select to authenticated
  using ((select public.is_owner()));
create policy job_runs_owner_read on public.job_runs for select to authenticated
  using ((select public.is_owner()));
