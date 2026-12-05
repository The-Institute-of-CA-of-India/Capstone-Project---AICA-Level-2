-- n8n node "Match policy" (Postgres, Execute Query).
-- Finds the policy an incident email refers to, and the days its wording allows
-- for notifying the loss. Always returns exactly one row, so the workflow can
-- report "no match" instead of stopping.
--
-- Parameters (Query Parameters option, in this order):
--   $1  policy number quoted in the email ('' if none)
--   $2  date of loss, YYYY-MM-DD ('' if not stated)
--   $3  Message-ID of the email ('' if none), to spot an email already drafted
--
-- Matching: the policy number must equal policies.policy_no, ignoring case and
-- spaces. covers_loss_date says whether the date of loss is inside the period.
--
-- Notification days, first found of:
--   1. policies.claim_notification_days  (the policy register)
--   2. the latest verified AI analysis of the wording (claim_notification_period)
--   3. the latest unverified AI analysis (flagged in the email)
-- Dates are returned as text so n8n does not shift them by a time zone.

with input as (
  select upper(regexp_replace(coalesce($1::text, ''), '\s+', '', 'g')) as ref,
         nullif(btrim(coalesce($2::text, '')), '')::date               as date_of_loss,
         nullif(btrim(coalesce($3::text, '')), '')                     as message_id
),
matched as (
  select p.*
  from public.policies p, input i
  where i.ref <> ''
    and upper(regexp_replace(p.policy_no, '\s+', '', 'g')) = i.ref
  limit 1
),
analysis as (
  select distinct on (a.verified)
         a.verified,
         (a.extracted -> 'claim_notification_period' ->> 'value')::integer as days,
         a.extracted -> 'claim_notification_period' ->> 'source_clause'      as source_clause,
         (a.extracted -> 'claim_notification_period' ->> 'page')::integer    as page
  from public.policy_analyses a
  join matched m on m.id = a.policy_id
  where jsonb_typeof(a.extracted -> 'claim_notification_period' -> 'value') = 'number'
    and (a.extracted -> 'claim_notification_period' ->> 'value')::numeric between 1 and 365
  order by a.verified, a.created_at desc
),
verified_a   as (select * from analysis where verified),
unverified_a as (select * from analysis where not verified)
select
  i.ref                                                       as policy_reference,
  i.date_of_loss::text                                        as date_of_loss,
  m.id                                                        as policy_id,
  m.policy_no,
  m.status                                                    as policy_status,
  m.insured_entity,
  m.period_start::text                                        as period_start,
  m.period_end::text                                          as period_end,
  (m.id is not null and i.date_of_loss is not null
   and i.date_of_loss between m.period_start and m.period_end) as covers_loss_date,
  pc.name                                                     as class_name,
  split_part(m.policy_no, '/', 2)                             as class_code,
  b.name                                                      as broker,
  (select ins.name
     from public.policy_layers l
     join public.insurers ins on ins.id = l.insurer_id
    where l.policy_id = m.id and l.role = 'lead'
    order by l.layer_from
    limit 1)                                                  as lead_insurer,
  coalesce(m.claim_notification_days, va.days, ua.days)       as notification_days,
  case
    when m.claim_notification_days is not null then 'policy register'
    when va.days is not null then 'AI analysis of the wording (verified)'
    when ua.days is not null then 'AI analysis of the wording (NOT verified)'
  end                                                         as notification_basis,
  case
    when m.claim_notification_days is not null then null
    when va.days is not null then va.source_clause
    else ua.source_clause
  end                                                         as notification_source_clause,
  case
    when m.claim_notification_days is not null then null
    when va.days is not null then va.page
    else ua.page
  end                                                         as notification_source_page,
  (select c.claim_no from public.claims c
    where i.message_id is not null and c.source_ref = i.message_id
    limit 1)                                                  as existing_claim_no
from input i
left join matched m                 on true
left join public.policy_classes pc  on pc.id = m.class_id
left join public.brokers b          on b.id = m.broker_id
left join verified_a va             on true
left join unverified_a ua           on true;
