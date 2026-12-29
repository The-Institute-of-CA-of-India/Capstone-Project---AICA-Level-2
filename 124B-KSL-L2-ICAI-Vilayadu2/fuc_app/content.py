"""Builds the wording of the Report (UC), the MRL and the Annexure A tables.

Documents are lists of blocks so the same text feeds Word and PDF:
  ("left", text) ("leftb", text) ("title", text) ("head", text) ("p", text)
  ("np", text)   numbered paragraph        ("sub", text)  lettered sub-paragraph
  ("sp", n)      vertical space            ("sig", [lines])  left-aligned signature lines
  ("right", text)
"""
from .schema import STATEMENT_B_LAYOUT, SIGNATORY_HINT
from .util import fdate, inr, rs, D, r0, to_date, fy_label

BLANK = "__________"


def one_line(s):
    return ", ".join(x.strip() for x in str(s or "").replace("\r", "").split("\n") if x.strip())


def lines_of(s):
    return [x.strip() for x in str(s or "").replace("\r", "").split("\n") if x.strip()]


def v(x, blank=BLANK):
    x = str(x or "").strip()
    return x if x else blank


def parties(p):
    d = p["donor"]
    company = v(d.get("company_name"))
    if d.get("company_short"):
        company_full = f"{company} ({d['company_short']})"
    else:
        company_full = company
    used = bool(d.get("foundation_used"))
    return {
        "company": company, "company_full": company_full, "foundation_used": used,
        "foundation": v(d.get("foundation_name")) if used else "",
        "donor_name": v(d.get("foundation_name")) if used else company,
        "donor_term": "the Foundation" if used else "the Company",
        "donor_office": one_line(d.get("foundation_addr")) if used else one_line(d.get("company_addr")),
    }


def entity_office(p):
    e = p["entity"]
    return one_line(e.get("project_office") or e.get("reg_office")) or BLANK


def foundation_desc(p):
    d = p["donor"]
    return (d.get("foundation_description") or
            "is the foundation through which the Company routes funds for its Corporate Social "
            "Responsibility activities.").strip()


# ----- Independent Practitioner's Report ----------------------------------------------
def build_uc(p, r):
    e, pr, en = p["entity"], p["project"], p["engagement"]
    P = parties(p)
    E = v(e.get("name"))
    audited = bool(e.get("audited"))
    fs = "audited" if audited else "unaudited"
    pe = fdate(pr.get("period_end"))
    proj = v(pr.get("title"))
    B = [("left", "To"), ("leftb", "The Governing Body,"), ("leftb", E + ",")]
    B += [("leftb", ln) for ln in (lines_of(e.get("reg_office")) or [BLANK])]
    B.append(("sp", 1))
    B.append(("title", f"Independent Practitioner\u2019s Report on Utilization of Funds by {E} for purposes of "
                       f"discharging the Corporate Social Responsibility requirements (CSR) of {P['company_full']}."))
    B.append(("np", f"This Report is issued in accordance with the terms of our engagement letter dated "
                    f"{fdate(en.get('el_date'))} entered into with {E} (\u201cthe entity\u201d)."))
    if P["foundation_used"]:
        B.append(("np", f"{P['company']} (\u201cthe Company\u201d) is required to spend on Corporate Social Responsibility "
                        f"(CSR) activities under Section 135 of the Companies Act, 2013 (\u201cthe Act\u201d). "
                        f"{P['foundation']} (\u201cthe Foundation\u201d) {foundation_desc(p)}"))
    else:
        B.append(("np", f"{P['company']} (\u201cthe Company\u201d) is required to spend on Corporate Social Responsibility "
                        f"(CSR) activities under Section 135 of the Companies Act, 2013 (\u201cthe Act\u201d)."))
    B.append(("np", f"The accompanying Statement contains the details of utilization of funds received by the entity, "
                    f"having its office at {entity_office(p)}, under {proj} (\u201cthe Project\u201d) from {P['donor_term']} "
                    f"for CSR activities, pursuant to the requirements of spending on CSR activities by the Company as per "
                    f"Section 135 of the Act read with Schedule VII to the Act and has been initialled by us for "
                    f"identification purposes."))
    B.append(("head", "Management\u2019s Responsibility"))
    B.append(("np", "The Management of the entity is responsible for preparation of the accompanying Statement including "
                    "the preparation and maintenance of all accounting and other relevant supporting records and "
                    "documents. This responsibility includes the design, implementation and maintenance of internal "
                    "control relevant to the preparation and presentation of the Statement and applying an appropriate "
                    "basis of preparation; and making estimates that are reasonable in the circumstances."))
    B.append(("np", f"The Management is also responsible for ensuring that the project of the entity complies with the "
                    f"requirements specified by {P['donor_term']} at the time of providing the funds regarding end "
                    f"utilisation to meet the CSR requirements of the Company and for providing all relevant information "
                    f"to {P['donor_term']} as agreed to between {P['donor_term']} and the entity spending on the project "
                    f"on the activities specified in Schedule VII to the Act."))
    B.append(("head", "Practitioner\u2019s Responsibility"))
    if audited:
        resp = ("reasonable assurance in the form of an opinion")
    else:
        resp = ("limited assurance in the form of a conclusion")
    B.append(("np", f"Pursuant to the requirements of the \u201cAdvisory issued by the CSR Committee of ICAI on Issue of CSR "
                    f"Utilization Report by Auditors of Third Party\u201d, it is our responsibility to provide {resp} on the "
                    f"Statement based on our examination of the matters in the Statement with reference to the books of "
                    f"account and other records of the Project of entity, whether the details given in the Statement have "
                    f"been accurately extracted from the {fs} financial statements of the project of the entity produced "
                    f"before us for examination and the activities for which amount was utilized by the project of the "
                    f"entity are covered under CSR activities as per Schedule VII to the Companies Act, 2013. We have "
                    f"performed following procedures in this regard:"))
    for s in (
        f"Traced and agreed the amounts in the attached Statement, to the {fs} financial statements of the project of the "
        f"entity as at and for the financial year ended {pe}.",
        "Checked whether the entity has incurred amounts on the Corporate Social Responsibility (CSR) activities "
        "specified in Schedule VII of the Companies Act, 2013.",
        "Traced the amount spent on CSR activities from the bank statements / cash book / vouchers of the entity.",
        f"Checked whether amounts spent on CSR activities have been adequately disclosed in the {fs} financial "
        f"statements of the project of the entity.",
        "Obtained written representation from the management of the entity on the total amount unspent and their plan "
        "to disburse the unspent amount related to the project.",
        "Tested the arithmetical and clerical accuracy of the Statement."):
        B.append(("sub", s))
    if audited:
        B.append(("np", f"The financial statements of the project of the entity as of and for the financial year ended {pe} "
                        f"have been audited by {v(e.get('auditor'))}, who expressed an {v(e.get('audit_opinion'), 'unmodified').lower()} "
                        f"opinion thereon vide their report dated {fdate(e.get('audit_report_date'))}. Our verification and "
                        f"examination of these financial statements were conducted in accordance with the applicable "
                        f"authoritative pronouncements issued by the Institute of Chartered Accountants of India."))
    else:
        B.append(("np", f"The financial statements of the project of the entity as of and for the financial year ended {pe} "
                        f"are unaudited and certified by the management of the entity. Our verification and examination of "
                        f"these financial statements were conducted in accordance with the applicable authoritative "
                        f"pronouncements issued by the Institute of Chartered Accountants of India."))
    B.append(("np", "We conducted our examination of the Statement in accordance with the Guidance Note on Reports or "
                    "Certificates for Special Purposes issued by the Institute of Chartered Accountants of India. The "
                    "Guidance Note requires that we comply with the ethical requirements of the Code of Ethics issued by "
                    "the Institute of Chartered Accountants of India."))
    B.append(("np", "We have complied with the relevant applicable requirements of the Standard on Quality Control (SQC) 1, "
                    "Quality Control for Firms that Perform Audits and Reviews of Historical Financial Information, and "
                    "Other Assurance and Related Services Engagements."))
    if audited:
        B.append(("head", "Opinion"))
        B.append(("p", f"In our opinion, based on our examination as above, and according to the information and "
                       f"explanations given to us, the details given in the Statement have been accurately extracted from "
                       f"the audited financial statements of the project of the entity for the financial year ended {pe} "
                       f"produced before us for examination and the activities for which amount was utilized by the project "
                       f"of the entity are covered under CSR activities as per Schedule VII to the Act."))
    else:
        B.append(("head", "Conclusion"))
        B.append(("p", f"Based on our examination as above, and the information and explanations given to us, nothing has "
                       f"come to our attention that causes us to believe that the details given in the Statement have not "
                       f"been accurately extracted from the unaudited financial statement of the project of the entity for "
                       f"the financial year ended {pe} produced before us for examination or the activities for which amount "
                       f"was utilized by the project of the entity are not covered under CSR activities as per Schedule VII "
                       f"to the Act."))
    B.append(("head", "Restriction on Use"))
    B.append(("np", "This report is addressed to and provided to the governing body of the entity for the purpose of "
                    "certifying the utilization of the funds for the project of the entity for CSR activities as "
                    "envisaged by the CSR Committee of the Company, and should not be used by any other person or for any "
                    "other purpose. Accordingly, we do not accept or assume any liability or any duty of care for any other "
                    "purpose or to any other person to whom this report is shown or into whose hands it may come without "
                    "our prior consent in writing."))
    B.append(("sp", 1))
    B.append(("sig", [f"For {v(en.get('firm_name'))}", "Chartered Accountants",
                      f"Firm Registration Number: {v(en.get('firm_frn'))}", "", "",
                      v(en.get("partner_name")), "Partner",
                      f"Membership Number: {v(en.get('partner_mno'))}",
                      f"UDIN: {v(en.get('udin'))}",
                      f"Place of Signature: {v(en.get('place'))}", f"Date: {fdate(en.get('report_date'))}"]))
    return B


# ----- Management Representation Letter -------------------------------------------------
def balance_paragraphs(p, r):
    mg = p["mgmt"]
    P = parties(p)
    closing = r["closing"]
    opt = str(mg.get("unspent_option", ""))
    nfy = r["next_fy"] or BLANK
    plan = str(mg.get("unspent_reason", "")).strip()
    out = []
    if closing < 0:
        amt = rs(closing)
        if opt.startswith("Excess"):
            t = (f"We confirm that there is an excess spent amount of {amt} out of the funds received from "
                 f"{P['donor_term']}, which will be set off against the funds to be received in the FY {nfy}.")
        else:
            t = (f"We confirm that there is an excess spent amount of {amt} out of the funds received from "
                 f"{P['donor_term']}, which will be settled as under.")
    elif closing > 0:
        amt = rs(closing)
        if opt.startswith("Unspent returned"):
            t = (f"We confirm that there is an unspent amount of {amt} out of the funds received from "
                 f"{P['donor_term']}, which will be returned to {P['donor_term']}.")
        else:
            t = (f"We confirm that there is an unspent amount of {amt} out of the funds received from "
                 f"{P['donor_term']}, which is carried forward and will be spent on the Project in the FY {nfy}.")
    else:
        t = "We confirm that there is no unspent amount and no excess spent amount out of the funds received."
    out.append(("np", t + (f" {plan}" if plan and closing != 0 else "")))
    if mg.get("next_fy_status"):
        out.append(("np", f"Status of extension / new MoU for the FY {nfy}: {mg['next_fy_status'].strip()}"))
    return out


def reg_numbers(p):
    e = p["entity"]
    bits = []
    if e.get("pan"):
        bits.append(f"PAN {e['pan']}")
    if e.get("reg_no"):
        bits.append(f"registration no. {e['reg_no']} dated {fdate(e.get('reg_date'))}")
    if e.get("csr1_no"):
        bits.append(f"CSR-1 no. {e['csr1_no']} dated {fdate(e.get('csr1_date'))}")
    for k, lbl in (("reg_12a", "12A"), ("reg_80g", "80G"), ("fcra", "FCRA")):
        if e.get(k):
            bits.append(f"{lbl}: {e[k]}")
    return "; ".join(bits)


def build_mrl(p, r):
    e, pr, en, mg = p["entity"], p["project"], p["engagement"], p["mgmt"]
    P = parties(p)
    E = v(e.get("name"))
    audited = bool(e.get("audited"))
    fs = "audited" if audited else "unaudited"
    pe = fdate(pr.get("period_end"))
    proj = v(pr.get("title"))
    title = (f"Independent Practitioner\u2019s Report on Utilization of Funds by {E} for purposes of discharging the "
             f"Corporate Social Responsibility requirements of {P['company_full']}")
    B = [("left", f"Date: {fdate(en.get('mrl_date'))}"), ("sp", 1), ("left", "To"),
         ("leftb", f"M/s. {v(en.get('firm_name'))}"), ("left", "Chartered Accountants,")]
    B += [("left", ln) for ln in (lines_of(en.get("firm_addr")) or [BLANK])]
    B += [("sp", 1), ("title", f"Sub: Management Representation Letter for {title}"), ("left", "Dear Sir,"),
          ("p", f"This representation letter is provided in connection with the {title}, which requires you to certify "
                f"particulars in the Statement along with the annexures as true and correct.")]
    B.append(("np", f"This Report is issued in accordance with the terms of our engagement letter dated "
                    f"{fdate(en.get('el_date'))}."))
    if P["foundation_used"]:
        B.append(("np", f"The accompanying Statement contains the details of utilization of funds received from "
                        f"{P['foundation']} (\u201cthe Foundation\u201d) having its office at {P['donor_office']} by {E} "
                        f"(\u201cthe entity\u201d) under {proj} (\u201cthe Project\u201d) having its office at "
                        f"{entity_office(p)} for CSR activities pursuant to the requirements of spending on CSR activities "
                        f"by {P['company_full']} as per Section 135 of the Companies Act, 2013 (hereinafter referred as the "
                        f"Act) read with Schedule VII to the Act."))
        B.append(("p", f"{P['foundation']} (\u201cthe Foundation\u201d) {foundation_desc(p)}"))
    else:
        B.append(("np", f"The accompanying Statement contains the details of utilization of funds received from "
                        f"{P['company']} (\u201cthe Company\u201d) having its office at {P['donor_office']} by {E} "
                        f"(\u201cthe entity\u201d) under {proj} (\u201cthe Project\u201d) having its office at "
                        f"{entity_office(p)} for CSR activities pursuant to the requirements of spending on CSR activities "
                        f"by the Company as per Section 135 of the Companies Act, 2013 (hereinafter referred as the Act) read "
                        f"with Schedule VII to the Act."))
    B.append(("np", "We have made available to you requisite access to books of accounts and other records required for "
                    "verification to certify particulars in the Statement along with the annexures."))
    B.append(("np", f"The books of accounts are maintained {v(e.get('books_form'))}, namely {v(e.get('software'))}."))
    B.append(("p", "We acknowledge our responsibility for preparing and furnishing the particulars in the Statement along "
                   "with Annexures which give true and correct information of the allowances, disallowances in tax "
                   "computation and other disclosures in accordance with the requirements of the Act."))
    B.append(("p", "We confirm the following representations to the best of our knowledge and belief:"))
    regs = reg_numbers(p)
    B.append(("sub", "The entity has disclosed complete details of registration along with registration / identification "
                     "number allotted under all applicable laws" + (f" ({regs})." if regs else ".")))
    B.append(("sub", f"The {fs} Books of Accounts and relevant supporting documents such as Agreements, Contracts, Invoices, "
                     f"Purchase orders, Statutory challans / Returns, Payroll Records, etc. are maintained in accordance "
                     f"with generally accepted auditing practices to the extent considered necessary for certifying the "
                     f"particulars in the Statement along with the annexures and made available to you."))
    B.append(("sub", f"The Entity has employed {str(e.get('accounting_basis') or 'mercantile').lower()} system of accounting "
                     f"during the year."))
    B.append(("sub", f"The entity has incurred amounts on the Corporate Social Responsibility (CSR) activities specified in "
                     f"Schedule VII of the Companies Act, 2013 (item {v(pr.get('sch7_item'))}: {one_line(pr.get('sch7_desc')) or BLANK})."))
    B.append(("sub", f"Amounts spent on CSR activities have been adequately disclosed in the {fs} financial statements of "
                     f"the Project of the entity. The details of Amount Spent on CSR activities are provided in Annexure A."))
    B.append(("sub", "There are no other disclosures required to be made by the Entity for complying with the Statement "
                     "along with Annexures other than those already disclosed."))
    if mg.get("nonresident"):
        B.append(("sub", f"Amounts paid or payable to non-residents including foreign companies are as follows: "
                         f"{one_line(mg.get('nonresident_details')) or BLANK}."))
    else:
        B.append(("sub", "There are no amounts which have been paid or payable to non-residents including foreign "
                         "companies."))
    if mg.get("tds_exception"):
        B.append(("sub", f"The entity has complied with the provisions of Chapter XVII B of the Act relating to deduction "
                         f"of tax at source except as follows: {one_line(mg.get('tds_details')) or BLANK}."))
    else:
        B.append(("sub", "The entity has complied with all the provisions of Chapter XVII B of the Act and deduction of "
                         "tax at source has been made at the applicable rates under the relevant provisions of the Act. "
                         "There have been no cases of Tax deductible where tax has not been deducted at all, or shortfalls "
                         "on account of lesser deduction than required to be deducted, or tax deducted but not paid to the "
                         "credit of the Central Government in accordance with the provisions of Chapter XVII B of the Act."))
    if mg.get("cash_exception"):
        B.append(("sub", f"Payments above the prescribed cash limits otherwise than through a banking channel are as "
                         f"follows: {one_line(mg.get('cash_details')) or BLANK}."))
    else:
        B.append(("sub", "There are no payments above the prescribed cash limits made otherwise than through a banking "
                         "channel."))
    if mg.get("related_party"):
        B.append(("sub", f"Payments to related parties are as follows: {one_line(mg.get('related_details')) or BLANK}."))
    else:
        B.append(("sub", "There are no payments to related parties."))
    B.append(("np", "The entity is responsible for preparation of the accompanying Statement including the preparation and "
                    "maintenance of all accounting and other relevant supporting records and documents. This responsibility "
                    "includes the design, implementation and maintenance of internal control relevant to the preparation "
                    "and presentation of the Statement and applying an appropriate basis of preparation; and making "
                    "estimates that are reasonable in the circumstances."))
    B.append(("np", f"The entity is also responsible for ensuring that the Project of the entity complies with the "
                    f"requirements specified by {P['donor_term']} at the time of providing the funds regarding end "
                    f"utilisation to meet the CSR requirements of {P['donor_term']} and for providing all relevant "
                    f"information to {P['donor_term']} as agreed to between {P['donor_term']} and the entity spending on "
                    f"the Project on the activities specified in Schedule VII to the Act."))
    B.append(("np", f"The {fs} financial statements of the Project of the entity as of and for the financial year ended "
                    f"{pe} are prepared, signed and provided to you for certification by the management of the entity. We "
                    f"have verified the arithmetical and clerical accuracy of this statement."))
    B.append(("np", "We confirm that the amounts spent on CSR activities have been verified with the Bank Statement / Cash "
                    "Book / Statements and Vouchers of the entity."))
    B += balance_paragraphs(p, r)
    B.append(("sp", 1))
    desig = str(e.get("signatory_designation") or "").strip() or SIGNATORY_HINT.get(e.get("constitution"), "")
    sig = ["Yours faithfully,", f"For {E}", "", "", v(e.get("signatory_name"))]
    if desig:
        sig.append(desig if "authorised" in desig.lower() else f"{desig} (Authorised Signatory)")
    else:
        sig.append("Authorised Signatory")
    sig += [f"Place: {v(en.get('place'))}", f"Date: {fdate(en.get('mrl_date'))}"]
    B.append(("sig", sig))
    return B


# ----- Annexure A tables ------------------------------------------------------------------
def neg(x):
    return -D(x)


def build_annexure(p, r):
    e, pr, en, d = p["entity"], p["project"], p["engagement"], p["donor"]
    P = parties(p)
    A = r["A"]
    E = v(e.get("name"))
    pe = fdate(pr.get("period_end"))
    fy, nfy = r["fy"], r["next_fy"]

    def money(x):  # whole rupees, kept numeric; renderers format it (Excel keeps real numbers)
        return r0(x)

    a_rows = [
        ("1", "Name of the Donor", P["donor_name"]),
        ("2", "Title of the Project", v(pr.get("title"))),
        ("3a", "Project Duration", f"{fdate(pr.get('start'))} to {fdate(pr.get('end'))}"),
        ("3b", "Reporting period", f"{fdate(pr.get('period_start'))} to {fdate(pr.get('period_end'))}"),
        ("4a", "Sanctioned Budget outlay of the Project", money(A["budget_total"])),
        ("4b", "Budget outlay for the reporting period",
         money(A["budget_period"]) if A["budget_period"] is not None else "Not provided"),
        ("4c", "Total Money received till date", money(A["received_till_date"])),
        ("4d", "Advance amount received for prior / later year", money(A["adv_received_prior"])),
        ("4e", f"Amount received in FY {fy}", money(A["receipt_year"])),
        ("5", "Total amount available for expenditure", money(A["available"])),
        ("6a", "Actual expenditure excluding commitments and advance, if any", money(A["actual"])),
        ("6b", "Advance paid for prior year", money(A["adv_paid_prior"])),
        ("7", "If money is given as corpus then whether spent or lying idle with the implementing agency", A["corpus"]),
        ("8", "(Excess amount spent) / Unspent carried forward", money(A["closing"])),
    ]
    sch = f"item ({v(pr.get('sch7_item'))}) - {one_line(pr.get('sch7_desc'))}" if pr.get("sch7_item") else BLANK
    b = []  # (sno, particulars, col_e, col_f, col_g, bold)
    b.append(("1", f"Amount Received from {P['donor_name']} during the financial year {fy}", "", money(r["receipts"]), "", False))
    b.append(("", f"Add: Opening balance as at {fdate(pr.get('period_start'))}",
              "", money(r["opening"]) if r["opening"] else "Nil", "", False))
    fee_txt = one_line(d.get("fee_text")) or "Program Management fees, as per agreement"
    b.append(("", "Less: " + fee_txt, "", money(neg(r["fee"])), "", False))
    b.append(("2", "Fund balance after Program Management fees", "", "", money(r["fund_after_fee"]), True))
    b.append(("3", f"Less: Amount spent during the financial year under Section 135(vii) of Schedule VII of the "
                   f"Companies Act, 2013 - {sch}", "", "", "", False))
    for roman, label, heads in STATEMENT_B_LAYOUT:
        tot = sum((r["heads"].get(h, 0) for h in heads), D(0))
        b.append((roman, label, "", money(neg(tot)), "", False))
        if len(heads) > 1:
            for letter, h in zip("abc", heads):
                b.append(("", f"({letter}) {h.split(' - ')[-1]}", money(neg(r["heads"].get(h, 0))), "", "", False))
    b.append(("", "Total amount spent", "", "", money(neg(r["total_spent"])), True))
    if r["refunds"]:
        b.append(("", "Less: Refunds / excess returned to donor", "", "", money(neg(r["refunds"])), False))
    b.append(("4", "Balance available / (Excess amount spent)", "", "", money(r["balance_row4"]), True))
    b.append(("5", "Less: Excess of Income over Expenditure", "", "", money(r["excess_income"]), False))
    b.append(("6", f"Balance amount carried forward to financial year {nfy} (Closing Balance as at {pe})",
              "", "", money(r["closing"]), True))
    c = []
    for i, x in enumerate(p["receipts"], 1):
        parts = ["Received in Bank"]
        if x.get("bank"):
            parts.append(x["bank"])
        if x.get("utr"):
            parts.append(f"UTR {x['utr']}")
        c.append((str(i), " - ".join(parts), fdate(x.get("date")), money(x.get("amount"))))
    desig = str(e.get("signatory_designation") or "").strip() or "Authorised Signatory"
    if "authorised" not in desig.lower():
        desig += " (Authorised Signatory)"
    return {
        "title_b": f"Statement B : Details of amount received by {E} and its utilization up to {pe} is as under:",
        "title_c": f"Statement C : Details of the Fund received during the FY {fy}",
        "A": a_rows, "B": b, "C": c, "C_total": money(r["receipts"]),
        "sig": [f"For {E}", "", "", v(e.get("signatory_name")), desig,
                f"Place: {v(en.get('place'))}", f"Date: {BLANK}"],
        "entity": E, "pe": pe,
    }
