// Single place for tunable constants.
// Use the latest Gemini Flash model available — change ONLY here (and in src/server/ai.server.ts).
export const GEMINI_MODEL = "gemini-2.5-flash";
export const APP_NAME = "IndianExpert.com";
export const GST_RATE = 0.18; // demo — verify applicability
export const AI_TIMEOUT_MS = 15_000;
export const WELCOME_BALANCE = 500;
export const MIN_SESSION_MINUTES = 5; // wallet must cover at least this many minutes (incl. GST) to start
export const LOW_BALANCE_MINUTES = 2;
export const MIN_RATE = 1; // ₹/min. There is NO upper limit — experts set any rate.
export const RECHARGE_AMOUNTS = [100, 200, 500, 1000, 2000, 5000, 10000, 25000] as const;

export type DemoSpeed = 1 | 30;
// 1x  => real time: 1 real minute = 1 billed minute
// 30x => fast-forward for demos: 2 real seconds = 1 billed minute
export const DEMO_SPEED_DEFAULT: DemoSpeed = 1;

export const AI_DISCLAIMER = "AI-generated, for guidance only — not a professional opinion.";
export const ETHICS_DISCLAIMER =
  "IndianExpert.com is a prototype. All expert profiles, ratings and posts are fictional demo data, and the wallet uses demo money. Content is educational and for doubt-clearing only — it is not a professional opinion or engagement. Listed professionals must follow their own regulator's code of conduct (ICAI, ICSI, ICMAI, Bar Council of India, SEBI, Council of Architecture, NMC and others). Not for emergencies — call 112.";

export interface Category {
  id: string;
  name: string;
  short: string;
  icon: string; // lucide icon name, resolved in components/CategoryIcon
  credentialLabel: string;
  badgePrefix: string;
  specializations: string[];
  note?: string;
}

export const CATEGORIES: Category[] = [
  { id: "ca", name: "Chartered Accountant", short: "CA", icon: "Calculator", credentialLabel: "ICAI Membership No.", badgePrefix: "ICAI",
    specializations: ["GST", "Income Tax", "Scrutiny/Notices", "Audit", "Accounting", "Tenders", "PF/ESIC", "FEMA", "Startup & Funding", "Carbon/ESG"] },
  { id: "cs", name: "Company Secretary", short: "CS", icon: "Building2", credentialLabel: "ICSI Membership No.", badgePrefix: "ICSI",
    specializations: ["ROC & Incorporation", "Secretarial Compliance", "LLP & Partnership", "Corporate Governance"] },
  { id: "cma", name: "Cost & Management Accountant", short: "CMA", icon: "PieChart", credentialLabel: "ICMAI Membership No.", badgePrefix: "ICMAI",
    specializations: ["Cost Audit", "Costing & Pricing", "Inventory Valuation", "MIS & Budgeting"] },
  { id: "lawyer", name: "Lawyer / Advocate", short: "Lawyer", icon: "Scale", credentialLabel: "Bar Council Enrolment No.", badgePrefix: "BCI",
    specializations: ["Property Law", "Family & Divorce", "Civil Disputes", "Consumer Complaints", "Labour Law", "Contracts & Agreements", "Trademark & IPR"] },
  { id: "sebi", name: "SEBI Registered Investment Adviser", short: "SEBI RIA", icon: "TrendingUp", credentialLabel: "SEBI Registration No. (INA…)", badgePrefix: "SEBI",
    specializations: ["Stock Market Basics", "Mutual Funds", "Portfolio Review", "Retirement Planning"],
    note: "Educational only — no stock tips, no assured returns." },
  { id: "planner", name: "Financial & Insurance Planner", short: "Planner", icon: "PiggyBank", credentialLabel: "Certification (e.g. CFP / IRDAI licence)", badgePrefix: "FP",
    specializations: ["Insurance Planning", "Loans & EMI", "Tax-saving Investments", "Household Budgeting"] },
  { id: "architect", name: "Architect", short: "Architect", icon: "DraftingCompass", credentialLabel: "Council of Architecture (COA) Reg. No.", badgePrefix: "COA",
    specializations: ["House Planning (Naksha)", "Building Permission", "Interior Design", "Vastu-aligned Layouts", "Renovation"] },
  { id: "civil", name: "Civil / Structural Engineer", short: "Civil Engg.", icon: "HardHat", credentialLabel: "Degree / IEI Membership No.", badgePrefix: "IEI",
    specializations: ["Structural Design", "Cost Estimation (BOQ)", "Site Inspection", "Cracks & Seepage", "Soil & Foundation"] },
  { id: "electrical", name: "Electrical & Solar Engineer", short: "Electrical", icon: "Zap", credentialLabel: "Degree / Electrical Licence No.", badgePrefix: "ELEC",
    specializations: ["Rooftop Solar", "Electrical Load Planning", "Energy Audit"] },
  { id: "tech", name: "Software / IT Engineer", short: "IT Engg.", icon: "Code2", credentialLabel: "Degree / Certifications", badgePrefix: "TECH",
    specializations: ["Website & App Development", "Cloud & DevOps", "Cyber Security Basics", "AI & Data Careers"] },
  { id: "doctor", name: "Doctor (General Physician)", short: "Doctor", icon: "Stethoscope", credentialLabel: "NMC / State Medical Council Reg. No.", badgePrefix: "NMC",
    specializations: ["General Health Queries", "Lab Report Explanation", "Lifestyle & Diet"],
    note: "Not for emergencies — call 108 / 112." },
  { id: "agri", name: "Agriculture Expert", short: "Agri", icon: "Sprout", credentialLabel: "Degree (B.Sc./M.Sc. Agriculture)", badgePrefix: "AGRI",
    specializations: ["Crop Advisory", "Soil Testing", "Govt Farm Schemes", "Organic Farming"] },
  { id: "career", name: "Career & Education Counsellor", short: "Career", icon: "GraduationCap", credentialLabel: "Certification / Experience", badgePrefix: "CAREER",
    specializations: ["Career Guidance", "Competitive Exams", "Study Abroad", "Resume & Interview"] },
  { id: "property", name: "Property Valuer & Real Estate", short: "Property", icon: "Home", credentialLabel: "Registered Valuer No.", badgePrefix: "VAL",
    specializations: ["Property Valuation", "Property Registration", "Home Loan Documents", "RERA Queries"] },
  { id: "other", name: "Other Expert", short: "Other", icon: "Sparkles", credentialLabel: "Credential / Experience", badgePrefix: "EXP",
    specializations: ["General Consultation"] },
];

export const DEFAULT_CATEGORY = "ca";
export const getCategory = (id?: string): Category =>
  CATEGORIES.find((c) => c.id === id) ?? CATEGORIES[0]!;
export const SPECIALIZATIONS: string[] = CATEGORIES.flatMap((c) => c.specializations);
export function categoryOfSpec(spec: string): Category | undefined {
  return CATEGORIES.find((c) => c.specializations.includes(spec));
}

export const LANGUAGES = [
  "Hindi", "English", "Hinglish", "Chhattisgarhi", "Marathi", "Gujarati", "Tamil",
  "Telugu", "Kannada", "Malayalam", "Bengali", "Punjabi", "Odia",
] as const;

// BCP-47 codes for Web Speech API. Chhattisgarhi uses hi-IN.
export const SPEECH_LANG: Record<string, string> = {
  Hindi: "hi-IN", English: "en-IN", Hinglish: "en-IN", Chhattisgarhi: "hi-IN", Marathi: "mr-IN",
  Gujarati: "gu-IN", Tamil: "ta-IN", Telugu: "te-IN", Kannada: "kn-IN", Malayalam: "ml-IN",
  Bengali: "bn-IN", Punjabi: "pa-IN", Odia: "or-IN",
};
