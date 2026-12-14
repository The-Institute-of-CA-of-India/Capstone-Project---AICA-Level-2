-- Due-day rules as found in the old Sheet. They are data: the owner can edit them.
-- "Fees reminder" (day 2) is billing, so it lives in client_billing.bill_day.
insert into public.compliance_types (code, name, frequency, due_day, sort_order) values
  ('GSTR1',       'GSTR-1',                      'monthly',    11,   1),
  ('GSTR3B',      'GSTR-3B',                     'monthly',    20,   2),
  ('PF',          'PF Return',                   'monthly',    15,   3),
  ('ESI',         'ESI Return',                  'monthly',    15,   4),
  ('TDS_PAYMENT', 'TDS Payment',                 'monthly',    7,    5),
  ('TDS_RETURN',  'TDS Return',                  'monthly',    30,   6),
  ('ACCOUNTING',  'Accounting / bank statement', 'monthly',    1,    7),
  ('ROC',         'ROC',                         'per_client', null, 8),
  ('LAW_CHECK',   'Law check',                   'per_client', null, 9);
