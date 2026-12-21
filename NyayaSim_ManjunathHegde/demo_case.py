"""
demo_case.py
============
The built-in FICTIONAL demonstration appeal (Section 68, AY 2022-23) and the
clearly-labelled OFFLINE DEMONSTRATION MODE.

1. `generate_demo_documents()` creates ten searchable PDFs with ReportLab in
   the demo_documents/ folder. Every page carries a "FICTIONAL TRAINING
   MATERIAL" banner. All names, PANs, account numbers and authorities are
   invented. No real judicial authority is cited.

2. `DEMO_CASE_DETAILS` and `DEMO_FACT_RULES` are loaded when the user clicks
   "Load Demonstration Case". The fact rules power the deterministic
   "Catch My Contradiction" check (two remittances, NRO account).

3. The `offline_*` functions provide a pre-written, rule-based fallback so the
   flow can be demonstrated without internet / API key. Every offline output is
   labelled "OFFLINE DEMONSTRATION MODE - not AI-generated" in the interface.

Run directly to (re)generate the PDFs:   python demo_case.py
"""

from __future__ import annotations

import os
import re

DEMO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo_documents")

BANNER = "FICTIONAL TRAINING MATERIAL - NYAYASIM DEMONSTRATION CASE - NOT A REAL DOCUMENT"

# ---------------------------------------------------------------------------
# Case particulars (all fictional)
# ---------------------------------------------------------------------------

DEMO_CASE_DETAILS = {
    "assessee": "Mr. Arjun V. Shenoy",
    "assessment_year": "2022-23",
    "appeal_number": "ITA No. 999/Bang/2025 (Fictional)",
    "bench": "Bengaluru 'B' Bench (Simulated)",
    "appellant": "Mr. Arjun V. Shenoy, Udupi (PAN: FICTN1234A - fictional)",
    "respondent": "Income-tax Officer, Ward 1(1), Udupi (fictional)",
    "high_court": "High Court of Karnataka",
    "nature": "the addition of Rs. 25,00,000 under section 68 of the Income-tax Act, 1961 in respect of an "
              "unsecured loan from a non-resident relative, sustained by the learned CIT(A)",
    "amount": 2500000,
    "sections": "Sections 68, 115BBE, 143(3) r.w.s. 144B, 250 of the Income-tax Act, 1961; Rule 29 of the "
                "Income Tax (Appellate Tribunal) Rules, 1963",
    "background": "Fictional demonstration appeal created for training. Unsecured interest-free loan of "
                  "Rs. 25,00,000 received from the assessee's maternal uncle residing in Dubai, UAE.",
}

# Deterministic fact rules for "Catch My Contradiction".
DEMO_FACT_RULES = [
    {
        "id": "remittance_count",
        "fact": "The loan of Rs. 25,00,000 was received in TWO separate bank credits: Rs. 15,00,000 on "
                "10.08.2021 and Rs. 10,00,000 on 18.08.2021 (NEFT from the lender's NRO account).",
        "contradiction_patterns": [
            r"\b(single|one|solitary|lone|sole)\s+(bank(ing)?\s+)?(transaction|remittance|transfer|credit|tranche|instal+ment|payment|cheque|rtgs|neft|wire|entry)\b",
            r"\bin\s+(a\s+)?(single|one)\s+(go|shot|lot)\b",
            r"\blump[\s-]?sum\b",
            r"\b(at\s+once|one[\s-]time\s+(transfer|remittance|payment))\b",
            r"\b(25\s*lakhs?|25,00,000|2,500,000|2500000)\b.{0,80}\bon\s+(the\s+)?(10|18)(th)?[\s\-./]*(of\s+)?(aug|august|0?8)\b",
        ],
        "correct_patterns": [
            r"\b(two|2|both)\s+((separate|different|distinct|bank|banking)\s+)*(transactions|remittances|transfers|credits|tranches|instal+ments|payments|entries)\b",
            r"\b(15\s*lakhs?|15,00,000)\b.{0,160}\b(10\s*lakhs?|10,00,000)\b",
            r"\b(first|second)\s+(tranche|remittance|instal+ment|transfer|credit)\b",
        ],
        "evidence_terms": ["15,00,000", "10,00,000", "10.08.2021", "18.08.2021"],
    },
    {
        "id": "lender_account_type",
        "fact": "The loan was transferred from the lender's NRO savings account No. XXXX7702 with Konkan "
                "Coastal Bank Ltd. (not an NRE account).",
        "contradiction_patterns": [r"\bNRE\b"],
        "correct_patterns": [r"\bNRO\b"],
        "evidence_terms": ["NRO savings account No. XXXX7702"],
    },
]

# ---------------------------------------------------------------------------
# Document text (each list item = one PDF page; the strings use simple markup)
#   "# "  heading,  "## " sub-heading,  "|" table row,  "" blank
# ---------------------------------------------------------------------------

AO_ORDER = [
    """# OFFICE OF THE INCOME-TAX OFFICER, WARD 1(1), UDUPI (FICTIONAL)
## ASSESSMENT ORDER UNDER SECTION 143(3) READ WITH SECTION 144B OF THE INCOME-TAX ACT, 1961
Name of the assessee: Mr. Arjun V. Shenoy, Proprietor, Shenoy Agro Traders, Udupi
PAN: FICTN1234A (fictional) | Assessment Year: 2022-23 | Status: Individual (Resident)
Date of order: 27.12.2023 | Returned income: Rs. 9,84,600 | Assessed income: Rs. 34,84,600

1. The assessee filed the return of income for AY 2022-23 on 27.07.2022 declaring total income of Rs. 9,84,600. The assessee is engaged in trading of agricultural produce and maintains regular books of account. The case was selected for scrutiny to verify unsecured loans received during the year. Notice under section 143(2) was issued on 28.06.2023, followed by notices under section 142(1) dated 10.10.2023.

2. On perusal of the balance sheet as on 31.03.2022 it was seen that the assessee has shown an unsecured loan of Rs. 25,00,000 from Mr. Prakash R. Kamath, stated to be the maternal uncle of the assessee residing at Dubai, UAE. In response to notice under section 142(1), the assessee filed on 25.10.2023 a copy of the ledger account, a confirmation from the lender and the assessee's bank statement.

3. The bank statement of the assessee shows that the amount was received in two credits, namely Rs. 15,00,000 on 10.08.2021 and Rs. 10,00,000 on 18.08.2021, by NEFT from the account of the lender with Konkan Coastal Bank Ltd., Mangaluru.""",
    """4. A show cause notice was issued on 14.12.2023 proposing to treat the loan as unexplained cash credit under section 68 and requiring the assessee to file a reply by 19.12.2023. The assessee filed a reply on 19.12.2023 enclosing a copy of the lender's NRO account statement for August 2021 and requested further time to obtain documents from the UAE. As the assessment was getting time-barred, further time could not be granted.

5. The reply of the assessee has been carefully considered and is not found acceptable for the following reasons:
(a) Identity: The lender does not hold a PAN and is not assessed to tax in India. The confirmation is a self-made document. The lender was not produced for examination.
(b) Creditworthiness: The NRO account of the lender had an opening balance of only Rs. 42,316 on 01.08.2021. The account was credited with Rs. 15,18,750 on 05.08.2021 by inward remittance and with Rs. 10,00,000 on 16.08.2021 by transfer from the account of one Mrs. Lata P. Kamath. These amounts were immediately transferred to the assessee. No evidence of the income of the lender in the UAE, such as a salary certificate or overseas bank statement, has been furnished. The capacity of Mrs. Lata P. Kamath has also not been explained.
(c) Genuineness: The loan is interest free, there is no loan agreement, and no part of the loan has been repaid. The pattern of credits immediately preceding the transfers indicates that the lender's account was used only as a conduit.

6. In view of the above, the assessee has failed to discharge the onus cast by section 68 regarding identity, creditworthiness of the lender and genuineness of the transaction. The sum of Rs. 25,00,000 is treated as unexplained cash credit under section 68 and taxed under section 115BBE.""",
    """## COMPUTATION OF TOTAL INCOME
| Particulars | Amount (Rs.) |
| Income as per return | 9,84,600 |
| Add: Unexplained cash credit u/s 68 (para 6) | 25,00,000 |
| Assessed total income | 34,84,600 |

7. Demand notice and computation sheet are issued separately. Penalty proceedings under section 271AAC are initiated separately for the addition under section 68.

Sd/- (fictional)
Income-tax Officer, Ward 1(1), Udupi (fictional authority for training purposes)

Note: This is a fictional document created for the NyayaSim training simulation. No real taxpayer, officer or proceeding is represented.""",
]

CITA_ORDER = [
    """# BEFORE THE COMMISSIONER OF INCOME-TAX (APPEALS) (FICTIONAL)
## ORDER UNDER SECTION 250 OF THE INCOME-TAX ACT, 1961
Appeal No.: CIT(A)/FICT/1024/2023-24 | Assessment Year: 2022-23 | Date of order: 14.08.2025
Appellant: Mr. Arjun V. Shenoy, Udupi | Respondent: Income-tax Officer, Ward 1(1), Udupi

1. This appeal is directed against the assessment order dated 27.12.2023 under section 143(3) r.w.s. 144B, by which an addition of Rs. 25,00,000 was made under section 68 in respect of an unsecured loan from Mr. Prakash R. Kamath, a non-resident relative of the appellant.

2. In the statement of facts filed with Form 35, the appellant has stated that the loan was received in two tranches of Rs. 15,00,000 on 10.08.2021 and Rs. 10,00,000 on 18.08.2021 from the NRO account of the lender, and that the amount was utilised for purchase of a cold storage unit for the business.

3. The appellant submitted that identity is proved by the passport and residence visa of the lender and by the KYC of the NRO account; that the amounts were received through banking channels and recorded in the books; and that the lender is gainfully employed in Dubai. The appellant also contended that the show cause notice allowed only five days.""",
    """4. I have considered the submissions and the assessment order.

4.1 Identity: The lender's passport particulars, residence visa and NRO account KYC were furnished. The identity of the lender is accepted.

4.2 Creditworthiness and genuineness: The NRO account of the lender shows an opening balance of only Rs. 42,316. The credit of Rs. 15,18,750 on 05.08.2021 is an inward remittance, but no evidence was produced to show that the remitted funds were the lender's own income or savings. The credit of Rs. 10,00,000 on 16.08.2021 came from the account of Mrs. Lata P. Kamath, whose capacity has not been demonstrated at any stage. The funds moved to the appellant within two to five days of their receipt by the lender. The appellant has not filed any application under Rule 46A for admission of additional evidence, and no salary certificate or overseas bank statement was placed before me.

4.3 Opportunity: Notices under section 142(1) were issued from October 2023 calling for details of the loan. The appellant had sufficient time to produce evidence of creditworthiness. The ground of violation of natural justice is not accepted.""",
    """5. In view of the above, the appellant has failed to establish the creditworthiness of the lender and the genuineness of the transaction. The addition of Rs. 25,00,000 under section 68 is sustained. The ground regarding section 115BBE is consequential.

6. In the result, the appeal is dismissed.

Sd/- (fictional)
Commissioner of Income-tax (Appeals) (fictional authority for training purposes)

Note: This is a fictional document created for the NyayaSim training simulation.""",
]

GROUNDS = [
    """# BEFORE THE INCOME TAX APPELLATE TRIBUNAL, BENGALURU 'B' BENCH (SIMULATED)
## GROUNDS OF APPEAL - ITA No. 999/Bang/2025 (Fictional) - Assessment Year 2022-23
Appellant: Mr. Arjun V. Shenoy, Udupi | Respondent: Income-tax Officer, Ward 1(1), Udupi
Appeal against the order of the CIT(A) dated 14.08.2025. Date of filing: 10.10.2025.

1. The learned CIT(A) erred in law and on facts in sustaining the addition of Rs. 25,00,000 under section 68 of the Income-tax Act, 1961 in respect of the unsecured loan received from Mr. Prakash R. Kamath.

2. The learned CIT(A) failed to appreciate that the identity of the lender, his creditworthiness and the genuineness of the transaction were duly established by the confirmation, the lender's NRO bank statement, receipt through banking channels and the books of account.

3. The learned CIT(A) erred in effectively requiring the appellant to prove the source of the source of the loan, when the proviso to section 68 relating to loans and borrowings, as amended by the Finance Act, 2022, applies only with effect from assessment year 2023-24.

4. The assessment was completed in violation of the principles of natural justice, since only five days were allowed to reply to the show cause notice and the request for time to obtain documents from the UAE was rejected.

5. Without prejudice, the learned CIT(A) erred in upholding the application of section 115BBE.

6. The appellant craves leave to add, alter, amend or withdraw any ground at or before the hearing.

Fictional document for training purposes.""",
]

SOF = [
    """# STATEMENT OF FACTS (FICTIONAL)
## Mr. Arjun V. Shenoy - Assessment Year 2022-23
1. The appellant is a resident individual carrying on business as proprietor of Shenoy Agro Traders, Udupi, dealing in agricultural produce. He maintains regular books of account.

2. In August 2021 the appellant decided to install a cold storage unit. His maternal uncle, Mr. Prakash R. Kamath, who has been employed in Dubai, UAE as a Senior Project Engineer with Gulf Meridian Engineering LLC (fictional), agreed to lend Rs. 25,00,000 free of interest.

3. The loan was received by NEFT from the lender's NRO savings account No. XXXX7702 with Konkan Coastal Bank Ltd., Mangaluru, into the appellant's current account No. XXXX4471 in two tranches: Rs. 15,00,000 on 10.08.2021 and Rs. 10,00,000 on 18.08.2021. On 21.08.2021 the appellant paid Rs. 22,40,000 by RTGS to Coastal Agro Machinery Pvt. Ltd. for the cold storage unit.

4. The loan is recorded in the books and is shown in the balance sheet as on 31.03.2022. The lender has confirmed the loan. The loan was outstanding as on the date of filing of the appeal.

5. The Assessing Officer added Rs. 25,00,000 under section 68 by order dated 27.12.2023. The learned CIT(A) sustained the addition by order dated 14.08.2025.""",
    """6. Chronology of events:
| Date | Event |
| 05.08.2021 | Inward remittance of AED 75,000 (Rs. 15,18,750) into lender's NRO account |
| 10.08.2021 | First tranche of Rs. 15,00,000 received by appellant |
| 16.08.2021 | Rs. 10,00,000 transferred into lender's NRO account from Mrs. Lata P. Kamath |
| 18.08.2021 | Second tranche of Rs. 10,00,000 received by appellant |
| 21.08.2021 | Rs. 22,40,000 paid for cold storage unit |
| 27.07.2022 | Return of income filed declaring Rs. 9,84,600 |
| 28.06.2023 | Notice under section 143(2) |
| 10.10.2023 | Notices under section 142(1) |
| 14.12.2023 | Show cause notice (reply due 19.12.2023) |
| 27.12.2023 | Assessment order - addition of Rs. 25,00,000 |
| 14.08.2025 | CIT(A) order - addition sustained |
| 10.10.2025 | Appeal filed before the Tribunal |

7. Mrs. Lata P. Kamath is the wife of the lender. The appellant has been informed that the sum of Rs. 10,00,000 represented proceeds of her fixed deposit. Documents relating to the lender's salary and overseas bank account were obtained only in November 2025 and are the subject of a separate application under Rule 29.

Fictional document for training purposes.""",
]

BANK = [
    """# KONKAN COASTAL BANK LTD. (FICTIONAL BANK)
## STATEMENT OF ACCOUNT - CURRENT ACCOUNT No. XXXX4471
Account holder: Arjun V. Shenoy (Shenoy Agro Traders), Udupi Branch
Period: 01.08.2021 to 31.08.2021
| Date | Particulars | Debit (Rs.) | Credit (Rs.) | Balance (Rs.) |
| 01.08.2021 | Opening balance | | | 3,42,115.60 |
| 03.08.2021 | NEFT-CR Malpe Fisheries Co-op (sales) | | 1,86,400.00 | 5,28,515.60 |
| 07.08.2021 | GST payment challan | 18,640.00 | | 5,09,875.60 |
| 10.08.2021 | NEFT-CR PRAKASH R KAMATH NRO XXXX7702 LOAN | | 15,00,000.00 | 20,09,875.60 |
| 12.08.2021 | CHQ 004512 Sri Durga Transport | 42,300.00 | | 19,67,575.60 |
| 18.08.2021 | NEFT-CR PRAKASH R KAMATH NRO XXXX7702 LOAN | | 10,00,000.00 | 29,67,575.60 |
| 21.08.2021 | RTGS-DR Coastal Agro Machinery Pvt Ltd | 22,40,000.00 | | 7,27,575.60 |
| 28.08.2021 | NEFT-CR Karavali Spices (sales) | | 96,250.00 | 8,23,825.60 |
| 31.08.2021 | Service charges incl. GST | 590.00 | | 8,23,235.60 |
| 31.08.2021 | Closing balance | | | 8,23,235.60 |

Total credits from the lender during the month: two NEFT credits aggregating Rs. 25,00,000.
This is a computer-generated FICTIONAL statement for training purposes only.""",
]

LEDGER = [
    """# SHENOY AGRO TRADERS, UDUPI (FICTIONAL)
## LEDGER ACCOUNT: PRAKASH R. KAMATH - UNSECURED LOAN (INTEREST FREE)
Financial Year 2021-22 (Assessment Year 2022-23)
| Date | Particulars | Debit (Rs.) | Credit (Rs.) | Balance (Rs.) |
| 10.08.2021 | By Konkan Coastal Bank A/c XXXX4471 (NEFT) | | 15,00,000.00 | 15,00,000.00 Cr |
| 18.08.2021 | By Konkan Coastal Bank A/c XXXX4471 (NEFT) | | 10,00,000.00 | 25,00,000.00 Cr |
| 31.03.2022 | To Balance carried down | 25,00,000.00 | | - |

No interest has been credited, as the loan is interest free. Balance as on 31.03.2022: Rs. 25,00,000 Cr.
Certified true extract from the books of account (fictional).""",
]

CONFIRMATION = [
    """# CONFIRMATION OF ACCOUNT (FICTIONAL)
To: Mr. Arjun V. Shenoy, Proprietor, Shenoy Agro Traders, Udupi
Period: 01.04.2021 to 31.03.2022

I, Prakash R. Kamath, residing at Flat 1204, Al Noor Residency, Dubai, UAE (fictional address), holder of Indian passport No. Z0000000 (fictional), confirm that I have advanced an interest-free loan of Rs. 25,00,000 (Rupees Twenty-Five Lakh only) to you in two instalments, Rs. 15,00,000 on 10.08.2021 and Rs. 10,00,000 on 18.08.2021, by NEFT from my NRO savings account No. XXXX7702 with Konkan Coastal Bank Ltd., Mangaluru.

The balance due to me as on 31.03.2022 is Rs. 25,00,000. I am a non-resident and do not have taxable income in India; hence I do not hold a PAN. I am employed as Senior Project Engineer with Gulf Meridian Engineering LLC, Dubai (fictional).

Date: 15.04.2022 | Place: Dubai
Sd/- Prakash R. Kamath (fictional signatory)""",
]

SUBMISSIONS = [
    """# WRITTEN SUBMISSIONS ON BEHALF OF THE APPELLANT (FICTIONAL)
## ITA No. 999/Bang/2025 - Mr. Arjun V. Shenoy - AY 2022-23
1. Identity: The lender is the appellant's maternal uncle. His passport, UAE residence visa and NRO account KYC are on record (Paper Book pages 4 and 5). The CIT(A) has accepted identity (CIT(A) order, para 4.1).

2. Genuineness: The loan was received through banking channels in two tranches of Rs. 15,00,000 on 10.08.2021 and Rs. 10,00,000 on 18.08.2021 (Paper Book page 3), recorded in the books (page 2), confirmed by the lender (page 4) and utilised on 21.08.2021 for purchase of a cold storage unit for Rs. 22,40,000, which appears in the balance sheet (page 8). The transaction has commercial substance.

3. Creditworthiness: The first tranche is directly traceable to an inward remittance of AED 75,000 (Rs. 15,18,750) on 05.08.2021 into the lender's NRO account (page 6). The lender draws a salary of AED 22,500 per month (additional evidence, page 10) and his UAE bank statement shows the remittance out of his salary savings (page 11).""",
    """4. Source of the second tranche: The sum of Rs. 10,00,000 was transferred to the lender by his wife, Mrs. Lata P. Kamath, out of the maturity proceeds of her fixed deposit (affidavit at page 12). The appellant submits that the proviso to section 68, as it applies to loans and borrowings, was introduced by the Finance Act, 2022 with effect from assessment year 2023-24, and therefore the appellant was not required to explain the source of the source for assessment year 2022-23.

5. Natural justice: The show cause notice dated 14.12.2023 allowed only five days, and the request for time to obtain documents from the UAE was not considered.

6. Section 115BBE: Without prejudice, since the loan stands explained, section 115BBE has no application.

7. Additional evidence: The appellant has filed an application under Rule 29 of the Income Tax (Appellate Tribunal) Rules, 1963 for admission of the documents at pages 10 to 12, which go to the root of the matter.

8. Authorities: No judicial precedent is relied upon in these written submissions. The appellant seeks liberty to file copies of authorities, if any, with the leave of the Hon'ble Bench.

Prayer: The addition of Rs. 25,00,000 may be deleted. In the alternative, the matter may be restored to the Assessing Officer for verification of the additional evidence.
Filed by: CA Manjunath M. Hegde, Authorised Representative (fictional filing for simulation)""",
]

RULE29 = [
    """# APPLICATION UNDER RULE 29 OF THE INCOME TAX (APPELLATE TRIBUNAL) RULES, 1963 (FICTIONAL)
## For admission of additional evidence - ITA No. 999/Bang/2025 - AY 2022-23
Date: 05.12.2025

1. The appellant respectfully prays for admission of the following documents as additional evidence:
(a) Salary certificate of Mr. Prakash R. Kamath issued by Gulf Meridian Engineering LLC, Dubai (Paper Book page 10);
(b) Statement of the lender's account with Desert Pearl Bank PJSC, Dubai for July and August 2021 (Paper Book page 11);
(c) Affidavit of Mrs. Lata P. Kamath dated 20.11.2025 regarding the transfer of Rs. 10,00,000 (Paper Book page 12).

2. Reasons why the documents could not be produced earlier: The lender resides in the UAE. The show cause notice allowed only five days and the request for time was not considered. The documents were obtained only in November 2025 when the lender visited India. The appellant was not legally advised to file an application under Rule 46A before the CIT(A).

3. Relevance: The documents go to the root of the matter, namely the creditworthiness of the lender, and are necessary to enable the Hon'ble Tribunal to pass orders. No new case is sought to be made out.""",
    """4. Limitations acknowledged: The bank statement of Mrs. Lata P. Kamath and the fixed deposit maturity advice have not yet been obtained, as the bank has stated that records older than four years require a separate request. The appellant undertakes to produce them if directed.

5. Prayer: The additional evidence may be admitted and the appeal decided on merits; in the alternative, the matter may be restored to the file of the Assessing Officer for verification.

Filed by: CA Manjunath M. Hegde, Authorised Representative (fictional filing for simulation)
Fictional document for training purposes.""",
]

PAPER_BOOK = [
    """# PAPER BOOK ON BEHALF OF THE APPELLANT (FICTIONAL)
## ITA No. 999/Bang/2025 - Mr. Arjun V. Shenoy v. ITO, Ward 1(1), Udupi - AY 2022-23
INDEX
| Page | Document | Filed before |
| 1 | Index | - |
| 2 | Ledger account of Prakash R. Kamath in the appellant's books, FY 2021-22 | AO |
| 3 | Appellant's bank statement, current account XXXX4471, August 2021 | AO |
| 4 | Confirmation of account by the lender dated 15.04.2022 | AO |
| 5 | Identity documents of the lender (passport, UAE residence visa, NRO KYC) | AO |
| 6 | Lender's NRO account statement XXXX7702, August 2021 | AO |
| 7 | Appellant's reply to show cause notice dated 19.12.2023 | AO |
| 8 | Balance sheet of the appellant as on 31.03.2022 (extract) | AO |
| 9 | Acknowledgement of return and computation of income, AY 2022-23 | AO |
| 10 | Salary certificate of the lender (ADDITIONAL EVIDENCE - Rule 29) | New |
| 11 | Lender's UAE bank statement, July-August 2021 (ADDITIONAL EVIDENCE - Rule 29) | New |
| 12 | Affidavit of Mrs. Lata P. Kamath dated 20.11.2025 (ADDITIONAL EVIDENCE - Rule 29) | New |

Certified that the documents at pages 2 to 9 were before the lower authorities. Documents at pages 10 to 12 are the subject of the application under Rule 29.
CA Manjunath M. Hegde, Authorised Representative""",
    LEDGER[0].replace("# SHENOY", "# PAPER BOOK PAGE 2\n# SHENOY"),
    BANK[0].replace("# KONKAN", "# PAPER BOOK PAGE 3\n# KONKAN"),
    CONFIRMATION[0].replace("# CONFIRMATION", "# PAPER BOOK PAGE 4\n# CONFIRMATION"),
    """# PAPER BOOK PAGE 5
## IDENTITY DOCUMENTS OF THE LENDER (PARTICULARS - FICTIONAL)
Name: Prakash Raghavendra Kamath | Date of birth: 12.03.1969 | Nationality: Indian
Indian passport No.: Z0000000 (fictional) | Valid till: 18.05.2030
UAE residence visa: Employment visa, sponsor Gulf Meridian Engineering LLC (fictional), valid 2020-2023
Bank KYC: NRO savings account No. XXXX7702, Konkan Coastal Bank Ltd., Mangaluru Branch; customer category: Non-Resident Indian; KYC verified on 03.02.2019.
Relationship to appellant: maternal uncle.

(Copies of the actual documents are represented by these particulars in this fictional training paper book.)""",
    """# PAPER BOOK PAGE 6
## KONKAN COASTAL BANK LTD. (FICTIONAL) - NRO SAVINGS ACCOUNT No. XXXX7702
Account holder: Prakash R. Kamath (Non-Resident) | Period: 01.08.2021 to 31.08.2021
| Date | Particulars | Debit (Rs.) | Credit (Rs.) | Balance (Rs.) |
| 01.08.2021 | Opening balance | | | 42,316.00 |
| 05.08.2021 | INWARD REMITTANCE AED 75,000 @ 20.25 DESERT PEARL BANK PJSC DUBAI | | 15,18,750.00 | 15,61,066.00 |
| 10.08.2021 | NEFT-DR ARJUN V SHENOY XXXX4471 | 15,00,000.00 | | 61,066.00 |
| 16.08.2021 | TRF FROM SB XXXX2290 LATA P KAMATH | | 10,00,000.00 | 10,61,066.00 |
| 18.08.2021 | NEFT-DR ARJUN V SHENOY XXXX4471 | 10,00,000.00 | | 61,066.00 |
| 31.08.2021 | Interest credit | | 512.00 | 61,578.00 |
Fictional statement for training purposes.""",
    """# PAPER BOOK PAGE 7
## REPLY TO SHOW CAUSE NOTICE DATED 14.12.2023 (FILED ON 19.12.2023) (FICTIONAL)
1. The loan of Rs. 25,00,000 was received from my maternal uncle, Mr. Prakash R. Kamath, through banking channels in two tranches of Rs. 15,00,000 and Rs. 10,00,000. His confirmation and my bank statement are already on record.
2. I enclose the lender's NRO account statement for August 2021. The first tranche came from his salary remittance from Dubai. The second tranche was given to him by his wife from her savings.
3. The lender is presently in Dubai. Kindly grant three weeks' time to obtain his salary certificate and overseas bank statement.
Arjun V. Shenoy""",
    """# PAPER BOOK PAGE 8
## SHENOY AGRO TRADERS - BALANCE SHEET AS ON 31.03.2022 (EXTRACT, FICTIONAL)
| Liabilities | Rs. | Assets | Rs. |
| Capital account | 18,62,410 | Cold storage unit (purchased 21.08.2021) | 22,40,000 |
| Unsecured loan - Prakash R. Kamath | 25,00,000 | Other fixed assets | 6,18,300 |
| Sundry creditors | 7,14,880 | Stock in trade | 14,26,540 |
| | | Sundry debtors | 5,72,210 |
| | | Bank and cash | 2,20,240 |
| Total | 50,77,290 | Total | 50,77,290 |""",
    """# PAPER BOOK PAGE 9
## ACKNOWLEDGEMENT OF RETURN AND COMPUTATION OF INCOME - AY 2022-23 (FICTIONAL)
Return filed under section 139(1) on 27.07.2022 | Acknowledgement No.: FICT-2022-0000001
| Head | Rs. |
| Profits and gains of business (Shenoy Agro Traders) | 10,34,600 |
| Less: Deduction under Chapter VI-A (section 80C) | 50,000 |
| Total income | 9,84,600 |""",
    """# PAPER BOOK PAGE 10 - ADDITIONAL EVIDENCE (RULE 29)
## SALARY CERTIFICATE (FICTIONAL)
Gulf Meridian Engineering LLC, Dubai, UAE (fictional company)
Date: 10.11.2025
This is to certify that Mr. Prakash Raghavendra Kamath, holder of Indian passport No. Z0000000 (fictional), has been employed with us as Senior Project Engineer since 01.06.2014. His monthly salary during the calendar year 2021 was AED 22,500 (basic AED 14,000; housing AED 6,000; other allowances AED 2,500), credited to his account with Desert Pearl Bank PJSC, Dubai.
This certificate is issued at the request of the employee.
For Gulf Meridian Engineering LLC - HR Manager (fictional)""",
    """# PAPER BOOK PAGE 11 - ADDITIONAL EVIDENCE (RULE 29)
## DESERT PEARL BANK PJSC, DUBAI (FICTIONAL) - ACCOUNT OF PRAKASH R. KAMATH
Period: 01.07.2021 to 31.08.2021 (amounts in AED)
| Date | Particulars | Debit | Credit | Balance |
| 01.07.2021 | Opening balance | | | 68,940.00 |
| 28.07.2021 | Salary - Gulf Meridian Engineering LLC | | 22,500.00 | 91,440.00 |
| 30.07.2021 | Card payments and living expenses | 4,100.00 | | 87,340.00 |
| 04.08.2021 | Outward remittance to India - NRO XXXX7702 | 75,000.00 | | 12,340.00 |
| 28.08.2021 | Salary - Gulf Meridian Engineering LLC | | 22,500.00 | 34,840.00 |
| 31.08.2021 | Closing balance | | | 34,840.00 |
Fictional statement for training purposes.""",
    """# PAPER BOOK PAGE 12 - ADDITIONAL EVIDENCE (RULE 29)
## AFFIDAVIT OF MRS. LATA P. KAMATH (FICTIONAL)
I, Lata P. Kamath, wife of Mr. Prakash R. Kamath, residing at Mangaluru, do solemnly affirm as under:
1. I hold savings account No. XXXX2290 with Konkan Coastal Bank Ltd., Mangaluru.
2. On 16.08.2021 I transferred Rs. 10,00,000 from my savings account to the NRO account of my husband out of the maturity proceeds of a fixed deposit held by me, so that he could lend the amount to our nephew, Mr. Arjun V. Shenoy.
3. The fixed deposit was created out of my savings and gifts received by me over the years.
Note: No copy of the fixed deposit receipt, maturity advice or the statement of account No. XXXX2290 is annexed to this affidavit.
Deponent: Lata P. Kamath (fictional) | Date: 20.11.2025 | Place: Mangaluru""",
]

DEMO_FILES = [
    ("01_Assessment_Order.pdf", "Assessment order", AO_ORDER),
    ("02_CIT_Appeals_Order.pdf", "CIT(A) order", CITA_ORDER),
    ("03_Grounds_of_Appeal.pdf", "Grounds of appeal", GROUNDS),
    ("04_Statement_of_Facts.pdf", "Statement of facts", SOF),
    ("05_Bank_Statement.pdf", "Bank statement", BANK),
    ("06_Ledger_Account.pdf", "Ledger account", LEDGER),
    ("07_Loan_Confirmation.pdf", "Loan confirmation", CONFIRMATION),
    ("08_Written_Submissions.pdf", "Written submissions", SUBMISSIONS),
    ("09_Rule29_Additional_Evidence_Application.pdf", "Additional evidence application", RULE29),
    ("10_Paper_Book.pdf", "Paper book", PAPER_BOOK),
]


# ---------------------------------------------------------------------------
# PDF generation with ReportLab
# ---------------------------------------------------------------------------

def _build_pdf(path: str, pages: list[str]):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=styles["Normal"], fontName="Times-Roman", fontSize=10.5,
                          leading=14, alignment=TA_JUSTIFY, spaceAfter=5)
    h1 = ParagraphStyle("h1", parent=body, fontName="Times-Bold", fontSize=12.5, alignment=TA_CENTER,
                        spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=body, fontName="Times-Bold", fontSize=11, alignment=TA_CENTER,
                        spaceAfter=8)
    cell = ParagraphStyle("c", parent=body, fontSize=8.8, leading=11, alignment=0, spaceAfter=0)

    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#8B2635"))
        canvas.setFont("Helvetica-Bold", 8)
        canvas.drawCentredString(A4[0] / 2, A4[1] - 12 * mm, BANNER)
        canvas.setFillColor(colors.grey)
        canvas.setFont("Helvetica", 8)
        canvas.drawCentredString(A4[0] / 2, 10 * mm, f"Page {doc.page}  |  {BANNER}")
        canvas.restoreState()

    story = []
    for pi, page in enumerate(pages):
        table_rows = []

        def flush_table():
            if table_rows:
                ncol = max(len(r) for r in table_rows)
                data = [[Paragraph(c, cell) for c in r + [""] * (ncol - len(r))] for r in table_rows]
                t = Table(data, repeatRows=1, hAlign="CENTER")
                t.setStyle(TableStyle([
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8E2D0")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]))
                story.append(t)
                story.append(Spacer(1, 6))
                table_rows.clear()

        for line in page.split("\n"):
            s = line.strip()
            if s.startswith("|"):
                table_rows.append([c.strip() for c in s.strip("|").split("|")])
                continue
            flush_table()
            if not s:
                story.append(Spacer(1, 4))
            elif s.startswith("## "):
                story.append(Paragraph(s[3:], h2))
            elif s.startswith("# "):
                story.append(Paragraph(s[2:], h1))
            else:
                story.append(Paragraph(s.replace("&", "&amp;"), body))
        flush_table()
        if pi < len(pages) - 1:
            story.append(PageBreak())
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=20 * mm, bottomMargin=18 * mm,
                            title=os.path.basename(path), author="NyayaSim fictional demo")
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)


def generate_demo_documents(force: bool = False) -> list[str]:
    os.makedirs(DEMO_DIR, exist_ok=True)
    created = []
    for name, _cat, pages in DEMO_FILES:
        path = os.path.join(DEMO_DIR, name)
        if force or not os.path.exists(path):
            _build_pdf(path, pages)
            created.append(path)
    return created


def demo_documents() -> list[tuple[str, str, bytes]]:
    """Return (filename, category, bytes) for every demo PDF, generating them if missing."""
    generate_demo_documents()
    out = []
    for name, cat, _pages in DEMO_FILES:
        with open(os.path.join(DEMO_DIR, name), "rb") as fh:
            out.append((name, cat, fh.read()))
    return out


# ---------------------------------------------------------------------------
# OFFLINE DEMONSTRATION MODE (pre-written, rule-based; NOT AI)
# ---------------------------------------------------------------------------

OFFLINE_LABEL = "OFFLINE DEMONSTRATION MODE - pre-written rule-based response, not AI-generated"


def offline_brief() -> dict:
    return {
        "assessee_name": "Mr. Arjun V. Shenoy (fictional)",
        "assessment_year": "2022-23",
        "appeal_number": "ITA No. 999/Bang/2025 (Fictional)",
        "bench": "Bengaluru 'B' Bench (Simulated)",
        "appellant": "Mr. Arjun V. Shenoy",
        "respondent": "Income-tax Officer, Ward 1(1), Udupi",
        "jurisdictional_high_court": "High Court of Karnataka",
        "applicable_statute": "Income-tax Act, 1961 (AY 2022-23 precedes the commencement of the Income-tax Act, 2025 on 1 April 2026).",
        "relevant_provisions": [
            {"section": "68", "description": "Unexplained cash credits - identity, creditworthiness, genuineness", "source": "01_Assessment_Order.pdf | 2"},
            {"section": "115BBE", "description": "Special rate on income referred to in section 68", "source": "01_Assessment_Order.pdf | 2"},
            {"section": "Rule 29, ITAT Rules", "description": "Admission of additional evidence before the Tribunal", "source": "09_Rule29_Additional_Evidence_Application.pdf | 1"},
        ],
        "background": "The assessee, a trader maintaining books, received an interest-free loan of Rs. 25,00,000 from his maternal uncle in Dubai in two NEFT credits from the lender's NRO account and used it to buy a cold storage unit. The AO added the loan under section 68; the CIT(A) sustained the addition.",
        "chronology": [
            {"date": "05.08.2021", "event": "Inward remittance AED 75,000 (Rs. 15,18,750) into lender's NRO account", "source": "10_Paper_Book.pdf | 6"},
            {"date": "10.08.2021", "event": "Rs. 15,00,000 credited to assessee", "source": "05_Bank_Statement.pdf | 1"},
            {"date": "16.08.2021", "event": "Rs. 10,00,000 from Mrs. Lata P. Kamath into lender's NRO account", "source": "10_Paper_Book.pdf | 6"},
            {"date": "18.08.2021", "event": "Rs. 10,00,000 credited to assessee", "source": "05_Bank_Statement.pdf | 1"},
            {"date": "27.12.2023", "event": "Assessment order - addition Rs. 25,00,000", "source": "01_Assessment_Order.pdf | 1"},
            {"date": "14.08.2025", "event": "CIT(A) sustains addition", "source": "02_CIT_Appeals_Order.pdf | 3"},
        ],
        "disputed_additions": [
            {"sno": 1, "section": "68 r.w.s. 115BBE", "nature": "Unsecured loan from Prakash R. Kamath treated as unexplained cash credit",
             "amount": 2500000, "ao_reasoning": "No PAN; NRO balance only Rs. 42,316; Rs. 10 lakh from wife unexplained; interest-free, no repayment",
             "cita_finding": "Identity accepted; creditworthiness and genuineness not proved; no Rule 46A application",
             "status": "Sustained by CIT(A) - in appeal"},
        ],
        "grounds_of_appeal": [{"number": i + 1, "ground": g} for i, g in enumerate([
            "CIT(A) erred in sustaining addition of Rs. 25,00,000 under section 68",
            "Identity, creditworthiness and genuineness were established",
            "Source of source not required for loans for AY 2022-23 (proviso amended by Finance Act 2022 w.e.f. AY 2023-24)",
            "Violation of natural justice - five days to reply to show cause notice",
            "Without prejudice, section 115BBE not applicable",
        ])],
        "ao_reasoning": "Identity, creditworthiness and genuineness not established; funds routed through lender's account immediately before transfer.",
        "cita_findings": "Identity accepted; creditworthiness and genuineness not established; natural justice ground rejected.",
        "assessee_contentions": ["Banking channel, books, confirmation", "First tranche traceable to AED 75,000 remittance",
                                 "Salary of AED 22,500 per month (additional evidence)", "Source of source not required for AY 2022-23",
                                 "Funds used for cold storage unit"],
        "revenue_contentions": ["Lender's account had only Rs. 42,316", "Rs. 10 lakh from wife unexplained",
                                "Interest-free, no agreement, no repayment", "Additional evidence available earlier"],
        "evidence_available": [
            {"item": "Bank statement showing two credits", "source": "05_Bank_Statement.pdf | 1"},
            {"item": "Ledger account", "source": "06_Ledger_Account.pdf | 1"},
            {"item": "Loan confirmation", "source": "07_Loan_Confirmation.pdf | 1"},
            {"item": "Lender's NRO statement", "source": "10_Paper_Book.pdf | 6"},
            {"item": "Salary certificate (additional)", "source": "10_Paper_Book.pdf | 10"},
            {"item": "UAE bank statement (additional)", "source": "10_Paper_Book.pdf | 11"},
            {"item": "Affidavit of Mrs. Lata P. Kamath (additional)", "source": "10_Paper_Book.pdf | 12"},
        ],
        "missing_evidence": ["Bank statement of Mrs. Lata P. Kamath (XXXX2290)", "Fixed deposit maturity advice",
                             "Loan agreement", "Evidence of repayment"],
        "factual_inconsistencies": ["None material in the record; note the NRO (not NRE) account."],
        "legal_issues": ["Discharge of onus under section 68 for a non-resident relative's loan",
                         "Applicability of source-of-source requirement for AY 2022-23",
                         "Admission of additional evidence under Rule 29"],
        "procedural_issues": ["Five-day show cause notice; request for time not granted",
                              "No Rule 46A application before CIT(A)"],
        "key_facts": [
            {"fact": "Two credits of Rs. 15,00,000 (10.08.2021) and Rs. 10,00,000 (18.08.2021)", "status": "Established fact", "source": "05_Bank_Statement.pdf | 1"},
            {"fact": "Rs. 10,00,000 came from proceeds of wife's fixed deposit", "status": "Submission", "source": "10_Paper_Book.pdf | 12"},
            {"fact": "Lender's account used as conduit", "status": "Finding of lower authority", "source": "01_Assessment_Order.pdf | 2"},
        ],
    }


def _has(text: str, *words) -> bool:
    low = text.lower()
    return any(w in low for w in words)


def _ref(check_item) -> str:
    ev = check_item.get("evidence") or []
    if ev:
        return f"{ev[0]['document']}, page {ev[0]['page']}"
    return "the bank statement on record"


def offline_turn(hearing, action, text, check, speaker, stage, evidence_ref) -> dict:
    """Rule-based response that still reacts to what the AR actually said."""
    used = {e["text"][:60] for e in hearing["transcript"] if e["role"] in ("bench", "dr")}
    refs = []

    def pick(options):
        for o in options:
            if o[:60] not in used:
                return o
        return options[-1]

    # 1. Contradiction caught by the deterministic checker
    if check.get("contradictions"):
        c = check["contradictions"][0]
        refs = [{"document": e["document"], "page": e["page"]} for e in c["evidence"][:2]]
        if c["rule_id"] == "lender_account_type":
            resp = (f"Mr. Hegde, you referred to the lender's NRE account. The statement at {_ref(c)} is of an "
                    "NRO savings account, No. XXXX7702. The distinction matters, because the credits that an NRE "
                    "account may receive are restricted. Would you kindly clarify which account the loan came from?")
        else:
            resp = (f"Mr. Hegde, you have just submitted that \"{c['quote'][:160].rstrip('.')}\". However, the bank statement at "
                    f"{_ref(c)} reflects two separate credits: Rs. 15,00,000 on 10 August 2021 and Rs. 10,00,000 on "
                    "18 August 2021. Would you kindly reconcile your submission with the evidence placed before us?")
        return {"speaker": "Accountant Member", "response": resp, "hearing_stage": "Evidence examination",
                "source_references": refs, "requires_response": True, "previous_question_answered": False,
                "contradiction_raised": True, "pending_question": "Reconcile the statement with the bank record"}

    # 2. Correction of an earlier contradiction
    corrected = [c for c in hearing["contradictions"] if c["status"] == "corrected" and not c["acknowledged"]]
    if corrected:
        c = corrected[0]
        refs = [{"document": e["document"], "page": e["page"]} for e in c["evidence"][:1]]
        return {"speaker": "Accountant Member",
                "response": ("We note the correction, Mr. Hegde. The record indeed shows two credits, Rs. 15,00,000 "
                             "on 10 August 2021 and Rs. 10,00,000 on 18 August 2021, and the earlier statement stands "
                             "corrected. Now, the second credit reached the lender's NRO account from Mrs. Lata P. "
                             "Kamath only on 16 August 2021. Is her bank statement or the fixed deposit maturity "
                             "advice on record?"),
                "hearing_stage": "Evidence examination", "source_references": refs, "requires_response": True,
                "correction_acknowledged": True, "pending_question": "Evidence of the source of the second tranche"}

    # 3. Presentation of evidence
    if action == "evidence" and evidence_ref:
        page_no = evidence_ref["page"]
        doc = evidence_ref["document"]
        refs = [{"document": doc, "page": page_no}]
        comments = {
            10: "It shows a monthly salary of AED 22,500. That supports the lender's general capacity, but the "
                "certificate is dated November 2025 and was not before the lower authorities. Why was it not produced earlier?",
            11: "It shows an outward remittance of AED 75,000 on 4 August 2021 from an account funded by salary credits. "
                "That would explain the first tranche. What explains the second tranche of Rs. 10,00,000?",
            12: "It is an affidavit of the lender's wife. It speaks of a fixed deposit, but no maturity advice or bank "
                "statement is annexed. On what basis should we accept the source of Rs. 10,00,000?",
            6: "It shows an opening balance of only Rs. 42,316, a remittance of Rs. 15,18,750 on 5 August and a transfer "
               "of Rs. 10,00,000 from Mrs. Lata P. Kamath on 16 August. Each credit left the account within days. How do you meet the conduit finding?",
            3: "It shows two NEFT credits of Rs. 15,00,000 and Rs. 10,00,000 and an RTGS payment of Rs. 22,40,000 on 21 August. "
               "Is the cold storage unit reflected in the balance sheet?",
        }
        body = comments.get(page_no) if "paper" in doc.lower() else None
        if body is None:
            body = "It is noted. What precisely does this page establish on identity, creditworthiness or genuineness?"
        return {"speaker": "Accountant Member", "response": f"We have perused {doc}, page {page_no}. {body}",
                "hearing_stage": "Evidence examination", "source_references": refs, "requires_response": True,
                "pending_question": body.split(". ")[-1]}

    # 4. Conclusion
    if action == "conclude":
        open_c = [c for c in hearing["contradictions"] if c["status"] == "open"]
        if open_c and not hearing["final_clarification_asked"]:
            return {"speaker": "Judicial Member",
                    "response": ("Before we close, Mr. Hegde, one clarification. Earlier you described the receipt "
                                 "differently from the bank statement, which shows two credits of Rs. 15,00,000 and "
                                 "Rs. 10,00,000. Do you wish to correct that statement for the record?"),
                    "reserve_for_orders": False, "requires_response": True,
                    "pending_question": "Correct the earlier statement on the remittances"}
        return {"speaker": "Judicial Member",
                "response": "Thank you, Mr. Hegde. Thank you, learned DR. Heard both sides. Order reserved.",
                "reserve_for_orders": True, "requires_response": False}

    # 5. Departmental Representative
    if speaker == "Departmental Representative":
        resp = ("With the permission of the Honourable Bench, the Revenue supports the orders of the lower authorities. "
                "The lender's NRO account had barely Rs. 42,316 at the start of August 2021. Of the Rs. 25 lakh, Rs. 10 lakh "
                "came from the lender's wife two days before it was passed on, and her capacity has never been shown; the "
                "affidavit is self-serving and annexes no bank record. The loan is interest-free, without an agreement, and "
                "remains unpaid. The additional evidence was available all along, so Rule 29 is not satisfied. The Revenue "
                "fairly accepts that identity is not in serious doubt and that the first tranche is traceable to a foreign "
                "inward remittance, but the second tranche remains unexplained.")
        if _has(text, "source of source", "proviso", "2023-24", "finance act"):
            resp += (" As regards the amended proviso, the Revenue's case does not rest on the source of the source; it "
                     "rests on the creditworthiness of the lender himself, which the assessee must still prove.")
        return {"speaker": "Departmental Representative", "response": resp, "hearing_stage": "Revenue's arguments",
                "source_references": [{"document": "10_Paper_Book.pdf", "page": 6}], "requires_response": True,
                "pending_question": "Reply to the DR's objections"}

    # 6. Clarification
    if action == "clarification":
        return {"speaker": speaker,
                "response": ("Mr. Hegde, the Bench wishes to understand, with reference to the documents, how the lender "
                             "came to have Rs. 25 lakh in August 2021, and in particular the source of the second credit "
                             "of Rs. 10 lakh. Please address that with page references."),
                "requires_response": True}

    # 7. Bench questions chosen by topic of the AR's submission
    jm = []
    if _has(text, "source of source", "proviso", "finance act", "2023-24"):
        jm.append("You contend that the requirement to explain the source of the source does not apply to loans for "
                  "this assessment year. Even so, does that relieve the assessee of proving the creditworthiness of the "
                  "lender himself, when Rs. 10 lakh reached his account only two days before it was transferred?")
    if _has(text, "rule 29", "additional evidence", "salary certificate", "affidavit"):
        jm.append("These documents were not before the Assessing Officer or the CIT(A). Under Rule 29 the Tribunal admits "
                  "additional evidence only in limited circumstances. What prevented their production earlier, and why "
                  "should we not simply restore the matter to the Assessing Officer?")
    if _has(text, "natural justice", "five days", "opportunity", "time-barr"):
        jm.append("The CIT(A) records that notices under section 142(1) were issued from October 2023. How then was the "
                  "assessee denied a reasonable opportunity merely because the show cause notice allowed five days?")
    if _has(text, "115bbe"):
        jm.append("Is there any independent argument on section 115BBE, or does that ground stand or fall with the main ground?")
    jm += ["Mr. Hegde, section 68 places the initial onus on the assessee. Which of the three ingredients, identity, "
           "creditworthiness and genuineness, do you say the lower authorities wrongly found not established, and on what material?",
           "Mr. Hegde, the learned DR accepts identity and the traceability of the first tranche. Please confine your reply "
           "to the second tranche of Rs. 10 lakh and the admissibility of the additional evidence.",
           "Thank you, Mr. Hegde. Is there anything further? You may make your final submissions."]
    am = []
    if _has(text, "lata", "wife", "fixed deposit", "10 lakh", "second"):
        am.append("The second credit of Rs. 10,00,000 came into the lender's NRO account on 16 August 2021 from the "
                  "account of Mrs. Lata P. Kamath. The affidavit speaks of a fixed deposit, but is the maturity advice or "
                  "her bank statement on record?")
    if _has(text, "cold storage", "machinery", "utilis", "utiliz", "purchase"):
        am.append("The bank statement shows an RTGS payment of Rs. 22,40,000 on 21 August 2021 to Coastal Agro Machinery. "
                  "Is the asset reflected in the balance sheet, and how does the utilisation assist you on genuineness?")
    if _has(text, "salary", "aed", "dubai", "remittance", "uae"):
        am.append("The inward remittance of AED 75,000, equal to Rs. 15,18,750, on 5 August 2021 broadly explains the "
                  "first transfer. Where is the evidence that it came from the lender's own salary savings?")
    am += ["Mr. Hegde, please take us through the movement of funds. The lender's NRO account shows an opening balance "
           "of only Rs. 42,316 on 1 August 2021. What was the source of the credits then transferred to the assessee?",
           "The loan is interest-free and, on the record, remains unpaid. Has any part been repaid since, and through what channel?"]
    if hearing["dr_spoken"] and stage in ("Rejoinder", "Final submissions"):
        resp = pick(jm[-2:] if stage == "Rejoinder" else jm[-1:])
        speaker = "Judicial Member"
    elif speaker == "Accountant Member":
        resp = pick(am)
    else:
        resp = pick(jm)
        speaker = "Judicial Member"
    note = ""
    if check.get("consistent"):
        note = "We note that the submission accords with the bank record. "
    return {"speaker": speaker, "response": note + resp, "hearing_stage": stage, "source_references": refs,
            "requires_response": True, "previous_question_answered": True, "pending_question": resp.split(". ")[-1]}


def offline_order(hearing, case, brief) -> dict:
    ar_lines = [e["text"] for e in hearing["transcript"] if e["role"] == "ar"]
    dr_lines = [e["text"] for e in hearing["transcript"] if e["role"] == "dr"]
    return {
        "bench_title": "IN THE INCOME TAX APPELLATE TRIBUNAL (SIMULATED) - BENGALURU 'B' BENCH",
        "appeal_line": f"{case.get('appeal_number')} | Assessment Year {case.get('assessment_year')}",
        "appellant": case.get("appellant", ""), "respondent": case.get("respondent", ""),
        "appearances": {"assessee": "CA Manjunath M. Hegde, Authorised Representative",
                        "revenue": "Departmental Representative (simulated)"},
        "background": "This appeal by the assessee is directed against the order of the learned CIT(A) dated 14.08.2025 "
                      "sustaining an addition of Rs. 25,00,000 under section 68 of the Income-tax Act, 1961.",
        "grounds": [g["ground"] for g in brief.get("grounds_of_appeal", [])],
        "brief_facts": "The assessee received an interest-free loan of Rs. 25,00,000 from his maternal uncle residing in "
                       "Dubai, in two credits of Rs. 15,00,000 on 10.08.2021 and Rs. 10,00,000 on 18.08.2021 from the "
                       "lender's NRO account (05_Bank_Statement.pdf, page 1), and utilised it to purchase a cold storage unit.",
        "ao_findings": "The AO held that identity, creditworthiness and genuineness were not established and that the "
                       "lender's account was used as a conduit.",
        "cita_findings": "The CIT(A) accepted identity but held that creditworthiness and genuineness were not proved.",
        "ar_submissions": "The learned AR submitted, inter alia: " + " ".join(f"\"{t[:220]}\"" for t in ar_lines[:4]),
        "dr_submissions": ("The learned DR submitted: " + " ".join(f"\"{t[:300]}\"" for t in dr_lines[:2]))
        if dr_lines else "The learned DR relied on the orders of the lower authorities.",
        "evidence_considered": ["05_Bank_Statement.pdf, page 1 - two NEFT credits",
                                "10_Paper_Book.pdf, page 6 - lender's NRO statement",
                                "10_Paper_Book.pdf, pages 10-12 - additional evidence under Rule 29"],
        "discussion": ("We have heard both sides and perused the record. Identity of the lender stands accepted by the "
                       "CIT(A).\n\nAs regards the first credit of Rs. 15,00,000, the lender's NRO statement shows an inward "
                       "remittance of AED 75,000 on 05.08.2021, and the additional evidence (salary certificate and UAE bank "
                       "statement) goes to the root of the matter. In the interest of justice we admit it under Rule 29. "
                       "Since it has not been examined by the Assessing Officer, its verification is necessary.\n\nAs "
                       "regards the second credit of Rs. 10,00,000, the only material is an affidavit of the lender's wife "
                       "without any bank record. Whether the creditworthiness of the lender is established for this credit "
                       "requires verification of the fixed deposit and the account of Mrs. Lata P. Kamath.\n\nThe question "
                       "whether the source of the source was required for assessment year 2022-23 is left open; further "
                       "legal research or professional verification is required."),
        "ground_wise": [{"ground": "Grounds 1-3 - addition under section 68", "finding": "Additional evidence admitted; verification required",
                         "decision": "Restored"},
                        {"ground": "Ground 4 - natural justice", "finding": "Rendered academic by restoration", "decision": "Academic"},
                        {"ground": "Ground 5 - section 115BBE", "finding": "Consequential", "decision": "Restored"}],
        "outcome": "Matter restored for further verification",
        "operative_conclusion": "The matter is restored to the file of the Assessing Officer to verify the additional evidence "
                                "and decide afresh after giving the assessee a reasonable opportunity. The appeal is allowed "
                                "for statistical purposes.",
        "unverified_points": ["Effective date of the amendment to the proviso to section 68 for loans - verify from the Finance Act, 2022."],
        "offline": True,
    }


def offline_scorecard(hearing) -> dict:
    """Transparent heuristic scoring used only in offline mode."""
    ar = [e for e in hearing["transcript"] if e["role"] == "ar"]
    text = " ".join(e["text"] for e in ar).lower()
    law_terms = ["section 68", "identity", "creditworth", "genuine", "rule 29", "proviso", "115bbe", "natural justice", "onus"]
    fact_terms = ["15", "10", "nro", "aed", "cold storage", "lata", "salary", "remittance"]
    etiquette = ["honourable", "hon'ble", "with respect", "kindly", "may it please", "humbly", "respectfully"]
    law = min(20, 4 + 2 * sum(t in text for t in law_terms))
    facts = min(20, 6 + 2 * sum(t in text for t in fact_terms))
    open_c = [c for c in hearing["contradictions"] if c["status"] == "open"]
    fixed = [c for c in hearing["contradictions"] if c["status"] == "corrected"]
    facts = max(0, facts - 5 * len(open_c) - 2 * len(fixed))
    evidence = min(15, 5 + 4 * len(hearing["evidence_presented"]))
    rebut = min(15, 5 + (5 if any(e.get("stage") in ("Rejoinder", "Final submissions") for e in ar) else 0)
                + (3 if "dr" in text or "revenue" in text else 0))
    words = len(text.split()) / max(1, len(ar))
    comm = 8 if 25 <= words <= 180 else 6
    etq = min(5, 2 + sum(t in text for t in etiquette))
    criteria = [
        {"name": "Knowledge and application of law", "max": 20, "score": law, "applicable": True,
         "reason": "Heuristic: legal concepts referred to in the submissions.", "transcript_refs": []},
        {"name": "Command over facts", "max": 20, "score": facts, "applicable": True,
         "reason": "Heuristic: factual particulars cited; deductions for contradictions with the record.", "transcript_refs": [c["quote"] for c in hearing["contradictions"]]},
        {"name": "Evidence presentation", "max": 15, "score": evidence, "applicable": True,
         "reason": f"{len(hearing['evidence_presented'])} document page(s) formally presented.", "transcript_refs": []},
        {"name": "Use of judicial precedents", "max": 15, "score": 0, "applicable": False,
         "reason": "No judicial precedent is part of the demonstration record, so this criterion is not applicable and the total is normalised.", "transcript_refs": []},
        {"name": "Rebuttal effectiveness", "max": 15, "score": rebut, "applicable": True,
         "reason": "Heuristic: whether a rejoinder to the Revenue was made.", "transcript_refs": []},
        {"name": "Communication and clarity", "max": 10, "score": comm, "applicable": True,
         "reason": f"Average of {words:.0f} words per submission.", "transcript_refs": []},
        {"name": "Courtroom etiquette", "max": 5, "score": etq, "applicable": True,
         "reason": "Heuristic: forms of address used.", "transcript_refs": []},
    ]
    return {
        "criteria": criteria,
        "strengths": ["Submissions recorded in the hearing were addressed to the Bench."] +
                     (["Corrected the factual error when confronted with the bank statement."] if fixed else []),
        "weaknesses": (["A statement conflicted with the bank statement."] if hearing["contradictions"] else []) +
                      (["No document page was formally presented."] if not hearing["evidence_presented"] else []),
        "missed_arguments": [t for t in ["Rule 29 admissibility", "creditworthiness of the lender (salary, remittance)",
                                         "utilisation for the cold storage unit"]
                             if not any(k in text for k in {"Rule 29 admissibility": ["rule 29"],
                                                              "creditworthiness of the lender (salary, remittance)": ["salary", "aed"],
                                                              "utilisation for the cold storage unit": ["cold storage"]}[t])],
        "factual_errors": [], "unanswered_questions": [q["question"] for q in hearing["open_questions"] if not q["answered"]],
        "evidence_improvements": ["Present page 6 of the paper book (NRO statement) together with page 11 (UAE statement) to trace the first tranche."],
        "suggestions": ["Open with the two credits and their dates, with page references.",
                        "Address the second tranche directly and offer to produce Mrs. Kamath's bank statement."],
        "better_answers": [{
            "question": "Reconcile your submission with the bank statement showing two credits.",
            "user_response": hearing["contradictions"][0]["quote"] if hearing["contradictions"] else "(not asked)",
            "weakness": "The statement did not match the record.",
            "improved_response": "I stand corrected, Your Honours. The loan was received in two NEFT credits, Rs. 15,00,000 on "
                                 "10 August 2021 and Rs. 10,00,000 on 18 August 2021, as shown at page 3 of the paper book."}],
        "summary": "Offline heuristic evaluation. Connect the Gemini API for a reasoned AI evaluation.",
        "offline": True,
    }


def offline_pressure() -> dict:
    return {
        "bench_questions": [
            {"question": "What was the source of the Rs. 10 lakh credited to the lender's account on 16.08.2021?", "asked_by": "Accountant Member", "why_it_matters": "Creditworthiness of the lender for the second tranche."},
            {"question": "Why were the salary certificate and UAE statement not produced before the AO or CIT(A)?", "asked_by": "Judicial Member", "why_it_matters": "Rule 29 admissibility."},
            {"question": "Does the prospective amendment to the proviso to section 68 relieve you of proving the lender's own creditworthiness?", "asked_by": "Judicial Member", "why_it_matters": "Scope of onus under section 68."},
            {"question": "Has any part of the loan been repaid?", "asked_by": "Accountant Member", "why_it_matters": "Genuineness."},
        ],
        "weaknesses": [
            {"issue": "Second tranche supported only by an affidavit", "severity": "Critical", "explanation": "No bank record or FD advice of Mrs. Kamath.", "remedy": "Obtain her bank statement and FD maturity advice.", "source": "10_Paper_Book.pdf | 12"},
            {"issue": "Additional evidence not filed before lower authorities", "severity": "High", "explanation": "Revenue will oppose admission.", "remedy": "Explain the cause; seek restoration in the alternative.", "source": "09_Rule29_Additional_Evidence_Application.pdf | 1"},
            {"issue": "Interest-free loan, no agreement, no repayment", "severity": "Moderate", "explanation": "Weighs on genuineness.", "remedy": "Rely on the family relationship and utilisation for a business asset.", "source": "01_Assessment_Order.pdf | 2"},
            {"issue": "Natural justice ground", "severity": "Low", "explanation": "Notices under section 142(1) were issued from October 2023.", "remedy": "Use it as support for restoration rather than as a main ground.", "source": "02_CIT_Appeals_Order.pdf | 2"},
        ],
        "revenue_objections": ["Conduit pattern of credits", "Self-serving affidavit", "Rule 29 conditions not met"],
        "missing_evidence": ["Mrs. Lata P. Kamath's bank statement", "FD maturity advice", "Loan agreement"],
        "contradictions": ["None in the record; beware of calling the account 'NRE'."],
        "unsupported_propositions": ["Any judicial precedent: none is on record - further legal research or professional verification is required."],
        "strengthening_suggestions": ["Trace the first tranche through pages 6 and 11", "Offer restoration for the second tranche"],
        "overall_assessment": "Strong on the first tranche; vulnerable on the second. Offline pre-written analysis.",
        "offline": True,
    }


if __name__ == "__main__":
    files = generate_demo_documents(force=True)
    print(f"Generated {len(files)} fictional demonstration PDFs in {DEMO_DIR}")
