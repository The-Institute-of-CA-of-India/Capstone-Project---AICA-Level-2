-- Renewal alerts due today: active policies whose period_end is exactly one of
-- the thresholds (days) from today, with no alert already sent for that
-- threshold. Used by the "Find due renewals" Postgres node in
-- n8n/renewal-alerts.workflow.json.
--
-- $1  as-of date 'YYYY-MM-DD', or '' for today in India (Asia/Kolkata)
-- $2  thresholds as a comma-separated list, e.g. '120,90,60,30'
--
-- Dates are returned as text so n8n never shifts them by a time zone.
with params as (
  select coalesce(nullif($1, '')::date, (now() at time zone 'Asia/Kolkata')::date) as today
),
thresholds as (
  select distinct btrim(x)::int as days
  from unnest(string_to_array($2, ',')) as x
  where btrim(x) ~ '^[0-9]+$'
),
due as (
  select
    p.id                                   as policy_id,
    p.policy_no,
    pc.name                                as class_name,
    p.insured_entity,
    p.period_end,
    t.days                                 as threshold_days,
    'renewal_' || t.days || 'd'            as alert_type,
    pr.today                               as due_date,
    p.broker_id
  from public.policies p
  join public.policy_classes pc on pc.id = p.class_id
  cross join params pr
  join thresholds t on p.period_end - pr.today = t.days
  where p.status = 'active'
)
select
  d.policy_id,
  d.policy_no,
  d.class_name,
  d.insured_entity,
  d.period_end::text                       as period_end,
  d.threshold_days                         as days_left,
  d.alert_type,
  d.due_date::text                         as due_date,
  (select i.name
     from public.policy_layers l
     join public.insurers i on i.id = l.insurer_id
    where l.policy_id = d.policy_id and l.role = 'lead'
    order by l.layer_from
    limit 1)                               as lead_insurer,
  b.name                                   as broker,
  (select h.premium::bigint
     from public.premium_history h
    where h.policy_id = d.policy_id
    order by h.financial_year desc
    limit 1)                               as latest_premium_inr,
  (select h.financial_year
     from public.premium_history h
    where h.policy_id = d.policy_id
    order by h.financial_year desc
    limit 1)                               as latest_premium_fy,
  coalesce((select jsonb_agg(rt.step order by rt.step)
              from public.renewal_tasks rt
             where rt.policy_id = d.policy_id
               and rt.term_end = d.period_end
               and rt.done), '[]'::jsonb)  as steps_done
from due d
left join public.brokers b on b.id = d.broker_id
where not exists (
  select 1
  from public.alerts a
  where a.policy_id = d.policy_id
    and a.alert_type = d.alert_type
    and a.due_date = d.due_date
    and a.sent_at is not null
)
order by d.threshold_days, d.policy_no;
