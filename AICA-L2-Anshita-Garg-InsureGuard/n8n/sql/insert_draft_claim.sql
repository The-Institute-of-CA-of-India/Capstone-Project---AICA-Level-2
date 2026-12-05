-- n8n node "Save draft claim" (Postgres, Execute Query).
-- Inserts the draft claim built by "Build draft claim". status is 'draft' and
-- intimation_date is empty: nothing has been notified to insurers yet. reserve
-- and paid stay 0; the first estimate goes in estimated_loss. ai_extraction keeps
-- every AI value with its verbatim source text (page 1 = the email).
-- If this email was already saved (same source_ref), nothing is inserted and no
-- row is returned, so no second approval email is sent.
--
-- Parameters, in this order:
--   $1 claim_no            $2 policy_id            $3 date_of_loss (YYYY-MM-DD)
--   $4 cause_of_loss       $5 location             $6 description
--   $7 estimated_loss (whole rupees, '' if none)   $8 notification_days
--   $9 notification_basis  $10 notification_deadline (YYYY-MM-DD)
--   $11 source_ref (email Message-ID)              $12 ai_extraction (JSON text)

insert into public.claims (
  claim_no, policy_id, date_of_loss, intimation_date, cause_of_loss, location, description,
  reserve, paid, status, estimated_loss, notification_days, notification_basis,
  notification_deadline, source_ref, ai_extraction
)
values (
  $1, $2::uuid, $3::date, null, nullif($4, ''), nullif($5, ''), nullif($6, ''),
  0, 0, 'draft', nullif($7::text, '')::numeric, $8::integer, $9,
  $10::date, $11, $12::jsonb
)
on conflict (source_ref) do nothing
returning id as claim_id, claim_no, notification_deadline::text as notification_deadline;
