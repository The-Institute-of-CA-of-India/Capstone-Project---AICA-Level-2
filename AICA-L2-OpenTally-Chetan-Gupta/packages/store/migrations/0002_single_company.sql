-- OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE.
-- 0002 — ek database me sirf ek company. Read path `LIMIT 1` par bharosa karne ke bajaye schema
-- hi doosri company row reject karta hai, taki corruption chup-chaap pass na ho.
CREATE TRIGGER company_single_row
BEFORE INSERT ON company
WHEN (SELECT COUNT(*) FROM company) > 0
BEGIN
  SELECT RAISE(ABORT, 'one company per database: a company row already exists');
END;
