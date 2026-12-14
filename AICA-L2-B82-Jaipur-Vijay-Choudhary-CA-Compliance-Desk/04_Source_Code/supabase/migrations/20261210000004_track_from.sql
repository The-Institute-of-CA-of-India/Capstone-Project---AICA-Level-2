-- No filing due before this date is generated for the client. Defaults to the
-- start of the current month in India, so this month's earlier items show up.
alter table public.clients
  add column track_from date not null
  default date_trunc('month', now() at time zone 'Asia/Kolkata')::date;

-- NULL = follow the client's type; a row can then hold just the client's own date.
alter table public.client_compliances
  alter column applies drop not null,
  alter column applies drop default;
