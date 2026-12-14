-- ---------------------------------------------------------------------------
-- Ledger
-- ---------------------------------------------------------------------------

-- security_invoker: row-level security of bills and receipts applies, so the
-- view is empty for staff.
create view public.client_balances with (security_invoker = true) as
select client_id,
       sum(billed) as billed,
       sum(received) as received,
       sum(billed) - sum(received) as net_due,
       max(bill_date) as last_bill_on,
       max(received_on) as last_receipt_on
from (
  select client_id, amount as billed, 0 as received,
         case when kind <> 'opening' then bill_date end as bill_date,
         null::date as received_on
  from public.bills
  union all
  select client_id, 0, amount, null, received_on from public.receipts
) entries
group by client_id;

revoke all on public.client_balances from anon, authenticated;
grant select on public.client_balances to authenticated, service_role;

create unique index bills_one_fee_per_period on public.bills (client_id, period_start)
  where kind = 'fee' and period_start is not null;
create unique index reminders_one_queued_payment on public.reminders (client_id)
  where status = 'queued' and kind = 'payment';

create function public.audit_ledger() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  r jsonb;
begin
  r := to_jsonb(case when tg_op = 'DELETE' then old else new end);
  perform public.log_audit(
    case tg_table_name when 'bills' then 'bill.' else 'receipt.' end || lower(tg_op),
    tg_table_name, r ->> 'id',
    jsonb_build_object('client_id', r ->> 'client_id', 'amount', r -> 'amount'));
  return null;
end $$;

create trigger bills_audit after insert or update or delete on public.bills
for each row execute function public.audit_ledger();
create trigger receipts_audit after insert or update or delete on public.receipts
for each row execute function public.audit_ledger();

-- Once a client has paid up, a waiting payment reminder must not go out.
create function public.cancel_settled_reminders() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if coalesce((select sum(amount) from public.bills where client_id = new.client_id), 0)
     <= coalesce((select sum(amount) from public.receipts where client_id = new.client_id), 0) then
    update public.reminders set status = 'cancelled'
    where client_id = new.client_id and kind = 'payment' and status = 'queued';
  end if;
  return null;
end $$;

create trigger receipts_settle after insert or update on public.receipts
for each row execute function public.cancel_settled_reminders();

-- Filing history now names the client, for the audit screen.
create or replace function public.after_filing_status() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if new.status is distinct from old.status then
    if new.status <> 'pending' then
      update public.reminders set status = 'cancelled'
      where filing_id = new.id and status = 'queued';
    end if;
    perform public.log_audit('filing.' || new.status::text, 'filing', new.id::text,
      jsonb_build_object('client_id', new.client_id, 'from', old.status,
                         'ack_no', new.ack_no, 'filed_on', new.filed_on));
  end if;
  return new;
end $$;

-- ---------------------------------------------------------------------------
-- Vault. The table stays closed to API users; these owner-only functions are the
-- only way in, so every read is logged with the person who made it. They handle
-- ciphertext only: the key never reaches the database.
-- ---------------------------------------------------------------------------
create function public.require_owner() returns void
language plpgsql security definer set search_path = '' as $$
begin
  if not public.is_owner() then
    raise exception 'Owner only' using errcode = '42501';
  end if;
end $$;

create function public.vault_list(p_client_id uuid)
returns table (id uuid, label text, updated_at timestamptz)
language plpgsql security definer set search_path = '' as $$
begin
  perform public.require_owner();
  return query select v.id, v.label, v.updated_at from public.vault_entries v
    where v.client_id = p_client_id order by v.label, v.id;
end $$;

create function public.vault_open(p_id uuid)
returns setof public.vault_entries
language plpgsql security definer set search_path = '' as $$
declare
  entry public.vault_entries;
begin
  perform public.require_owner();
  select * into entry from public.vault_entries where id = p_id;
  if not found then return; end if;
  perform public.log_audit('vault.reveal', 'vault_entry', entry.id::text,
    jsonb_build_object('client_id', entry.client_id, 'label', entry.label));
  return next entry;
end $$;

create function public.vault_save(
  p_id uuid, p_client_id uuid, p_label text,
  p_ciphertext text, p_iv text, p_auth_tag text, p_key_version smallint)
returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform public.require_owner();
  insert into public.vault_entries (id, client_id, label, ciphertext, iv, auth_tag, key_version)
  values (p_id, p_client_id, p_label, p_ciphertext, p_iv, p_auth_tag, p_key_version);
end $$;

create function public.vault_delete(p_id uuid) returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform public.require_owner();
  delete from public.vault_entries where id = p_id;
end $$;

-- Records a wrong password and returns how many there were in 15 minutes.
create function public.vault_failed_attempt() returns integer
language plpgsql security definer set search_path = '' as $$
begin
  perform public.require_owner();
  perform public.log_audit('vault.wrong_password', 'vault_entry', null, '{}'::jsonb);
  return public.vault_recent_failures();
end $$;

create function public.vault_recent_failures() returns integer
language sql stable security definer set search_path = '' as $$
  select count(*)::int from public.audit_log
  where actor_id = auth.uid() and action = 'vault.wrong_password'
    and at > now() - interval '15 minutes'
$$;

revoke execute on function
  public.audit_ledger(), public.cancel_settled_reminders(), public.require_owner(),
  public.vault_list(uuid), public.vault_open(uuid),
  public.vault_save(uuid, uuid, text, text, text, text, smallint), public.vault_delete(uuid),
  public.vault_failed_attempt(), public.vault_recent_failures()
from public, anon, authenticated;

grant execute on function
  public.vault_list(uuid), public.vault_open(uuid),
  public.vault_save(uuid, uuid, text, text, text, text, smallint), public.vault_delete(uuid),
  public.vault_failed_attempt(), public.vault_recent_failures()
to authenticated;
