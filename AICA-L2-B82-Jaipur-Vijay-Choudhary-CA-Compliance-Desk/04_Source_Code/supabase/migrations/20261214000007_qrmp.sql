-- QRMP clients file GSTR-1 and GSTR-3B once a quarter. 24th is the 3B date for
-- Rajasthan. Safe to run twice.
insert into public.compliance_types (code, name, frequency, due_day, sort_order) values
  ('GSTR1_Q',  'GSTR-1 (QRMP)',  'quarterly', 13, 1),
  ('GSTR3B_Q', 'GSTR-3B (QRMP)', 'quarterly', 24, 2)
on conflict (code) do nothing;

-- Same wording as the monthly messages, including any edits made in the app.
insert into public.templates (key, kind, name, body)
select key || '_Q', kind, name || ' (QRMP)', body
from public.templates
where key in ('GSTR1', 'GSTR3B')
on conflict (key) do nothing;
