-- =============================================================================
-- InsureGuard: sanity-check queries
--
-- Run each query on its own in the Supabase SQL editor (highlight it and run),
-- or the whole file to see the last result only.
-- Amounts are stored in INR rupees; each query also shows crore (1 Cr = 1,00,00,000).
-- Outstanding = greatest(reserve - paid, 0), because reserve is the total
-- incurred estimate. Incurred = paid + outstanding.
-- =============================================================================


-- (1) Total premium and total sum insured by financial year.
select
  financial_year,
  count(distinct policy_id)                      as policies,
  sum(premium)                                   as premium_inr,
  round(sum(premium) / 1e7, 2)                   as premium_cr,
  sum(sum_insured)                               as sum_insured_inr,
  round(sum(sum_insured) / 1e7, 2)               as sum_insured_cr
from public.premium_history
group by financial_year
order by financial_year;


-- (2) Claim count, paid, outstanding and incurred by financial year of loss.
select
  public.fy_label(date_of_loss)                              as financial_year,
  count(*)                                                   as claim_count,
  sum(paid)                                                  as paid_inr,
  sum(greatest(reserve - paid, 0))                           as outstanding_inr,
  sum(paid + greatest(reserve - paid, 0))                    as incurred_inr,
  round(sum(paid) / 1e7, 2)                                  as paid_cr,
  round(sum(greatest(reserve - paid, 0)) / 1e7, 2)           as outstanding_cr,
  round(sum(paid + greatest(reserve - paid, 0)) / 1e7, 2)    as incurred_cr
from public.claims
where status <> 'draft'  -- drafts are not yet claims
group by public.fy_label(date_of_loss)
order by financial_year;


-- (3) Loss ratio by financial year, only for years that have premium.
--     Uses the v_loss_ratio_by_year view; loss_ratio_pct = incurred / premium x 100.
--     The percentage is worked out from incurred and premium, not from the view's
--     loss_ratio column: that column is already rounded to 4 decimal places, and
--     rounding it again gives 84.0% for FY2021-22 where the true value is 83.95%
--     (83.9% to one decimal place, as /claims shows).
select
  financial_year,
  round(premium / 1e7, 2)                        as premium_cr,
  claim_count,
  round(incurred / 1e7, 2)                       as incurred_cr,
  round(incurred / premium * 100, 1)             as loss_ratio_pct
from public.v_loss_ratio_by_year
where premium > 0
order by financial_year;


-- (4) Open claims by age since date of loss, bucketed 0-90, 91-180, 181-365, 365+ days.
--     Ages are measured to as_of, which must be the same as-at date the web app
--     uses (INSUREGUARD_AS_OF in apps/web/.env.local) for the totals to match.
--     The seed data is a snapshot as at 31 Mar 2026. For live data, use current_date.
--     Claims with a loss after as_of are left out, as on /claims and /dashboard.
--     All four buckets are listed, even when empty.
with params as (
  select date '2026-03-31' as as_of
),
open_claims as (
  select
    c.*,
    (p.as_of - c.date_of_loss) as age_days
  from public.claims c
  cross join params p
  where c.status in ('intimated', 'under_survey', 'open')
    and c.date_of_loss <= p.as_of
),
bucketed as (
  select
    case
      when age_days <= 90  then '0-90'
      when age_days <= 180 then '91-180'
      when age_days <= 365 then '181-365'
      else '365+'
    end as age_bucket,
    *
  from open_claims
)
select
  b.label                                                       as age_bucket,
  count(o.id)                                                   as open_claims,
  coalesce(sum(greatest(o.reserve - o.paid, 0)), 0)             as outstanding_inr,
  round(coalesce(sum(greatest(o.reserve - o.paid, 0)), 0) / 1e7, 2) as outstanding_cr,
  string_agg(o.claim_no || ' (' || o.age_days || 'd)', ', ' order by o.age_days) as claims
from (values (1, '0-90'), (2, '91-180'), (3, '181-365'), (4, '365+')) as b(sort, label)
left join bucketed o on o.age_bucket = b.label
group by b.sort, b.label
order by b.sort;


-- (5) Top 10 claims by incurred (paid + outstanding).
select
  c.claim_no,
  pc.name                                        as policy_class,
  public.fy_label(c.date_of_loss)                as financial_year,
  c.date_of_loss,
  c.cause_of_loss,
  c.status,
  round(c.paid / 1e7, 2)                         as paid_cr,
  round(greatest(c.reserve - c.paid, 0) / 1e7, 2) as outstanding_cr,
  round((c.paid + greatest(c.reserve - c.paid, 0)) / 1e7, 2) as incurred_cr,
  c.paid + greatest(c.reserve - c.paid, 0)       as incurred_inr
from public.claims c
join public.policies p        on p.id = c.policy_id
join public.policy_classes pc on pc.id = p.class_id
where c.status <> 'draft'
order by incurred_inr desc, c.claim_no
limit 10;
