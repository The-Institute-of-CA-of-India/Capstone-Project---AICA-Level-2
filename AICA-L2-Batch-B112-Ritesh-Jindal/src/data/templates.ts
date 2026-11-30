import { CreateJobInput } from '../types';

export interface JobTemplate extends CreateJobInput {
  templateName: string;
  category: string;
}

export const CA_JOB_TEMPLATES: JobTemplate[] = [
  {
    templateName: 'Senior Statutory Audit & Ind AS Executive',
    category: 'Audit & Assurance',
    title: 'Senior Executive - Statutory Audit & Ind AS',
    clientName: 'Corporate & Listed Client Practice',
    description: `Executing statutory audits, quarterly limited reviews, and internal financial controls (IFC) testing for listed corporations and large private entities under Indian Accounting Standards (Ind AS).
Responsible for team management of 2-3 Article Assistants, ledger scrutiny, CARO 2020 reporting, Schedule III presentation, and coordinating with Audit Committee and client CFOs.`,
    idealSkills: [
      'Statutory Audit',
      'Ind AS Compliance',
      'CARO 2020 Reporting',
      'Internal Financial Controls (IFC)',
      'Tax Audit (Form 3CD)',
      'Audit Team Supervision',
      'SAP / Tally ERP',
      'Advanced Excel & Analytics'
    ],
    experienceRange: '1 - 3 Years Post-Qualification',
    qualifications: 'Chartered Accountant (ICAI Member) / CA Finalist',
    mustHaves: 'Articleship from mid or top-tier CA firm; strong knowledge of Standards on Auditing (SAs) and Schedule III format.',
  },
  {
    templateName: 'Tax Consultant - Direct Tax, TDS & Transfer Pricing',
    category: 'Taxation & Advisory',
    title: 'Tax Consultant - Direct Taxation & International Tax',
    clientName: 'HNIs & Corporate Advisory Group',
    description: `Handling corporate tax compliances, preparation and filing of ITR-6 and ITR-7, Form 3CD tax audit reports, TDS return reconciliations, and assistance in transfer pricing documentation (Form 3CEB).
Drafting submissions for income tax scrutiny assessments under Section 143(3) and Section 148, appeal memos before CIT(Appeals).`,
    idealSkills: [
      'Corporate Income Tax (ITR-6)',
      'Form 3CD Tax Audit',
      'Transfer Pricing (Form 3CEB)',
      'Scrutiny Assessment Submissions',
      'TDS / TCS Compliance',
      'CIT(A) Appeal Drafting',
      'Tax Planning & Advisory'
    ],
    experienceRange: '2 - 4 Years Post-Qualification',
    qualifications: 'Chartered Accountant (ICAI) / Semi-Qualified CA',
    mustHaves: 'Hands-on experience with Income Tax portal, CompuTax/Winman, and legal drafting for assessment notices.',
  },
  {
    templateName: 'GST Compliance & Indirect Tax Specialist',
    category: 'Indirect Tax',
    title: 'Manager - GST Compliance, Audit & Litigation',
    clientName: 'Indirect Tax Wing',
    description: `Leading end-to-end GST operations: GSTR-1, GSTR-3B filings, monthly ITC reconciliation against GSTR-2B, annual return GSTR-9, and reconciliation statement GSTR-9C.
Handling GST department audits under Section 65, replying to DRC-01 notices, departmental summons, and refund applications for export of services.`,
    idealSkills: [
      'GSTR-9 & GSTR-9C Filing',
      'GSTR-2B vs Books ITC Matching',
      'GST Departmental Notice Replies (DRC-01)',
      'Inverted Duty / Export Refunds',
      'GST Advisory & Health Check',
      'Tally Prime & ClearTax'
    ],
    experienceRange: '3 - 5 Years Experience',
    qualifications: 'Qualified CA / Semi-Qualified / LLB with GST background',
    mustHaves: 'In-depth mastery of CGST Act provisions, recent notification updates, and high-volume reconciliation tools.',
  },
  {
    templateName: 'Article Assistant / Intern (CA Articleship)',
    category: 'Student Training',
    title: 'Article Assistant - Audit & Taxation (3-Year Articleship)',
    clientName: 'Firm Training Program',
    description: `Three-year mandatory articleship training under ICAI regulations across diverse domains: statutory audit, tax audit u/s 44AB, bank concurrent audit, GST monthly filings, TDS verification, and ROC annual filings.
Hands-on training provided with senior audit managers.`,
    idealSkills: [
      'Accounting Basics',
      'Tally ERP / Prime',
      'MS Excel (Vlookup, Pivot)',
      'Bank Reconciliation (BRS)',
      'Vouching & Verification',
      'Communication & Eagerness to Learn'
    ],
    experienceRange: 'Fresher / Both Groups Cleared',
    qualifications: 'CA Intermediate (Both Groups cleared preferred) / B.Com',
    mustHaves: 'Cleared CA Inter in first/second attempt; eligible to register for articleship under ICAI norms; dedicated and analytical.',
  }
];

export const SAMPLE_CANDIDATE_RESUMES = [
  {
    label: 'CA Vikrant Gupta (5 Years PQE - Senior Audit Manager)',
    name: 'Vikrant Gupta, FCA',
    text: `Vikrant Gupta, FCA, B.Com
Chartered Accountant | Membership No: 498210
Email: vikrant.gupta.ca@gmail.com | Mobile: +91 98112 34567 | New Delhi

EXECUTIVE SUMMARY
Fellow Chartered Accountant (FCA) with 5.5 years of post-qualification experience in Statutory Audit, Ind AS Implementation, and Risk-Based Internal Audits with BSR & Associates LLP (Big 4 alumni) and D.K. Singhania & Co. Demonstrated expertise in leading cross-functional audit teams for listed FMCG and manufacturing clients, financial statement consolidation, CARO 2020 compliance, and reporting under Section 143(3).

CORE COMPETENCIES & AUDITING SKILLS
- Statutory Audit & Limited Reviews (Ind AS 115, Ind AS 116, Ind AS 109)
- CARO 2020 Reporting & Internal Financial Controls over Financial Reporting (ICFR / IFC)
- Schedule III Disclosure finalization and Note drafting
- Direct Tax Audit under Section 44AB (Form 3CA / 3CD)
- ERP Systems: SAP S/4HANA (FICO Module), Oracle Financials, Tally Prime
- Team Leadership: Supervised teams of 5 article trainees and 2 qualified CAs

WORK EXPERIENCE
Senior Audit Manager | D.K. Singhania & Associates (CA Firm) | Oct 2021 - Present
- Spearheaded statutory audits of 8 listed and mid-size corporate clients with aggregate turnover exceeding INR 800 Crores.
- Formulated audit strategies, analytical review procedures, and materiality thresholds in line with ICAI Standards on Auditing (SAs).
- Finalized notes to accounts, cash flow statements, and segmental reporting disclosures.
- Addressed queries from Statutory Audit Committees and coordinated with internal tax experts.

Assistant Manager - Audit | BSR & Associates LLP | June 2019 - Sept 2021
- Performed substantive testing, cut-off testing, and impairment evaluation of assets.
- Reviewed and strengthened IFC documentation across key transaction cycles (Procure-to-Pay, Order-to-Cash).

EDUCATION & CREDENTIALS
- Fellow Chartered Accountant (FCA), ICAI - May 2019
- Cleared CA Inter & CA Final in First Attempts
- B.Com (Hons), Shri Ram College of Commerce (SRCC), Delhi University`
  },
  {
    label: 'Ananya Deshmukh (CA Inter Semi-Qualified - Tax & GST)',
    name: 'Ananya Deshmukh',
    text: `Ananya Deshmukh
CA Finalist | Semi-Qualified Chartered Accountant
Email: ananya.deshmukh98@gmail.com | Phone: +91 98220 98765 | Pune, Maharashtra

PROFESSIONAL OBJECTIVE
Results-driven semi-qualified CA with completed 3 years of mandatory ICAI articleship at Joshi & Nair Chartered Accountants. Seeking a challenging role in Statutory Audit and Tax Compliance to leverage hands-on audit experience while pursuing CA Final group 2.

CORE CAPABILITIES
- Statutory Audit vouchers & asset verification
- Bank Branch Concurrent Audit (RBI master circular compliance)
- Income Tax Audit (Form 3CD) schedule preparation
- GST Return Filings (GSTR-1, GSTR-3B) and 2B ITC mismatch reconciliation
- Tally Prime, Winman Software, Advanced Excel

EXPERIENCE
Audit & Tax Assistant | K.R. Kulkarni & Co., Chartered Accountants | Jan 2023 - Present
- Conducted statutory audit field work for 4 manufacturing entities, including physical inventory counting and debtor balances circularization.
- Prepared bank reconciliation statements (BRS) and tested internal controls over cash payments and inventory.
- Assisted partners in filing Form 3CD tax audit annexures and corporate tax calculations.

Article Assistant | Joshi & Nair, Chartered Accountants | 2019 - 2022
- Handled complete compliance cycle for 15+ SME clients including TDS return filing (Form 24Q, 26Q), advance tax calculations, and ROC annual filing (AOC-4, MGT-7).

ACADEMICS
- CA Intermediate / IPCC: Passed Both Groups
- B.Com: Savitribai Phule Pune University (Distinction, 76%)
- Pursuing CA Final Group 2`
  },
  {
    label: 'Karan Mehra (Junior Bookkeeper - Mismatched Profile)',
    name: 'Karan Mehra',
    text: `Karan Mehra
Junior Billing Clerk & Store Keeper
Contact: karan.m1999@yahoo.com | Phone: +91 99887 11223 | Lucknow

PROFILE
Hardworking B.Com graduate with 1.5 years experience as a billing clerk in a retail hardware store. Experienced in billing software, stock entry, and vendor telephone follow-ups.

SKILLS
- Retail POS Billing
- Basic Data Entry
- MS Word, basic typing
- Physical box counting

EXPERIENCE
Billing Operator | Mehra Hardware Stores (2022 - Present)
- Punched daily cash sales receipts into computer.
- Maintained register of daily gate passes and customer delivery slips.

EDUCATION
- B.Com (Pass Course) - Kanpur University (2021)`
  }
];
