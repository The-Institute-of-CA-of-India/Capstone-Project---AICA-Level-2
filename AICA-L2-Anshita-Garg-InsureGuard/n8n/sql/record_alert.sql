-- Records one sent renewal alert. Used by the "Record alert" Postgres node.
-- $1 policy_id (uuid), $2 alert_type (e.g. 'renewal_90d'), $3 due_date ('YYYY-MM-DD')
insert into public.alerts (policy_id, alert_type, due_date, sent_at, channel)
values ($1::uuid, $2, $3::date, now(), 'email')
returning id, policy_id, alert_type, due_date::text as due_date, sent_at;
