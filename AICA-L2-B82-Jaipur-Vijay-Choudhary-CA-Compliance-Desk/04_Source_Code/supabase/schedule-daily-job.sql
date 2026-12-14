-- Run once in the Supabase SQL Editor AFTER the app is deployed.
-- Replace the two placeholder values first. Do not save the real values here.
create extension if not exists pg_cron;
create extension if not exists pg_net;

select vault.create_secret('https://YOUR-APP-ADDRESS', 'ca_desk_url');
select vault.create_secret('PASTE-THE-SAME-CRON_SECRET-AS-THE-APP', 'ca_desk_cron_secret');

-- 03:30 UTC = 9:00 AM India time (India has no daylight saving).
select cron.schedule(
  'ca-desk-daily',
  '30 3 * * *',
  $$
  select net.http_post(
    url := (select decrypted_secret from vault.decrypted_secrets where name = 'ca_desk_url')
           || '/api/cron/daily',
    headers := jsonb_build_object(
      'Authorization',
      'Bearer ' || (select decrypted_secret from vault.decrypted_secrets where name = 'ca_desk_cron_secret')
    ),
    timeout_milliseconds := 60000
  );
  $$
);
