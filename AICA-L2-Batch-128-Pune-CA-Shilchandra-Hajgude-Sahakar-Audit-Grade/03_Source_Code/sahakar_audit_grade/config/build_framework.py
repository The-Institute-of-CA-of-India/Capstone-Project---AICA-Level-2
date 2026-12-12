"""
Builds config/framework_camelsc_ucb_2005.json

Source: "Urban Co-op. Banks Marksheet" used by statutory auditors of urban
co-operative banks in Maharashtra for audit classification under Rule 69(9)
of the MCS Rules, 1961 (CAMELSC model, norms applicable from FY 2004-05).

Every parameter carries:
  tier   : "computed"  -> marks proposed from financial inputs (Tier 1)
           "evidence"  -> fact that can be verified from records; AI may propose (Tier 2)
           "judgement" -> professional judgement only; auditor must score + justify (Tier 3)
  kind   : "band"  -> mutually exclusive bands, one is chosen
           "scale" -> 0..max continuous score
           "choice"-> fixed options (e.g. yes/no, all/half/none)
Band marks given as [low, high]; a single value is written as [v, v].
"""
import json, os

def band(label, mn, mx, marks, note=None, min_incl=False, max_incl=True):
    """Default boundary rule follows the marksheet's dominant wording 'Above X and upto Y': min exclusive, max inclusive.
    Pass min_incl / max_incl explicitly where the wording differs ('X and above', 'Below X', 'Less than X')."""
    d = {"label": label, "min": mn, "max": mx, "marks": marks if isinstance(marks, list) else [marks, marks],
         "min_incl": bool(min_incl), "max_incl": bool(max_incl)}
    if note: d["note"] = note
    return d

def choice(label, marks):
    return {"label": label, "marks": marks}

def P(pid, title, max_marks, tier, kind, **kw):
    d = {"id": pid, "title": title, "max": max_marks, "tier": tier, "kind": kind}
    d.update(kw)
    return d

# ---------------------------------------------------------------- CAPITAL ADEQUACY
capital = {
  "code": "C", "name": "Capital Adequacy", "weight": 0.12, "max": 100,
  "groups": [
    {"title": "(i) CRAR", "parameters": [
      P("C1", "CRAR vs Minimum Required Level (MRL)", 60, "computed", "band",
        metric="crar_pct", metric_label="CRAR %", better="higher", relative_to="mrl_pct",
        bands=[
          band("(a) More than 3% above MRL", "mrl+3", None, [60, 60], min_incl=False),
          band("(b) MRL and upto 3% above MRL", "mrl", "mrl+3", [41, 59], min_incl=True, max_incl=True),
          band("(c) 75% of MRL and upto less than MRL", "mrl*0.75", "mrl", [26, 40], min_incl=True, max_incl=False),
          band("(d) Less than 75% of MRL and upto 50%", "mrl*0.5", "mrl*0.75", [11, 25], min_incl=True, max_incl=False),
          band("(e) Below 50% of MRL", 0, "mrl*0.5", [0, 10], min_incl=True, max_incl=False),
          band("Negative CRAR", None, 0, [0, 0], max_incl=False),
        ])]},
    {"title": "(ii) Quality of Capital", "parameters": [
      P("C2A", "(A) Ratio of Tier I to Tier II capital", 4, "computed", "band",
        metric="tier1_to_tier2", metric_label="Tier I : Tier II (x)", better="higher",
        bands=[band("i) Above 1.5:1", 1.5, None, 4), band("ii) Above 1.25:1 and upto 1.5:1", 1.25, 1.5, 2),
               band("iii) Less than 1.25:1", None, 1.25, 1)]),
      P("C2B", "(B) General provision in excess of 1.25% of risk weighted assets", 6, "computed", "band",
        metric="general_provision_pct_rwa", metric_label="General provision as % of RWA", better="higher",
        bands=[band("(b) Above 3% of RWAs", 3.0, None, 6), band("(a) Excess provision above 1.25% and upto 3% of RWAs", 1.25, 3.0, 3),
               band("No excess provision (upto 1.25% of RWAs)", None, 1.25, 0)])]},
    {"title": "(iii) Ability to augment capital funds", "parameters": [
      P("C3A", "(A) Bank's track record in adherence to share linking to borrowing", 2, "evidence", "scale",
        evidence_hint="Loan policy / bye-law share-linking norm (e.g. 2.5%/5% of borrowing); sample of loan accounts vs share ledger."),
      P("C3B", "(B) Ability to plough back profit to reserves over and above statutory limit", 8, "computed", "band",
        metric="plough_back_pct", metric_label="% of balance net profit ploughed back to reserves", better="higher",
        bands=[band("i) Over 80% of the balance net profit", 80, None, 8), band("ii) Between 60% and 80%", 60, 80, [6.1, 7.9]),
               band("iii) Between 41% and 60%", 40, 60, [4.1, 6]), band("iv) Upto 40% of the balance net profit", None, 40, 4)])]},
    {"title": "(iv) Asset growth and its risk profile", "parameters": [
      P("C4A", "(A) Growth in risk weighted assets vis-a-vis capital funds", 10, "computed", "band",
        metric="capital_growth_minus_rwa_growth_pp", metric_label="Capital-funds growth minus RWA growth (percentage points)", better="higher",
        bands=[band("(a) Growth in capital funds is greater than that in risk weighted assets", 1.0, None, 10, min_incl=True),
               band("(b) Growth in capital funds and RWA are more or less equal (within +/-1 pp)", -1.0, 1.0, 6, min_incl=True, max_incl=False),
               band("(c) Growth in capital funds is less than in RWA (difference upto 6 pp)", -6.0, -1.0, 2, min_incl=True, max_incl=False),
               band("(c) Difference in growth rates more than 6% - no marks", None, -6.0, 0, max_incl=False)],
        note="The marksheet gives no numeric tolerance for 'more or less equal'; the tool uses +/-1 percentage point (configurable, flagged for CA verification)."),
      P("C4B", "(B) Networth - impairment in net owned funds", 10, "computed", "band",
        metric="now_impairment_pct", metric_label="Impairment in net owned funds %", better="lower",
        bands=[band("i) No impairment in net owned funds", None, 0, 10, max_incl=True), band("ii) Impairment upto 10%", 0, 10, [6, 9]),
               band("iii) Impairment between 11% to 20%", 10, 20, [3, 5]), band("iv) Impairment 21% to 24%", 20, 25, [1, 2], max_incl=False),
               band("v) Impairment 25% and above", 25, None, 0, min_incl=True)])]},
  ]}

# ---------------------------------------------------------------- ASSET QUALITY
def scale(pid, title, mx, tier, hint=None):
    d = P(pid, title, mx, tier, "scale")
    if hint: d["evidence_hint"] = hint
    return d

asset = {
  "code": "A", "name": "Asset Quality", "weight": 0.20, "max": 100,
  "groups": [
    {"title": "(i) % of Net NPAs to Net Advances", "parameters": [
      P("A1", "% of Net NPAs to Net Advances", 40, "computed", "band",
        metric="net_npa_pct", metric_label="Net NPA / Net Advances %", better="lower",
        bands=[band("Net NPA nil or negative (fully provided)", None, 0.0, 40, max_incl=False), band("(a) 0% to 4%", 0.0, 4.0, [25, 40], min_incl=True), band("(b) 4.1% to 6%", 4.0, 6.0, [17, 24]),
               band("(c) 6.1% to 8%", 6.0, 8.0, [9, 16]), band("(d) 8.1% to 10%", 8.0, 10.0, [1, 8]),
               band("(f) Above 10%", 10.0, None, 0)])]},
    {"title": "(ii) Demonstrated ability to administer and collect NPAs", "parameters": [
      P("A2", "Recovery / up-gradation of NPAs during the year as % of NPAs at the beginning of the year (incl. interest)", 15, "computed", "band",
        metric="npa_recovery_pct", metric_label="NPA recovery % of opening NPA", better="higher",
        bands=[band("(a) Above 30%", 30, None, 15), band("(b) Above 20% but upto 30%", 20, 30, [9, 14]),
               band("(c) Above 10% but upto 20%", 10, 20, [3, 8]), band("(d) Upto 10%", None, 10, 2)])]},
    {"title": "(iii) Advances portfolio - (A) Adequacy of loan policy", "parameters": [
      scale("A3A1", "(a) Written loan policy duly approved by the Board; date of last review; coverage of delegation, working-capital assessment, borrower rating, pricing", 2, "evidence",
            "Board-approved loan policy; board minutes recording annual review."),
      scale("A3A2", "(b) Reporting structure for transgression over sanctioned limits and remedial measures", 2, "judgement"),
      scale("A3A3", "(c) Special appraisal and review mechanism for exposure to sensitive sectors", 2, "judgement"),
      scale("A3A4", "(d) Procedures for monitoring unduly large exposure to a sector / region / individual / group", 2, "judgement"),
      scale("A3A5", "(e) Policy contains no feature not in agreement with RBI guidelines / directives", 2, "evidence",
            "Compare policy clauses with RBI Master Directions for UCBs (exposure, priority sector, gold loan LTV)."),
    ]},
    {"title": "(iii) Advances portfolio - (B) Management of credit portfolio", "parameters": [
      scale("A3B1", "(a) Quality of credit portfolio and its review mechanism", 2, "judgement"),
      scale("A3B2", "(b) Quality of appraisal, supervision and control", 2, "judgement"),
      scale("A3B3", "(c) Adherence to RBI directive on advances to directors and their relatives", 2, "evidence",
            "Directors' declaration of relatives; loan ledger search; RBI prohibition on director loans (other than against own deposits/LIC)."),
      scale("A3B4", "(d) Adherence to exposure norms (single / group borrower limit, sensitive sectors)", 2, "evidence",
            "Top-20 borrower list vs 15% / 25% of Tier-I capital; real-estate & capital-market exposure caps."),
      scale("A3B5", "(e) Early warning system to prevent fresh loans / TODs to potential NPAs; effectiveness", 2, "judgement"),
    ]},
    {"title": "(iv) Investment portfolio", "parameters": [
      scale("A4A1", "(A)(a) Written investment policy; quality; date of last review", 2, "evidence", "Board-approved investment policy; review minute."),
      scale("A4A2", "(A)(b) Policy is in compliance with RBI guidelines", 3, "evidence", "Compare with RBI Master Direction - Investments by UCBs."),
      scale("A4B1", "(B)(a) Quality and review mechanism", 1, "judgement"),
      P("A4B2", "(B)(b) Ratio of non-performing investments to non-SLR investments", 1, "computed", "band",
        metric="npi_pct_non_slr", metric_label="NPI as % of non-SLR investments", better="lower",
        bands=[band("Nil non-performing investments", None, 0, 1), band("NPI upto 5% of non-SLR", 0, 5, 0.5), band("NPI above 5% of non-SLR", 5, None, 0)],
        note="Marksheet gives 1 mark; sub-bands are a tool default and may be overridden."),
      scale("A4B3", "(B)(c) Laid-down policy is followed in managing investments", 2, "judgement"),
      scale("A4B4", "(B)(d) Compliance with internal-control guidelines", 2, "judgement"),
      scale("A4B5", "(B)(e) Compliance with concurrent audit", 2, "evidence", "Concurrent audit reports covering treasury; compliance submitted."),
      scale("A4B6", "(B)(f) Adherence to classification / accounting / valuation standards (HTM/AFS/HFT, IDR)", 2, "judgement"),
    ]},
    {"title": "(v) Adequacy of provision", "parameters": [
      scale("A5A", "(a) RBI instructions on income recognition, asset classification & provisioning followed properly", 3, "evidence",
            "IRAC working; NPA statement; sample of accounts; interest de-recognition on NPAs."),
      P("A5B", "(b) Provisions adequate for NPAs, value impairment in investments and other assets", 5, "computed", "band",
        metric="provision_adequacy_pct", metric_label="Provision Adequacy Ratio (provision held as % of provision required under IRAC)", better="higher",
        bands=[band("Full adequacy (100% or more)", 100, None, 5, min_incl=True), band("90% to <100%", 90, 100, 4, min_incl=True, max_incl=False),
               band("75% to <90%", 75, 90, 3, min_incl=True, max_incl=False), band("50% to <75%", 50, 75, 2, min_incl=True, max_incl=False),
               band("Below 50%", None, 50, 0, max_incl=False)],
        note="Sub-bands are a tool default; the marksheet gives 5 marks for adequacy. 'Provision Adequacy Ratio' is distinct from the conventional Provision Coverage Ratio (provisions / gross NPA)."),
      P("A5C", "(c) Under-statement of liabilities (if yes, no marks)", 2, "evidence", "choice",
        options=[choice("No under-statement of liabilities found", 2), choice("Under-statement of liabilities found", 0)],
        evidence_hint="Interest accrued on deposits, OIR vs interest receivable on NPAs, unreconciled suspense, contingent liabilities."),
    ]},
  ]}

# ---------------------------------------------------------------- MANAGEMENT
management = {
  "code": "M", "name": "Management", "weight": 0.12, "max": 100,
  "groups": [
    {"title": "(i) Board of Directors - (a) Quality and composition of the Board", "parameters": [
      scale("M1A1", "(i) Academic / professional qualifications of Board members in finance, accountancy, banking", 5, "judgement"),
      scale("M1A2", "(ii) Degree of cohesiveness in the Board", 5, "judgement"),
      scale("M1A3", "(iii) Integrity of members of the Board", 5, "judgement")]},
    {"title": "(i) Board of Directors - (b) Quality of corporate governance", "parameters": [
      scale("M1B1", "(i) Conduct of the Board", 5, "judgement"),
      scale("M1B2", "(ii) Adherence to Dos and Don'ts prescribed to the Board by RBI", 10, "judgement")]},
    {"title": "(i) Board of Directors - (c) Initiatives taken by the Board", "parameters": [
      scale("M1C1", "(i) Improving customer service, introduction of new products", 5, "judgement"),
      scale("M1C2", "(ii) Transparent recruitment policy", 5, "evidence", "Recruitment policy approved; departmental permission for recruitment."),
      scale("M1C3", "(iii) Special initiative taken to recover core NPAs", 5, "judgement")]},
    {"title": "(ii) Chief Executive Officer and senior functionaries", "parameters": [
      scale("M2A", "(a) Qualifications, experience and technical competence of CEO", 2, "evidence", "CEO fit-and-proper criteria per RBI (graduate + CAIIB/CA/MBA etc.)."),
      scale("M2B", "(b) Qualifications, experience and technical competence of senior officers / branch managers", 2, "judgement"),
      scale("M2C", "(c) Leadership, administrative and timely decision-making ability, integrity, innovativeness", 3, "judgement"),
      scale("M2D", "(d) Degree of integrity / commitment of CEO and senior officers to the institution", 5, "judgement"),
      scale("M2E", "(e) Ability of senior management to solve problems quickly; promptness in responses to the Board", 5, "judgement"),
      scale("M2F", "(f) Quality, depth and timeliness of review notes to the Board as per the prescribed calendar of reviews", 5, "evidence", "Board agenda vs RBI calendar of reviews (NPA, investments, ALM, frauds, customer service, housekeeping)."),
      scale("M2G", "(g) Effectiveness in laying down policies and overseeing regulatory / internal compliance", 3, "judgement"),
      scale("M2H", "(h) Delegation of powers to lower-level functionaries", 3, "judgement"),
      scale("M2I", "(i) Quality and effectiveness of control exercised by HO / CEO over branches", 3, "judgement"),
      scale("M2J", "(j) Degree of exercise of delegated authority", 4, "judgement"),
      scale("M2K", "(k) Training and effective use of modern management tools", 3, "judgement"),
      scale("M2L", "(l) Quality of industrial relations and discipline", 2, "judgement")]},
    {"title": "(iii) Functioning of various committees at HO", "parameters": [
      scale("M3A", "(a) Credit Committee", 5, "evidence", "Committee constitution, minutes, frequency, matters placed."),
      scale("M3B", "(b) Investment Committee", 5, "evidence", "Committee constitution, minutes, frequency."),
      scale("M3C", "(c) Other committees (Audit, ALCO, Recovery, IT, Customer service)", 5, "evidence", "Constitution and minutes of other committees.")]},
  ]}

# ---------------------------------------------------------------- EARNINGS
earnings = {
  "code": "E", "name": "Earning Appraisal", "weight": 0.16, "max": 100,
  "groups": [
    {"title": "(i) Return on average total assets / earning assets", "parameters": [
      P("E1A", "(a) Return on average total assets (Net profit / average total assets)", 10, "computed", "band",
        metric="roa_pct", metric_label="Return on average total assets %", better="higher",
        bands=[band("i) Above 1%", 1.0, None, 10), band("ii) Above 0.80% and upto 1%", 0.8, 1.0, [7, 8]),
               band("iii) Above 0.20% and upto 0.80%", 0.2, 0.8, [3, 6]), band("iv) Upto 0.20%", None, 0.2, 2)]),
      P("E1B", "(b) Return on average earning assets", 5, "computed", "band",
        metric="roea_pct", metric_label="Return on average earning assets %", better="higher",
        bands=[band("(a) Above 1.25%", 1.25, None, 5), band("(b) Above 0.90% and upto 1.25%", 0.9, 1.25, [1.4, 3]),
               band("(c) Above 0.25% and upto 0.90%", 0.25, 0.9, [2, 3]), band("(d) Upto 0.25%", None, 0.25, 1)],
        note="Band marks reproduced as printed in the marksheet (3-1.4 / 2-3); auditor may override.")]},
    {"title": "(ii) Return on average owned funds", "parameters": [
      P("E2", "Return on average owned funds", 40, "computed", "band",
        metric="roof_pct", metric_label="Net profit / average owned funds %", better="higher",
        bands=[band("i) Above 20%", 20, None, 40), band("ii) Above 15% and upto 20%", 15, 20, [26, 39]),
               band("iii) Above 5% and upto 15%", 5, 15, [6, 25]), band("iv) Upto 5%", None, 5, 5)])]},
    {"title": "(iii) Net interest margin", "parameters": [
      P("E3", "Net interest margin (NII / average earning assets)", 10, "computed", "band",
        metric="nim_pct", metric_label="NIM %", better="higher",
        bands=[band("(a) Above 3.5%", 3.5, None, 10), band("(b) Above 3% and upto 3.5%", 3.0, 3.5, [7, 8]),
               band("(c) Above 2.5% and upto 3%", 2.5, 3.0, [3, 6]), band("(d) Upto 2.5%", None, 2.5, 2)])]},
    {"title": "(iv) Ratio of non-interest income to non-interest expenses", "parameters": [
      P("E4", "Non-interest income / non-interest expenses", 5, "computed", "band",
        metric="non_int_income_to_non_int_exp_pct", metric_label="Non-interest income as % of non-interest expenses", better="higher",
        bands=[band("i) Above 60%", 60, None, 5), band("ii) Above 40% and upto 60%", 40, 60, [3, 4]),
               band("iii) Above 20% and upto 40%", 20, 40, [1, 1.2]), band("iv) Upto 20%", None, 20, 1)])]},
    {"title": "(v) Ratio of retained earnings to net profit", "parameters": [
      P("E5", "Retained earnings / net profit", 10, "computed", "band",
        metric="retained_earnings_pct", metric_label="Retained earnings as % of net profit", better="higher",
        bands=[band("(a) Above 75%", 75, None, 10), band("(b) Above 50% and upto 75%", 50, 75, [6, 8]),
               band("(c) Above 25% and upto 50%", 25, 50, [4, 6]), band("(d) Upto 25%", None, 25, 2)])]},
    {"title": "(vi) Operating profit as % of average total assets", "parameters": [
      P("E6", "Operating profit (before provisions and tax) / average total assets", 5, "computed", "band",
        metric="op_profit_pct_avg_assets", metric_label="Operating profit % of average total assets", better="higher",
        bands=[band("(a) Above 2%", 2.0, None, 5), band("(b) Above 1.5% and upto 2%", 1.5, 2.0, [3, 4]),
               band("(c) Above 0.5% and upto 1.5%", 0.5, 1.5, [1, 1.2]), band("(d) Upto 0.5%", None, 0.5, 1)])]},
    {"title": "(vii) Cost-income ratio", "parameters": [
      P("E7", "Cost-income ratio (operating expenses / (NII + non-interest income))", 15, "computed", "band",
        metric="cost_income_pct", metric_label="Cost-income ratio %", better="lower",
        bands=[band("i) Upto 50%", None, 50, 15), band("ii) Above 50% and upto 70%", 50, 70, [9, 12]),
               band("iii) Above 70% and upto 75%", 70, 75, [4, 8]), band("iv) Above 75%", 75, None, 2)])]},
  ]}

# ---------------------------------------------------------------- LIQUIDITY
liquidity = {
  "code": "L", "name": "Liquidity Appraisal", "weight": 0.12, "max": 100,
  "groups": [
    {"title": "(i) Stock approach", "parameters": [
      P("L1A", "(A) Ratio of customer (primary) deposits to total deposits", 4, "computed", "band",
        metric="primary_deposit_pct", metric_label="Primary deposits % of total deposits", better="higher",
        bands=[band("(a) Above 80%", 80, None, 4), band("(b) Above 70% but upto 80%", 70, 80, [1.3, 2]),
               band("(c) Above 50% but upto 70%", 50, 70, [1, 1.2]), band("(d) Upto 50%", None, 50, 1)]),
      P("L1B", "(B) Ratio of net loans to customer (primary) deposits", 4, "computed", "band",
        metric="net_loans_to_primary_deposits_pct", metric_label="Net loans % of primary deposits", better="higher",
        bands=[band("(a) Above 50%", 50, None, 4), band("(b) Above 40% but upto 50%", 40, 50, [1.3, 2]), band("(c) Upto 40%", None, 40, 2)],
        note="Marks reproduced as printed in the marksheet."),
      P("L1C", "(C) Ratio of time deposits to total deposits", 4, "computed", "band",
        metric="time_deposit_pct", metric_label="Time deposits % of total deposits", better="lower",
        bands=[band("(a) Upto 40%", None, 40, 4), band("(b) Above 40% but upto 50%", 40, 50, [1.3, 2]), band("(c) Above 50%", 50, None, 2)]),
      P("L1D", "(D) Ratio of volatile liabilities (borrowings) to total assets", 4, "computed", "band",
        metric="volatile_liab_pct", metric_label="Borrowings % of total assets", better="lower",
        bands=[band("(a) Below 1%", None, 1.0, 4, max_incl=False), band("(b) 1% but upto 1.5%", 1.0, 1.5, [1.3, 2], min_incl=True),
               band("(c) Above 1.5% but upto 2%", 1.5, 2.0, [1, 1.2]), band("(d) Above 2%", 2.0, None, 1)]),
      P("L1E", "(E) Ratio of liquid assets to short-term liabilities", 4, "computed", "band",
        metric="liquid_assets_to_stl_pct", metric_label="Liquid assets % of short-term liabilities", better="higher",
        bands=[band("(a) Above 200%", 200, None, 4), band("(b) 100% and upto 200%", 100, 200, [2, 3], min_incl=True), band("(c) Below 100%", None, 100, 1, max_incl=False)]),
      P("L1F", "(F) Prime assets ratio (cash, inter-bank placements due within 30 days, liquid securities / total assets)", 5, "computed", "band",
        metric="prime_assets_pct", metric_label="Prime assets % of total assets", better="higher",
        bands=[band("(a) Above 35%", 35, None, 5), band("(b) Above 30% and upto 35%", 30, 35, [1.4, 3]),
               band("(c) Above 20% and upto 30%", 20, 30, [1.3, 2]), band("(d) Upto 20%", None, 20, 2)]),
      P("L1G", "(G) Market liabilities ratio (money-market deposit liabilities / total assets)", 5, "computed", "band",
        metric="market_liab_pct", metric_label="Market liabilities % of total assets", better="lower",
        bands=[band("(a) Below 20%", None, 20, 5, max_incl=False), band("(b) 20% and upto 30%", 20, 30, [1.4, 3], min_incl=True),
               band("(c) Above 30% and upto 40%", 30, 40, [1.3, 2]), band("(d) Above 40%", 40, None, 2)]),
    ]},
    {"title": "(ii) Flow approach", "parameters": [
      scale("L2A", "(a) Maturity mismatches in time bands vis-a-vis tolerance limits set by management; funding sources available", 20, "evidence",
            "Structural liquidity statement: negative cumulative mismatch in 1-14 day and 15-28 day buckets within 20% of outflows (RBI ALM guidelines)."),
      scale("L2B", "(b) Ability to meet a liquidity crisis with the present maturity structure", 10, "judgement")]},
    {"title": "(iii) Effectiveness of asset-liability management", "parameters": [
      scale("L3A", "(a) Asset Liability Committee - constitution and effectiveness", 3, "evidence", "ALCO constitution resolution; ALCO minutes and frequency."),
      scale("L3B", "(b) Whether the bank relies on asset management only to meet liquidity needs", 3, "judgement"),
      scale("L3C", "(c) Use and spread of IT", 3, "judgement"),
      scale("L3D", "(d) Over-dependence on call-money borrowings to maintain liquidity", 3, "judgement"),
      scale("L3E", "(e) Periodic measurement of average deposit outflows and their variance", 3, "judgement")]},
    {"title": "(iv) Compliance with CRR / SLR and investment in Government / approved securities", "parameters": [
      P("L4A", "(a) CRR / SLR maintenance", 10, "evidence", "choice",
        options=[choice("(i) No defaults", 10), choice("(ii) Technical defaults where no penalty has been imposed", 7),
                 choice("(iii) Defaults with penalty irrespective of number of occasions", 0)],
        evidence_hint="Fortnightly CRR/SLR returns; RBI penalty correspondence."),
      P("L4B", "(b) RBI prescription on investment in Government and other trustee securities", 5, "evidence", "choice",
        options=[choice("(i) Norms complied", 5), choice("(ii) Default irrespective of quantum", 0)],
        evidence_hint="SLR composition: minimum share of Government securities as prescribed by RBI.")]},
    {"title": "(v) Others", "parameters": [
      scale("L5A", "(a) Compliance with liquidity and borrowing policies and targeted liquidity level", 2, "judgement"),
      scale("L5B", "(b) Quality of liquid assets and their ready realisability", 2, "judgement"),
      scale("L5C", "(c) Asset-liability structure and quality of its management", 2, "judgement"),
      scale("L5D", "(d) Adequacy of interest-rate risk (and currency risk, if authorised dealer) management", 2, "judgement"),
      scale("L5E", "(e) Degree of reliance on costly short-term volatile sources of funds", 2, "judgement")]},
  ]}

# ---------------------------------------------------------------- SYSTEMS & CONTROL
systems = {
  "code": "S", "name": "Systems and Control", "weight": 0.08, "max": 100,
  "groups": [
    {"title": "(i) Effectiveness of Audit Committee / system", "parameters": [
      scale("S1A", "(a) Quality of decisions, implementation of directions, timeliness of follow-up and feedback", 6, "judgement"),
      scale("S1B", "(b) Effectiveness in improving the internal control mechanism", 4, "judgement")]},
    {"title": "(ii) Degree of compliance", "parameters": [
      scale("S2A", "(a) Effectiveness and timeliness of compliance to RBI inspection, statutory audit, concurrent audit and internal inspection reports", 5, "evidence",
            "Compliance reports submitted to RBI / auditors; pending observations list; Sec. 82 rectification report."),
      scale("S2B", "(b) Compliance with ALM guidelines", 5, "judgement")]},
    {"title": "(iii) Scope and coverage of internal inspection / audit", "parameters": [
      scale("S3A", "(a) Scope, coverage and review mechanism", 4, "judgement"),
      scale("S3B", "(b) Adherence to the prescribed periodicity", 2, "evidence", "Internal audit calendar vs reports actually issued."),
      scale("S3C", "(c) Quality of coverage", 4, "judgement"),
      scale("S3D", "(d) Timeliness and quality of compliance including closure of audit / inspection observations", 5, "judgement"),
      scale("S3E", "(e) Effectiveness of concurrent audit and EDP / IS audit", 5, "judgement")]},
    {"title": "(iv) Quality of MIS", "parameters": [
      scale("S4A", "(a) Adequacy, accuracy, timeliness, integrity and reliability of MIS / EDP system", 5, "judgement"),
      scale("S4B", "(b) Flow of information to management for decision making", 5, "judgement"),
      scale("S4C", "(c) Promptness, quality and accuracy of internal returns; their scrutiny and follow-up", 5, "judgement"),
      scale("S4D", "(d) Integrity, reliability and promptness of statutory and off-site returns to RBI", 5, "evidence", "OSS / XBRL return filing dates vs due dates; RBI reminders.")]},
    {"title": "(v) House-keeping", "parameters": [
      scale("S5A", "(a) Balancing of books and accuracy of system", 5, "judgement"),
      scale("S5B", "(b) Position of balancing of books vs previous inspection; overall pendency", 5, "judgement"),
      scale("S5C", "(c) Adequacy of systems for reconciliation of inter-bank and inter-branch accounts", 5, "judgement"),
      scale("S5D", "(d) Improvement in inter-branch / inter-bank / clearing differences vs previous inspection", 5, "judgement"),
      scale("S5E", "(e) Adjustment of entries in nominal / suspense accounts - progress vs previous inspection", 5, "judgement")]},
    {"title": "(vi) Fraud, vigilance, complaints, accountability", "parameters": [
      scale("S6A", "(a) Quality of internal control and vigilance; measures to safeguard assets and prevent frauds", 5, "judgement"),
      scale("S6B", "(b) System for corrective action including staff accountability and time taken for enquiries / penalties", 5, "judgement"),
      scale("S6C", "(c) System to handle complaints and grievances of customers / members", 5, "judgement")]},
  ]}

# ---------------------------------------------------------------- CO-OPERATION
coop = {
  "code": "O", "name": "Co-operation", "weight": 0.20, "max": 100,
  "deductions": [{"id": "O_DED_TRAINING", "title": "Less: 1/3rd of directors, employees and officers not trained during the year (as per I-B note)", "marks": 15,
                  "metric": "staff_training_shortfall", "tier": "evidence"}],
  "groups": [
    {"title": "I. Management - (A) Constitution of Board of Directors", "parameters": [
      P("O1A", "Board of Directors constituted as per the Maharashtra Co-operative Societies Act, 1960", 5, "evidence", "choice",
        options=[choice("i) Constituted as per MCS Act (incl. reserved seats, expert/functional directors, elections in time)", 5), choice("ii) Otherwise", 0)],
        evidence_hint="Election certificate from SCEA; bye-laws; Sec. 73AAA / 73CB compliance.")]},
    {"title": "I. Management - (B) Training of Board of Directors", "parameters": [
      P("O1B", "Proportion of directors properly trained (CAB, VAMNICOM, Vaikunth Mehta, YASHADA, federation programmes)", 6, "computed", "band",
        metric="directors_trained_pct", metric_label="% of directors trained", better="higher",
        bands=[band("i) All members trained", 100, None, 6, min_incl=True), band("ii) One half or more trained", 50, 100, 4, min_incl=True, max_incl=False),
               band("iii) Less than half trained", 0, 50, 2, min_incl=False, max_incl=False), band("iv) No member trained", None, 0, 0, max_incl=True)])]},
    {"title": "I. Management - (C) Expert directors", "parameters": [
      P("O1C", "Expert directors on the Board as per RBI directives", 4, "computed", "band",
        metric="expert_directors_count", metric_label="Number of expert directors", better="higher",
        bands=[band("i) Two expert directors", 2, None, 4, min_incl=True), band("ii) One expert director", 1, 2, 2, min_incl=True, max_incl=False), band("iii) No expert director", None, 1, 0, max_incl=False)])]},
    {"title": "I. Management - (D) Meetings of Board of Directors", "parameters": [
      P("O1D", "Frequency of Board meetings (at least one every month as per bye-laws)", 4, "computed", "band",
        metric="max_gap_months_without_board_meeting", metric_label="Longest run of months without a Board meeting", better="lower",
        bands=[band("i) At least one meeting every month", None, 0, 4, max_incl=True), band("ii) No meeting for one or two continuous months", 0, 2, 3),
               band("iii) No meeting for three continuous months", 2, 3, 2), band("iv) No meeting for more than three months", 3, None, 0)],
        note="A single month without a meeting is placed in band (ii) (the marksheet names only the two-month case); flagged for CA verification.")]},
    {"title": "I. Management - (E) to (K)", "parameters": [
      P("O1E", "(E) Minutes of Board meetings written up-to-date", 2, "evidence", "choice", options=[choice("i) Up-to-date", 2), choice("ii) Otherwise", 0)],
        evidence_hint="Minute book signed within the next meeting; no blank pages / back-dating."),
      P("O1F", "(F) Members' participation in transactions of meetings; observations and objections recorded", 2, "evidence", "choice",
        options=[choice("i) Recorded properly", 2), choice("ii) Otherwise", 0)]),
      P("O1G", "(G) Presence of directors (attendance at least one meeting every month)", 3, "computed", "band",
        metric="board_attendance_pct", metric_label="Average attendance % at Board meetings", better="higher",
        bands=[band("i) All members present", 100, None, 3, min_incl=True), band("ii) 3/4th of members present", 75, 100, 2, min_incl=True, max_incl=False),
               band("iii) 1/2 of members present", 50, 75, 1, min_incl=True, max_incl=False), band("iv) More than 1/2 not present", None, 50, 0, max_incl=False)]),
      P("O1H", "(H) Agenda of meetings sent to all members in time", 2, "evidence", "choice", options=[choice("i) Sent in time", 2), choice("ii) Otherwise", 0)]),
      P("O1I", "(I) Subjects discussed as per agenda; non-agenda items only with permission of Chair", 2, "evidence", "choice",
        options=[choice("i) Yes", 2), choice("ii) Otherwise", 0)]),
      P("O1J", "(J) Director participating in a subject of own interest", 3, "evidence", "choice",
        options=[choice("i) No such participation", 3), choice("ii) Interested director participated", 0)],
        evidence_hint="Minutes of items on loans / contracts involving directors or relatives."),
      P("O1K", "(K) Contribution to Maharashtra State Co-operative Banks' Association and Urban Banks' Federation paid in time", 3, "evidence", "choice",
        options=[choice("i) Paid in time", 3), choice("ii) Not paid / delayed", 0)], evidence_hint="Receipts; ledger of subscription / contribution.")]},
    {"title": "II. Members", "parameters": [
      P("O2A", "(A) Admission of members as per MCS Act, Rules and bye-laws", 3, "evidence", "choice", options=[choice("i) As per Act / Rules / bye-laws", 3), choice("ii) Otherwise", 0)]),
      P("O2B", "(B) Share certificates issued to members", 2, "evidence", "choice",
        options=[choice("i) Issued to all members", 2), choice("ii) Issued partly", 1), choice("iii) Not issued", 0)]),
      P("O2C", "(C) Share anamat (share suspense) - no long outstanding entries; applicants informed", 3, "evidence", "choice", options=[choice("i) Yes", 3), choice("ii) Otherwise", 0)]),
      P("O2D", "(D) Members' register maintained in Form 'I' and written properly", 3, "evidence", "choice", options=[choice("i) Yes", 3), choice("ii) Otherwise", 0)]),
      P("O2E", "(E) Nominations obtained from members", 2, "evidence", "choice",
        options=[choice("i) From all members", 2), choice("ii) Partly", 1), choice("iii) None", 0)]),
      P("O2F", "(F) List of members prepared in Form 'J'", 3, "evidence", "choice", options=[choice("i) Yes", 3), choice("ii) Otherwise", 0)])]},
    {"title": "III. Annual General Meeting", "parameters": [
      P("O3A", "(A) Holding of AGM within the period prescribed by the MCS Act (Sec. 75)", 3, "evidence", "choice",
        options=[choice("i) Held within the stipulated period", 3), choice("ii) Held within extended period with prior permission of Registrar", 2), choice("iii) Otherwise", 0)],
        evidence_hint="AGM notice and minutes; Registrar's extension order if any."),
      P("O3B", "(B) Agenda of AGM sent at the right time", 2, "evidence", "choice", options=[choice("i) Yes", 2), choice("ii) Otherwise", 0)]),
      P("O3C", "(C) Quorum fulfilled", 2, "evidence", "choice", options=[choice("i) Yes", 2), choice("ii) Otherwise", 0)]),
      P("O3D", "(D) All subjects transacted as per MCS Act; minutes written", 2, "evidence", "choice", options=[choice("i) Yes", 2), choice("ii) Otherwise", 0)])]},
    {"title": "IV. Recruitment, establishment and backlog", "parameters": [
      P("O4A", "(A) Recruitment during the year as per departmental procedure with prior permission", 2, "evidence", "choice",
        options=[choice("i) Procedure followed / no recruitment", 2), choice("ii) Otherwise", 0)]),
      P("O4B", "(B) SC / ST / NT / OBC backlog filled (if backlog exists - no marks)", 2, "evidence", "choice",
        options=[choice("i) No backlog / backlog filled", 2), choice("ii) Backlog exists", 0)])]},
    {"title": "V. Provisions of MCS Act, Rules and bye-laws", "parameters": [
      scale("O5", "Observations on compliance with provisions of MCS Act, Rules and bye-laws", 5, "judgement")]},
    {"title": "VI. Cost of management to working capital", "parameters": [
      P("O6", "Cost of management as % of working capital", 5, "computed", "band",
        metric="cost_of_mgmt_pct_wc", metric_label="Cost of management % of working capital", better="lower",
        bands=[band("i) Upto 1%", None, 1.0, 5), band("ii) Above 1% to 1.5%", 1.0, 1.5, 3), band("iii) Above 1.5% to 2.5%", 1.5, 2.5, 2), band("iv) Above 2.5%", 2.5, None, 0)])]},
    {"title": "VII. Calculation and distribution of net profit; computerisation", "parameters": [
      scale("O7A1", "(A)(i) All provisions made as per Sec. 65 before arriving at net profit", 5, "evidence", "Provision schedule: BDDR, standard assets, IDR, depreciation, gratuity, leave, OIR."),
      scale("O7A2", "(A)(ii) Net profit distributed as per MCS Act (Sec. 66 reserve fund 25%, Sec. 68 education fund, dividend ceiling, Sec. 69)", 5, "evidence", "AGM resolution on appropriation; reserve fund transfer entries."),
      P("O7B", "(B) Computerisation of Head Office and branches", 5, "computed", "band",
        metric="branches_computerised_pct", metric_label="% of branches computerised (HO assumed computerised)", better="higher",
        bands=[band("i) HO and 100% branches", 100, None, 5, min_incl=True), band("ii) HO and more than 75% branches", 75, 100, 4, max_incl=False),
               band("iii) HO and more than 50% branches", 50, 75, 3), band("iv) HO and less than 50% branches", 0, 50, 2), band("v) No computerisation", None, 0, 0, max_incl=True)])]},
    {"title": "VIII. Security arrangements", "parameters": [
      P("O8A", "1) Cash van", 2, "evidence", "choice", options=[choice("Available", 2), choice("Partly / hired as needed", 1), choice("Not available", 0)]),
      P("O8B", "2) Alarm system", 2, "evidence", "choice", options=[choice("All branches", 2), choice("Some branches", 1), choice("None", 0)]),
      P("O8C", "3) Security guard", 2, "evidence", "choice", options=[choice("All branches", 2), choice("Some branches", 1), choice("None", 0)]),
      P("O8D", "4) Joint custody of cash and valuables", 2, "evidence", "choice", options=[choice("Followed", 2), choice("Partly", 1), choice("Not followed", 0)]),
      P("O8E", "5) Surprise checking of cash and valuables", 2, "evidence", "choice", options=[choice("Regular", 2), choice("Irregular", 1), choice("None", 0)])]},
  ]}

framework = {
  "framework_id": "camelsc_ucb_mh_2005",
  "name": "CAMELSC Audit Classification Marksheet - Urban Co-operative Banks (Maharashtra)",
  "legal_basis": "Audit classification awarded by the statutory auditor under Rule 69(9) of the Maharashtra Co-operative Societies Rules, 1961, read with Sec. 81 of the MCS Act, 1960; marksheet norms applicable from FY 2004-05 (Commissioner for Co-operation circulars of 29-07-1992 and 07-01-2005).",
  "version": "1.0",
  "units_note": "All ratio metrics are percentages unless stated. MRL (minimum required CRAR) is derived from the bank's RBI tier and the balance-sheet date (config/regulatory_tables.json) and may be overridden with a reason.",
  "composite": {
    "method": "Weighted average of component marks (each component out of 100). Component weighted averages are not rounded; the final weighted average is rounded to the nearest whole number before grading.",
    "grade_bands": [
      {"grade": "A", "min": 75, "label": "75 and above"},
      {"grade": "B", "min": 61, "label": "Above 61 and upto 74"},
      {"grade": "C", "min": 51, "label": "Above 50 and upto 60"},
      {"grade": "D", "min": 0, "label": "Upto 50"}
    ],
    "grade_note": "Applied to the ROUNDED weighted average. The printed text leaves 60-61 and 74-75 undefined; rounding closes the gaps. A rounded 61 is treated as class B (prevailing practice) - listed in the validation master for CA confirmation."
  },
  "weight_presets": {
    "camelsc_7": {"label": "CAMELSC - 7 components (2005 circular)", "weights": {"C": 0.12, "A": 0.20, "M": 0.12, "E": 0.16, "L": 0.12, "S": 0.08, "O": 0.20}}
  },
  "components": [capital, asset, management, earnings, liquidity, systems, coop]
}

if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(here, "framework_camelsc_ucb_2005.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(framework, f, indent=2, ensure_ascii=False)
    # integrity report
    for comp in framework["components"]:
        total = sum(p["max"] for g in comp["groups"] for p in g["parameters"])
        tiers = {}
        for g in comp["groups"]:
            for p in g["parameters"]:
                tiers[p["tier"]] = tiers.get(p["tier"], 0) + 1
        print(f"{comp['code']} {comp['name']:<22} max={total:5.1f} weight={comp['weight']} tiers={tiers}")
    print("weights sum =", round(sum(c["weight"] for c in framework["components"]), 4))
    print("written", out)
