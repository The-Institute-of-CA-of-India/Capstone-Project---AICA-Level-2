import type { Post, User } from "@/types";

// ALL DATA BELOW IS FICTIONAL. Names, credentials and badges are invented for demonstration.
const NOW = Date.now();
const DAY = 86_400_000;

type SeedExpert = Omit<User, "salt" | "passwordHash" | "createdAt" | "role" | "verification" | "wizardComplete" | "isSeed" | "membershipBadge" | "credential"> & { badgeNo: string };

const experts: SeedExpert[] = [
  {
    id: "exp_raipur_1", category: "ca", yearsExp: 11, rating: 4.8, reviews: 312, orders: 2140, name: "CA Anaya Verma (Demo)", city: "Raipur",
    headline: "GST notices & reply drafting basics — Hindi / Chhattisgarhi",
    bio: "Helps small traders and MSMEs in Raipur understand GST notices in simple language. Enjoys explaining returns, ITC reconciliation and what documents to keep ready. Fictional demo profile.",
    specializations: ["GST", "Scrutiny/Notices", "Accounting"], languages: ["Chhattisgarhi", "Hindi", "English"],
    rate: 25, status: "Online", badgeNo: "DEMO-ICAI-0001",
    experience: [
      { title: "Partner (Demo)", org: "Verma & Associates (fictional)", period: "2019 – Present" },
      { title: "Senior Associate", org: "Mahanadi Tax Consultants (fictional)", period: "2015 – 2019" },
      { title: "Article Assistant", org: "Kharun & Co. (fictional)", period: "2012 – 2015" },
    ],
  },
  {
    id: "exp_raipur_2", category: "ca", yearsExp: 13, rating: 4.6, reviews: 205, orders: 1580, name: "CA Rohan Sahu (Demo)", city: "Raipur",
    headline: "Income Tax assessments, notices & PF/ESIC for small employers",
    bio: "Works with salaried taxpayers, professionals and small employers. Likes making notice replies and compliance calendars easy to follow in Chhattisgarhi and Hindi. Fictional demo profile.",
    specializations: ["Income Tax", "Scrutiny/Notices", "GST", "PF/ESIC"], languages: ["Chhattisgarhi", "Hindi", "English"],
    rate: 30, status: "Busy", badgeNo: "DEMO-ICAI-0002",
    experience: [
      { title: "Proprietor (Demo)", org: "Sahu Tax Desk (fictional)", period: "2018 – Present" },
      { title: "Tax Manager", org: "Sharda Industries (fictional)", period: "2014 – 2018" },
      { title: "Audit Trainee", org: "Telibandha & Co. (fictional)", period: "2011 – 2014" },
    ],
  },
  {
    id: "exp_mumbai", category: "ca", yearsExp: 12, rating: 4.9, reviews: 188, orders: 960, name: "CA Meera Kulkarni (Demo)", city: "Mumbai",
    headline: "Startup & funding compliance, FEMA basics — Marathi / English",
    bio: "Supports early-stage founders with entity set-up questions, cap-table basics and foreign-investment compliance awareness. Shares simple checklists. Fictional demo profile.",
    specializations: ["Startup & Funding", "FEMA", "ROC & Incorporation"], languages: ["Marathi", "Hindi", "English"],
    rate: 60, status: "Online", badgeNo: "DEMO-ICAI-0003",
    experience: [
      { title: "Advisor (Demo)", org: "Founders Desk (fictional)", period: "2020 – Present" },
      { title: "Manager – Transactions", org: "Harbour Advisory (fictional)", period: "2016 – 2020" },
      { title: "Associate", org: "Dadar & Partners (fictional)", period: "2013 – 2016" },
    ],
  },
  {
    id: "exp_bengaluru", category: "ca", yearsExp: 13, rating: 4.7, reviews: 141, orders: 870, name: "CA Karthik Rao (Demo)", city: "Bengaluru",
    headline: "Company incorporation, ROC filings & startup accounting",
    bio: "Explains incorporation steps, annual ROC filing calendars and basic bookkeeping to first-time founders and tech startups. Fictional demo profile.",
    specializations: ["ROC & Incorporation", "Startup & Funding", "Accounting"], languages: ["Kannada", "Telugu", "English", "Hindi"],
    rate: 50, status: "Online", badgeNo: "DEMO-ICAI-0004",
    experience: [
      { title: "Consultant (Demo)", org: "Lalbagh Compliance Labs (fictional)", period: "2019 – Present" },
      { title: "Finance Lead", org: "Silk Board Tech (fictional)", period: "2015 – 2019" },
      { title: "Associate", org: "Indiranagar & Co. (fictional)", period: "2012 – 2015" },
    ],
  },
  {
    id: "exp_delhi", category: "ca", yearsExp: 15, rating: 4.5, reviews: 97, orders: 640, name: "CA Simran Kaur (Demo)", city: "Delhi",
    headline: "Tenders, audit documentation and government-vendor compliance",
    bio: "Helps vendors understand tender document checklists and audit-ready documentation. Also answers general GST and TDS doubts. Fictional demo profile.",
    specializations: ["Tenders", "Audit", "GST", "Income Tax"], languages: ["Punjabi", "Hindi", "English"],
    rate: 45, status: "Busy", badgeNo: "DEMO-ICAI-0005",
    experience: [
      { title: "Partner (Demo)", org: "Kaur & Kaur (fictional)", period: "2017 – Present" },
      { title: "Audit Manager", org: "Yamuna Assurance (fictional)", period: "2013 – 2017" },
      { title: "Article Assistant", org: "Karol Bagh Associates (fictional)", period: "2010 – 2013" },
    ],
  },
  {
    id: "exp_ahmedabad", category: "ca", yearsExp: 16, rating: 4.7, reviews: 230, orders: 1320, name: "CA Jignesh Patel (Demo)", city: "Ahmedabad",
    headline: "Trader & manufacturer accounting, GST and carbon/ESG awareness",
    bio: "Works with family-run trading and manufacturing businesses. Shares plain-language explanations on GST workflows and introductory sustainability reporting. Fictional demo profile.",
    specializations: ["GST", "Accounting", "Carbon/ESG", "Income Tax"], languages: ["Gujarati", "Hindi", "English"],
    rate: 35, status: "Online", badgeNo: "DEMO-ICAI-0006",
    experience: [
      { title: "Partner (Demo)", org: "Patel Shah Associates (fictional)", period: "2016 – Present" },
      { title: "Accounts Head", org: "Sabarmati Textiles (fictional)", period: "2012 – 2016" },
      { title: "Article Assistant", org: "CG Road & Co. (fictional)", period: "2009 – 2012" },
    ],
  },
  {
    id: "exp_chennai", category: "ca", yearsExp: 15, rating: 4.6, reviews: 120, orders: 780, name: "CA Lakshmi Narayanan (Demo)", city: "Chennai",
    headline: "Audit basics, FEMA doubts and export-business compliance",
    bio: "Supports exporters and service businesses with audit preparation and general foreign-exchange compliance awareness, in Tamil and English. Fictional demo profile.",
    specializations: ["Audit", "FEMA", "GST", "Accounting"], languages: ["Tamil", "English"],
    rate: 40, status: "Online", badgeNo: "DEMO-ICAI-0007",
    experience: [
      { title: "Consultant (Demo)", org: "Marina Advisory (fictional)", period: "2018 – Present" },
      { title: "Senior Auditor", org: "Adyar Assurance (fictional)", period: "2013 – 2018" },
      { title: "Associate", org: "T. Nagar & Co. (fictional)", period: "2010 – 2013" },
    ],
  },

  // ----- Other domains (all fictional)
  {
    id: "exp_cs_bhilai", category: "cs", yearsExp: 9, rating: 4.7, reviews: 156, orders: 990,
    name: "CS Neha Agrawal (Demo)", city: "Bhilai", headline: "Company & LLP incorporation, ROC compliance — Hindi / Chhattisgarhi",
    bio: "Explains how to choose between proprietorship, LLP and private limited company, and keeps founders on top of annual ROC and secretarial compliance. Fictional demo profile.",
    specializations: ["ROC & Incorporation", "Secretarial Compliance", "LLP & Partnership"], languages: ["Hindi", "Chhattisgarhi", "English"],
    rate: 30, status: "Online", badgeNo: "DEMO-ICSI-0101",
    experience: [{ title: "Practising CS (Demo)", org: "Agrawal Corporate Desk (fictional)", period: "2017 – Present" }, { title: "Company Secretary", org: "Steel City Alloys (fictional)", period: "2015 – 2017" }],
  },
  {
    id: "exp_cma_nagpur", category: "cma", yearsExp: 14, rating: 4.6, reviews: 74, orders: 410,
    name: "CMA Prakash Deshmukh (Demo)", city: "Nagpur", headline: "Cost audit, product costing & pricing for MSMEs",
    bio: "Helps small manufacturers understand product cost, margin leakages and cost audit basics. Shares simple costing templates in Marathi and Hindi. Fictional demo profile.",
    specializations: ["Cost Audit", "Costing & Pricing", "Inventory Valuation", "MIS & Budgeting"], languages: ["Marathi", "Hindi", "English"],
    rate: 40, status: "Online", badgeNo: "DEMO-ICMAI-0201",
    experience: [{ title: "Cost Consultant (Demo)", org: "Deshmukh Cost Associates (fictional)", period: "2014 – Present" }, { title: "Costing Manager", org: "Orange City Foods (fictional)", period: "2010 – 2014" }],
  },
  {
    id: "exp_law_raipur", category: "lawyer", yearsExp: 12, rating: 4.8, reviews: 402, orders: 2870,
    name: "Adv. Sunita Tiwari (Demo)", city: "Raipur", headline: "Property, family & consumer matters — explained in simple Hindi",
    bio: "Explains property disputes, partition, family matters and consumer complaints in plain language, and tells you which papers to collect before you meet a lawyer. Fictional demo profile.",
    specializations: ["Property Law", "Family & Divorce", "Consumer Complaints", "Civil Disputes"], languages: ["Hindi", "Chhattisgarhi", "English"],
    rate: 50, status: "Online", badgeNo: "DEMO-BCI-0301",
    experience: [{ title: "Advocate (Demo)", org: "District Court, Raipur (fictional practice)", period: "2013 – Present" }],
  },
  {
    id: "exp_law_delhi", category: "lawyer", yearsExp: 18, rating: 4.7, reviews: 233, orders: 1500,
    name: "Adv. Imran Siddiqui (Demo)", city: "Delhi", headline: "Contracts, labour law & trademark basics for businesses",
    bio: "Reviews rental agreements, employment terms and vendor contracts at a general level, and explains trademark filing steps for small brands. Fictional demo profile.",
    specializations: ["Contracts & Agreements", "Labour Law", "Trademark & IPR"], languages: ["Hindi", "English", "Punjabi"],
    rate: 120, status: "Busy", badgeNo: "DEMO-BCI-0302",
    experience: [{ title: "Partner (Demo)", org: "Siddiqui Legal (fictional)", period: "2011 – Present" }, { title: "Associate", org: "Connaught Law Chambers (fictional)", period: "2007 – 2011" }],
  },
  {
    id: "exp_sebi_mumbai", category: "sebi", yearsExp: 10, rating: 4.6, reviews: 189, orders: 1120,
    name: "Rahul Mehta, SEBI RIA (Demo)", city: "Mumbai", headline: "Mutual funds, goal planning & portfolio review — no tips, only education",
    bio: "Explains asset allocation, mutual fund categories and how to review a portfolio against your goals. Never gives stock tips or promises returns. Fictional demo profile.",
    specializations: ["Mutual Funds", "Portfolio Review", "Retirement Planning", "Stock Market Basics"], languages: ["Hindi", "English", "Gujarati", "Marathi"],
    rate: 99, status: "Online", badgeNo: "DEMO-SEBI-0401",
    experience: [{ title: "Investment Adviser (Demo)", org: "Mehta Wealth Desk (fictional)", period: "2016 – Present" }, { title: "Research Associate", org: "Dalal Street Research (fictional)", period: "2014 – 2016" }],
  },
  {
    id: "exp_plan_indore", category: "planner", yearsExp: 8, rating: 4.5, reviews: 66, orders: 350,
    name: "Kavita Jain, CFP (Demo)", city: "Indore", headline: "Insurance, loans & family budgeting made simple",
    bio: "Helps families compare term and health insurance, plan EMIs and build an emergency fund. Explains concepts without selling any product. Fictional demo profile.",
    specializations: ["Insurance Planning", "Loans & EMI", "Household Budgeting", "Tax-saving Investments"], languages: ["Hindi", "English"],
    rate: 35, status: "Online", badgeNo: "DEMO-FP-0501",
    experience: [{ title: "Financial Planner (Demo)", org: "Jain Family Finance (fictional)", period: "2018 – Present" }],
  },
  {
    id: "exp_arch_raipur", category: "architect", yearsExp: 11, rating: 4.9, reviews: 287, orders: 1650,
    name: "Ar. Vikram Chandrakar (Demo)", city: "Raipur", headline: "House naksha, building permission & smart small-plot planning",
    bio: "Guides home builders on plot planning, ventilation, staircase and parking placement, and what drawings are usually needed for building permission. Fictional demo profile.",
    specializations: ["House Planning (Naksha)", "Building Permission", "Vastu-aligned Layouts", "Renovation"], languages: ["Hindi", "Chhattisgarhi", "English"],
    rate: 60, status: "Online", badgeNo: "DEMO-COA-0601",
    experience: [{ title: "Principal Architect (Demo)", org: "Chandrakar Design Studio (fictional)", period: "2015 – Present" }, { title: "Architect", org: "Naya Raipur Planners (fictional)", period: "2012 – 2015" }],
  },
  {
    id: "exp_arch_pune", category: "architect", yearsExp: 7, rating: 4.7, reviews: 98, orders: 520,
    name: "Ar. Sneha Joshi (Demo)", city: "Pune", headline: "Interiors & renovation for apartments",
    bio: "Helps apartment owners plan kitchens, wardrobes, lighting and budget-friendly renovation, with simple material comparisons. Fictional demo profile.",
    specializations: ["Interior Design", "Renovation", "House Planning (Naksha)"], languages: ["Marathi", "Hindi", "English"],
    rate: 75, status: "Online", badgeNo: "DEMO-COA-0602",
    experience: [{ title: "Interior Architect (Demo)", org: "Joshi Interiors (fictional)", period: "2019 – Present" }],
  },
  {
    id: "exp_civil_bilaspur", category: "civil", yearsExp: 16, rating: 4.8, reviews: 176, orders: 1210,
    name: "Er. Manoj Sahu (Demo)", city: "Bilaspur", headline: "Structural checks, cracks & seepage, BOQ estimation",
    bio: "Explains common causes of wall cracks and seepage, what a structural check looks at, and how to read a contractor's BOQ estimate. Fictional demo profile.",
    specializations: ["Structural Design", "Cracks & Seepage", "Cost Estimation (BOQ)", "Site Inspection", "Soil & Foundation"], languages: ["Hindi", "Chhattisgarhi"],
    rate: 45, status: "Online", badgeNo: "DEMO-IEI-0701",
    experience: [{ title: "Structural Consultant (Demo)", org: "Sahu Structures (fictional)", period: "2012 – Present" }, { title: "Site Engineer", org: "Arpa Builders (fictional)", period: "2008 – 2012" }],
  },
  {
    id: "exp_solar_jaipur", category: "electrical", yearsExp: 9, rating: 4.6, reviews: 84, orders: 430,
    name: "Er. Arjun Rathore (Demo)", city: "Jaipur", headline: "Rooftop solar sizing, subsidy process & load planning",
    bio: "Helps households size a rooftop solar system from their electricity bill, explains net-metering steps and safe electrical load planning. Fictional demo profile.",
    specializations: ["Rooftop Solar", "Electrical Load Planning", "Energy Audit"], languages: ["Hindi", "English"],
    rate: 30, status: "Online", badgeNo: "DEMO-ELEC-0801",
    experience: [{ title: "Solar Consultant (Demo)", org: "Surya Rooftops (fictional)", period: "2017 – Present" }],
  },
  {
    id: "exp_tech_hyd", category: "tech", yearsExp: 10, rating: 4.7, reviews: 143, orders: 760,
    name: "Er. Sai Kiran Reddy (Demo)", city: "Hyderabad", headline: "Website/app planning for small businesses, cloud & cyber basics",
    bio: "Helps shop owners and startups plan a website or app, estimate effort and stay safe online. Also mentors students on AI and data careers. Fictional demo profile.",
    specializations: ["Website & App Development", "Cloud & DevOps", "Cyber Security Basics", "AI & Data Careers"], languages: ["Telugu", "English", "Hindi"],
    rate: 80, status: "Online", badgeNo: "DEMO-TECH-0901",
    experience: [{ title: "Tech Lead (Demo)", org: "Hitech City Labs (fictional)", period: "2016 – Present" }],
  },
  {
    id: "exp_doc_lucknow", category: "doctor", yearsExp: 14, rating: 4.8, reviews: 512, orders: 3900,
    name: "Dr. Ayesha Khan, MBBS (Demo)", city: "Lucknow", headline: "General health doubts & lab-report explanation (not for emergencies)",
    bio: "Explains common lab reports and general health questions in simple Hindi and Urdu, and tells you when to see a doctor in person. Not for emergencies. Fictional demo profile.",
    specializations: ["General Health Queries", "Lab Report Explanation", "Lifestyle & Diet"], languages: ["Hindi", "English"],
    rate: 40, status: "Online", badgeNo: "DEMO-NMC-1001",
    experience: [{ title: "General Physician (Demo)", org: "Gomti Clinic (fictional)", period: "2011 – Present" }],
  },
  {
    id: "exp_agri_durg", category: "agri", yearsExp: 20, rating: 4.9, reviews: 344, orders: 2300,
    name: "Dr. Ramesh Verma, Agri (Demo)", city: "Durg", headline: "Paddy & vegetable crop advisory, soil testing, farm schemes — छत्तीसगढ़ी में",
    bio: "Advises farmers on paddy, vegetables and pulses, explains soil test cards and common government farm schemes in Chhattisgarhi and Hindi. Fictional demo profile.",
    specializations: ["Crop Advisory", "Soil Testing", "Govt Farm Schemes", "Organic Farming"], languages: ["Chhattisgarhi", "Hindi"],
    rate: 15, status: "Online", badgeNo: "DEMO-AGRI-1101",
    experience: [{ title: "Agronomist (Demo)", org: "Krishi Salah Kendra (fictional)", period: "2006 – Present" }],
  },
  {
    id: "exp_career_patna", category: "career", yearsExp: 12, rating: 4.7, reviews: 260, orders: 1450,
    name: "Prof. Anil Mishra (Demo)", city: "Patna", headline: "Career choice after 12th/graduation, competitive exams, study abroad",
    bio: "Helps students and parents compare courses, plan for competitive exams and prepare for interviews, in Hindi and English. Fictional demo profile.",
    specializations: ["Career Guidance", "Competitive Exams", "Study Abroad", "Resume & Interview"], languages: ["Hindi", "English", "Bengali"],
    rate: 25, status: "Busy", badgeNo: "DEMO-CAREER-1201",
    experience: [{ title: "Career Counsellor (Demo)", org: "Disha Guidance Centre (fictional)", period: "2013 – Present" }],
  },
  {
    id: "exp_val_kolkata", category: "property", yearsExp: 17, rating: 4.5, reviews: 58, orders: 300,
    name: "Er. Debashish Roy, Valuer (Demo)", city: "Kolkata", headline: "Property valuation, registration & home-loan paperwork",
    bio: "Explains how property is valued, what documents banks ask for in a home loan, and the usual registration steps. Fictional demo profile.",
    specializations: ["Property Valuation", "Property Registration", "Home Loan Documents", "RERA Queries"], languages: ["Bengali", "Hindi", "English"],
    rate: 55, status: "Online", badgeNo: "DEMO-VAL-1301",
    experience: [{ title: "Registered Valuer (Demo)", org: "Roy Valuation Services (fictional)", period: "2009 – Present" }],
  },
];

export const SEED_USERS: User[] = experts.map(({ badgeNo, ...e }, i) => ({
  ...e,
  role: "expert" as const,
  salt: "seed",
  passwordHash: "", // seed accounts cannot be logged into with a password; use Quick Demo Login (Demo Expert = first expert)
  credential: `Demo credential (fictional) · ${badgeNo}`,
  membershipBadge: badgeNo,
  verification: "approved" as const,
  wizardComplete: true,
  isSeed: true,
  createdAt: NOW - (30 - i) * DAY,
  experience: e.experience ?? [],
}));

export const DEMO_CA_ID = "exp_raipur_1"; // "Demo Expert" quick login
export const DEMO_CLIENT_ID = "client_demo";

export const SEED_CLIENT: User = {
  id: DEMO_CLIENT_ID, role: "client", name: "Demo Client", city: "Raipur", language: "Hindi",
  email: "demo.client@example.com", salt: "seed", passwordHash: "", createdAt: NOW - 40 * DAY, isSeed: true,
};

const VERIFY = "Verify the latest law, rules and notifications before acting — this is general educational information, not advice.";

export const SEED_POSTS: Post[] = [
  {
    id: "post_gst_notice", authorId: "exp_raipur_1", tag: "GST", createdAt: NOW - 1 * DAY, helpful: [], isSeed: true,
    title: "GST notice reply basics: understanding Section 73 vs 74 type notices",
    body: `When a notice arrives, first read what it actually says: the period, the alleged issue and the reply deadline.\n\n• Notices under the two provisions are generally distinguished by the allegation behind them (for example, whether a wilful element is alleged). The notice itself tells you which one applies.\n• Note the date of the notice and the last date to reply; keep proof of delivery.\n• Collect supporting documents: returns filed, books, invoices, reconciliations.\n• Reply point by point, attach documents, and keep an acknowledgement.\n\nKey takeaway: Read the notice calmly, list what is alleged, and answer each point with documents.\n\n${VERIFY}`,
  },
  {
    id: "post_scrutiny", authorId: "exp_raipur_2", tag: "Scrutiny/Notices", createdAt: NOW - 2 * DAY, helpful: [], isSeed: true,
    title: "How cases get selected for scrutiny under income-tax law (general view)",
    body: `Returns are usually picked for closer review through a mix of risk-based criteria and sometimes specific information the department holds.\n\n• Mismatch between return data and third-party data (TDS/TCS, bank interest, high-value transactions) can draw attention.\n• Large unexplained differences year-to-year may prompt questions.\n• If you receive a notice, check the section it is issued under, the assessment year and the response window shown on the portal.\n\nKey takeaway: Keep your return consistent with Form 26AS/AIS data and keep supporting papers ready.\n\n${VERIFY}`,
  },
  {
    id: "post_roc", authorId: "exp_bengaluru", tag: "ROC & Incorporation", createdAt: NOW - 3 * DAY, helpful: [], isSeed: true,
    title: "ROC annual filing calendar for private companies — a founder's checklist",
    body: `Most private companies have a yearly cycle: hold the board and general meetings, finalise financial statements, get them audited and file the annual forms with the Registrar.\n\n• Prepare the calendar at the start of the financial year.\n• Keep statutory registers and minutes up to date.\n• Track director KYC and any event-based filings (change of address, directors, share capital).\n• Late filing can attract additional fees — check the current schedule on the MCA portal.\n\nKey takeaway: A simple yearly compliance calendar prevents late-fee surprises.\n\n${VERIFY}`,
  },
  {
    id: "post_pf_esic", authorId: "exp_raipur_2", tag: "PF/ESIC", createdAt: NOW - 4 * DAY, helpful: [], isSeed: true,
    title: "PF/ESIC compliance checklist for small employers",
    body: `Small employers can stay on track with a monthly routine:\n\n• Confirm which employees are covered and their wage ceilings (limits are revised from time to time — check the latest).\n• Prepare the monthly contribution statement and pay by the due date shown on the portal.\n• Keep payroll, challans and returns together for audit or inspection.\n• Update joiners/leavers promptly on the portals.\n\nKey takeaway: Make PF/ESIC a fixed monthly checklist, not a last-minute task.\n\n${VERIFY}`,
  },
  {
    id: "post_tds", authorId: "exp_delhi", tag: "Income Tax", createdAt: NOW - 5 * DAY, helpful: [], isSeed: true,
    title: "Common causes of TDS mismatch (and how to check them)",
    body: `A mismatch between TDS shown in your statement and what you claimed is a common cause of queries.\n\n• Wrong PAN/TAN quoted by the deductor.\n• Deductor filed late, or has not filed the statement yet.\n• Different financial-year or quarter tagging.\n• Your own claim differs from the credit actually appearing.\n\nSteps: compare your books with Form 26AS/AIS, ask the deductor to correct the statement, and keep correspondence.\n\nKey takeaway: Reconcile your books with the tax-credit statement before filing.\n\n${VERIFY}`,
  },
  {
    id: "post_naksha", authorId: "exp_arch_raipur", tag: "House Planning (Naksha)", createdAt: NOW - 1.5 * DAY, helpful: [], isSeed: true,
    title: "Before you finalise your house naksha: 6 checks for small plots",
    body: `A good plan for a small plot is mostly about light, air and movement.\n\n• Mark north and the road side first; it decides entry, staircase and parking.\n• Keep at least one cross-ventilation path through the main rooms.\n• Place the staircase so it does not cut the living area in half.\n• Plan toilets and kitchen near a common wet wall to save plumbing cost.\n• Leave space for future vertical expansion if you may add a floor.\n• Check local setback and height rules with the approving authority before drawings are final.\n\nKey takeaway: Fix orientation, ventilation and staircase first; décor can wait.\n\nRules differ by city — confirm with your local authority. General educational information only.`,
  },
  {
    id: "post_property_docs", authorId: "exp_law_raipur", tag: "Property Law", createdAt: NOW - 2.5 * DAY, helpful: [], isSeed: true,
    title: "Buying land or a house? Papers to ask for before paying an advance",
    body: `Most property disputes start with papers that were never checked.\n\n• Title chain: how the seller got the property, going back several transfers.\n• Latest land records / khasra details and the map of the plot.\n• Encumbrance details to see if there is a loan or charge on the property.\n• Approved layout or building plan, if it is a colony or flat.\n• Tax receipts and utility bills in the seller's name.\n\nKey takeaway: Pay an advance only after the title papers are checked by a professional.\n\nVerify the current rules in your state. General educational information only.`,
  },
  {
    id: "post_mf_basics", authorId: "exp_sebi_mumbai", tag: "Mutual Funds", createdAt: NOW - 3.5 * DAY, helpful: [], isSeed: true,
    title: "Mutual funds: match the fund type to your goal, not to last year's return",
    body: `Choosing a fund starts with the goal and the time you have.\n\n• Money needed within 1–3 years is usually kept in lower-risk options.\n• Long-term goals can take more equity exposure, but values go up and down.\n• Look at costs (expense ratio) and how consistent the fund has been, not just one year.\n• Review once a year instead of reacting to daily news.\n\nKey takeaway: Goal and time horizon decide the fund type.\n\nMutual fund investments are subject to market risks. Educational only — not a recommendation.`,
  },
  {
    id: "post_paddy", authorId: "exp_agri_durg", tag: "Crop Advisory", createdAt: NOW - 0.5 * DAY, helpful: [], isSeed: true,
    title: "धान की फसल में पीली पत्तियाँ: पहले ये 4 बातें जाँचें",
    body: `पीली पत्तियों के कई कारण हो सकते हैं, इसलिए दवा डालने से पहले कारण पहचानें।\n\n• खेत में पानी का स्तर — ज़्यादा या कम पानी दोनों से पत्तियाँ पीली होती हैं।\n• नाइट्रोजन की कमी — पुरानी (नीचे की) पत्तियाँ पहले पीली होती हैं।\n• कीट या रोग — पत्तियों पर धब्बे, धारियाँ या कीड़े देखें।\n• मिट्टी जाँच कार्ड के अनुसार ही खाद डालें।\n\nमुख्य बात: कारण पहचानकर ही उपचार करें; नज़दीकी कृषि विभाग से पुष्टि करें।`,
  },
];
