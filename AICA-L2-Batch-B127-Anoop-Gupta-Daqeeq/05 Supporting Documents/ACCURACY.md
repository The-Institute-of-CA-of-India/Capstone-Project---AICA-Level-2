# Detection accuracy (version 3.2, PINT OM 1.0.1 rules)

Measured on synthetic data where every injected error is recorded in a ground-truth file:

    python tools/evaluate.py sample_data/customer_master_30k.csv sample_data/ground_truth_30k.csv
    python tools/evaluate.py sample_data/vendor_master_6k.csv sample_data/vendor_ground_truth.csv Vendor

Recall = share of injected errors the engine found. Precision = share of findings that match an injected error.

| Master | Records | Injected errors | Error codes tested | Recall | Precision |
|---|---|---|---|---|---|
| Customer (6 entities, 20 years) | 30,653 | 35,237 | 35 | 97.4% | 98.0% |
| Vendor (6 entities) | 6,216 | 5,808 | 27 | 100.0% | 99.9% |
| Own entities | 6 | 2 | 2 | 100% | 100% |
| E-invoice XML (official OTA examples + 1 broken file) | 62 files | 2 rule failures | IBR-003-OM, IBR-011-OM | 61 accepted, 1 rejected as expected | |

## What changed in 3.2: one record per party for the whole group

From version 3.2 duplicates are judged at group level (change request CR-33):

- The same party code used by several entities is one record extended to each entity: not a duplicate.
- Different codes with the same name, VAT number or CR number are duplicates (DUP-01), within or across entities.
- Different codes with the same name but different CR numbers are flagged "possible duplicate, check CR" (DUP-04).

The ground truth follows the same policy: a customer or supplier the generator placed in two or three entities under
different codes, and a sister company set up as a customer in several entities, now count as DUP-01. The synthetic
masters themselves are unchanged (byte-for-byte), so the effect of the new rules can be compared with 3.1. Injected
errors rise from 26,721 to 35,237 for customers and from 4,371 to 5,808 for suppliers for that reason only.

## Why it is not 100%

- Probable-duplicate copies made by the generator (a typo or a dropped word in the name) do not inherit the
  ground truth of the record they copy, so real errors on those copies count as "extra".
- A misspelt copy that keeps its VAT or CR number is now an exact duplicate (DUP-01); one without them stays
  probable (DUP-02). A few of these move between the two codes, which shows as missed DUP-02 and extra DUP-01.
- Some injected errors hide others: a blanked address hides the line 2/3 check on the same record, and a corrupted
  CR number on one copy of a shared customer turns an exact duplicate into "possible duplicate, check CR" (DUP-04).
- LIF-01 (dormant) depends on dates, not injection, and is measured separately.

Synthetic results show the rules work as designed. They are not a promise about a real master: run the app
on a masked extract and sample 50 findings per category with the AR/AP teams before relying on the numbers.

## Customer master by error code

| Code | Injected | Detected | Found | Missed | Extra | Recall % | Precision % |
|---|---|---|---|---|---|---|---|
| ADR-01 | 1,076 | 1,097 | 1,074 | 2 | 23 | 99.8 | 97.9 |
| ADR-02 | 510 | 520 | 510 | 0 | 10 | 100.0 | 98.1 |
| ADR-03 | 153 | 158 | 153 | 0 | 5 | 100.0 | 96.8 |
| ADR-04 | 530 | 537 | 530 | 0 | 7 | 100.0 | 98.7 |
| ADR-05 | 1,006 | 1,106 | 1,000 | 6 | 106 | 99.4 | 90.4 |
| ADR-06 | 544 | 555 | 543 | 1 | 12 | 99.8 | 97.8 |
| ADR-07 | 398 | 404 | 398 | 0 | 6 | 100.0 | 98.5 |
| ADR-08 | 1,090 | 1,104 | 1,088 | 2 | 16 | 99.8 | 98.6 |
| CLS-01 | 1,519 | 1,541 | 1,516 | 3 | 25 | 99.8 | 98.4 |
| CLS-02 | 84 | 84 | 82 | 2 | 2 | 97.6 | 97.6 |
| CLS-03 | 324 | 328 | 323 | 1 | 5 | 99.7 | 98.5 |
| CON-01 | 597 | 558 | 548 | 49 | 10 | 91.8 | 98.2 |
| CON-02 | 539 | 535 | 525 | 14 | 10 | 97.4 | 98.1 |
| CON-03 | 924 | 943 | 924 | 0 | 19 | 100.0 | 98.0 |
| DUP-01 | 10,534 | 10,391 | 10,379 | 155 | 12 | 98.5 | 99.9 |
| DUP-02 | 304 | 255 | 197 | 107 | 58 | 64.8 | 77.3 |
| DUP-03 | 1,638 | 1,688 | 1,638 | 0 | 50 | 100.0 | 97.0 |
| DUP-04 | 0 | 7 | 0 | 0 | 7 |  | 0.0 |
| LIF-02 | 148 | 147 | 147 | 1 | 0 | 99.3 | 100.0 |
| NAM-01 | 90 | 90 | 90 | 0 | 0 | 100.0 | 100.0 |
| NAM-02 | 24 | 24 | 24 | 0 | 0 | 100.0 | 100.0 |
| NAM-03 | 1,194 | 1,175 | 1,175 | 19 | 0 | 98.4 | 100.0 |
| NAM-04 | 5,774 | 5,613 | 5,443 | 331 | 170 | 94.3 | 97.0 |
| NAM-05 | 450 | 457 | 450 | 0 | 7 | 100.0 | 98.5 |
| NAM-06 | 122 | 123 | 122 | 0 | 1 | 100.0 | 99.2 |
| REG-01 | 1,872 | 1,834 | 1,795 | 77 | 39 | 95.9 | 97.9 |
| REG-02 | 205 | 200 | 198 | 7 | 2 | 96.6 | 99.0 |
| REG-03 | 830 | 844 | 813 | 17 | 31 | 98.0 | 96.3 |
| REG-04 | 325 | 333 | 325 | 0 | 8 | 100.0 | 97.6 |
| VAT-01 | 1,255 | 1,191 | 1,174 | 81 | 17 | 93.5 | 98.6 |
| VAT-02 | 379 | 381 | 373 | 6 | 8 | 98.4 | 97.9 |
| VAT-03 | 141 | 140 | 137 | 4 | 3 | 97.2 | 97.9 |
| VAT-04 | 51 | 48 | 48 | 3 | 0 | 94.1 | 100.0 |
| VAT-05 | 72 | 82 | 72 | 0 | 10 | 100.0 | 87.8 |
| VAT-06 | 535 | 519 | 509 | 26 | 10 | 95.1 | 98.1 |

## Vendor master by error code

| Code | Injected | Detected | Found | Missed | Extra | Recall % | Precision % |
|---|---|---|---|---|---|---|---|
| ADR-01 | 185 | 185 | 185 | 0 | 0 | 100.0 | 100.0 |
| ADR-05 | 239 | 239 | 239 | 0 | 0 | 100.0 | 100.0 |
| ADR-06 | 124 | 124 | 124 | 0 | 0 | 100.0 | 100.0 |
| ADR-07 | 74 | 74 | 74 | 0 | 0 | 100.0 | 100.0 |
| ADR-08 | 201 | 201 | 201 | 0 | 0 | 100.0 | 100.0 |
| CON-01 | 122 | 122 | 122 | 0 | 0 | 100.0 | 100.0 |
| CON-04 | 248 | 248 | 248 | 0 | 0 | 100.0 | 100.0 |
| DUP-01 | 1,679 | 1,679 | 1,679 | 0 | 0 | 100.0 | 100.0 |
| DUP-02 | 0 | 6 | 0 | 0 | 6 |  | 0.0 |
| DUP-03 | 126 | 126 | 126 | 0 | 0 | 100.0 | 100.0 |
| LIF-02 | 24 | 24 | 24 | 0 | 0 | 100.0 | 100.0 |
| NAM-03 | 185 | 184 | 184 | 1 | 0 | 99.5 | 100.0 |
| NAM-04 | 1,063 | 1,063 | 1,063 | 0 | 0 | 100.0 | 100.0 |
| NAM-05 | 63 | 63 | 63 | 0 | 0 | 100.0 | 100.0 |
| REG-01 | 265 | 265 | 265 | 0 | 0 | 100.0 | 100.0 |
| VAT-01 | 216 | 216 | 216 | 0 | 0 | 100.0 | 100.0 |
| VAT-02 | 81 | 81 | 81 | 0 | 0 | 100.0 | 100.0 |
| VAT-06 | 119 | 119 | 119 | 0 | 0 | 100.0 | 100.0 |
| VND-01 | 53 | 53 | 53 | 0 | 0 | 100.0 | 100.0 |
| VND-02 | 133 | 133 | 133 | 0 | 0 | 100.0 | 100.0 |
| VND-03 | 138 | 138 | 138 | 0 | 0 | 100.0 | 100.0 |
| VND-04 | 125 | 124 | 124 | 1 | 0 | 99.2 | 100.0 |
| VND-05 | 69 | 69 | 69 | 0 | 0 | 100.0 | 100.0 |
| VND-06 | 52 | 52 | 52 | 0 | 0 | 100.0 | 100.0 |
| VND-07 | 55 | 57 | 55 | 0 | 2 | 100.0 | 96.5 |
| VND-08 | 136 | 136 | 136 | 0 | 0 | 100.0 | 100.0 |
| VND-09 | 33 | 33 | 33 | 0 | 0 | 100.0 | 100.0 |
