import type { Expert, RouterResult } from "@/types";

import { SPECIALIZATIONS } from "@/config";

/** Map free-text domain tags (from Gemini or demo rules) to expert specializations, across all domains. */
const TAG_RULES: { test: RegExp; specs: string[] }[] = [
  { test: /gst/i, specs: ["GST"] },
  { test: /scrutiny|notice|assessment|demand|show.?cause/i, specs: ["Scrutiny/Notices"] },
  { test: /income.?tax|itr|tds|tcs|refund/i, specs: ["Income Tax"] },
  { test: /roc|incorporat|private limited|mca|company registration/i, specs: ["ROC & Incorporation"] },
  { test: /llp|partnership/i, specs: ["LLP & Partnership"] },
  { test: /secretarial|board meeting|agm|annual return/i, specs: ["Secretarial Compliance"] },
  { test: /startup|funding|investor|esop/i, specs: ["Startup & Funding"] },
  { test: /\bpf\b|epf|esi|provident/i, specs: ["PF/ESIC"] },
  { test: /fema|foreign|export|import|nri|rbi/i, specs: ["FEMA"] },
  { test: /cost audit/i, specs: ["Cost Audit"] },
  { test: /costing|pricing|margin/i, specs: ["Costing & Pricing"] },
  { test: /inventory|stock valuation/i, specs: ["Inventory Valuation"] },
  { test: /(^|\s)audit/i, specs: ["Audit"] },
  { test: /carbon|esg|brsr|sustainab/i, specs: ["Carbon/ESG"] },
  { test: /tender|gem\b|bid/i, specs: ["Tenders"] },
  { test: /account|bookkeep|tally|books/i, specs: ["Accounting"] },
  { test: /property|land|plot|title|mutation|partition/i, specs: ["Property Law"] },
  { test: /divorce|family|maintenance|custody|marriage/i, specs: ["Family & Divorce"] },
  { test: /consumer|refund from seller|defective/i, specs: ["Consumer Complaints"] },
  { test: /civil|dispute|recovery suit|cheque bounce/i, specs: ["Civil Disputes"] },
  { test: /labour|salary not paid|employment|gratuity/i, specs: ["Labour Law"] },
  { test: /contract|agreement|rent agreement|lease/i, specs: ["Contracts & Agreements"] },
  { test: /trademark|copyright|patent|ipr|brand name/i, specs: ["Trademark & IPR"] },
  { test: /share market|stock market|\bstocks?\b|demat|trading/i, specs: ["Stock Market Basics"] },
  { test: /mutual fund|\bsip\b/i, specs: ["Mutual Funds"] },
  { test: /portfolio/i, specs: ["Portfolio Review"] },
  { test: /retire|pension/i, specs: ["Retirement Planning"] },
  { test: /insurance|policy|term plan|health cover/i, specs: ["Insurance Planning"] },
  { test: /loan|emi/i, specs: ["Loans & EMI"] },
  { test: /budget|saving/i, specs: ["Household Budgeting"] },
  { test: /naksha|house plan|floor plan|layout|map of house/i, specs: ["House Planning (Naksha)"] },
  { test: /building permission|sanction|approval of plan/i, specs: ["Building Permission"] },
  { test: /interior|modular kitchen|wardrobe/i, specs: ["Interior Design"] },
  { test: /vastu/i, specs: ["Vastu-aligned Layouts"] },
  { test: /renovat/i, specs: ["Renovation"] },
  { test: /structur|beam|column|slab/i, specs: ["Structural Design"] },
  { test: /crack|seepage|leak|damp/i, specs: ["Cracks & Seepage"] },
  { test: /estimate|boq|construction cost/i, specs: ["Cost Estimation (BOQ)"] },
  { test: /foundation|soil test for building/i, specs: ["Soil & Foundation"] },
  { test: /solar/i, specs: ["Rooftop Solar"] },
  { test: /electric|wiring|load/i, specs: ["Electrical Load Planning"] },
  { test: /website|\bapp\b|software|mobile app/i, specs: ["Website & App Development"] },
  { test: /cloud|devops|server/i, specs: ["Cloud & DevOps"] },
  { test: /cyber|hack|fraud online|phishing/i, specs: ["Cyber Security Basics"] },
  { test: /health|fever|pain|bp|sugar|diabetes|symptom|doctor/i, specs: ["General Health Queries"] },
  { test: /lab report|blood test|report/i, specs: ["Lab Report Explanation"] },
  { test: /diet|weight|lifestyle/i, specs: ["Lifestyle & Diet"] },
  { test: /crop|paddy|dhan|farming|kheti|fertili[sz]er|pest/i, specs: ["Crop Advisory"] },
  { test: /soil/i, specs: ["Soil Testing"] },
  { test: /scheme|kisan|subsidy/i, specs: ["Govt Farm Schemes"] },
  { test: /organic/i, specs: ["Organic Farming"] },
  { test: /career|course|after 12th|job/i, specs: ["Career Guidance"] },
  { test: /exam|upsc|neet|jee|ssc/i, specs: ["Competitive Exams"] },
  { test: /abroad|visa for study|ielts/i, specs: ["Study Abroad"] },
  { test: /resume|interview|cv/i, specs: ["Resume & Interview"] },
  { test: /valuation|market value/i, specs: ["Property Valuation"] },
  { test: /registry|registration of property|stamp duty/i, specs: ["Property Registration"] },
  { test: /home loan/i, specs: ["Home Loan Documents"] },
  { test: /rera|builder delay|possession/i, specs: ["RERA Queries"] },
];

const SPEC_LOWER = new Map(SPECIALIZATIONS.map((s) => [s.toLowerCase(), s]));

export function tagsToSpecs(tags: string[]): string[] {
  const out = new Set<string>();
  for (const t of tags) {
    const exact = SPEC_LOWER.get(t.trim().toLowerCase());
    if (exact) { out.add(exact); continue; }
    for (const r of TAG_RULES) if (r.test.test(t)) r.specs.forEach((s) => out.add(s));
  }
  return [...out];
}

const CITIES = ["Raipur", "Bhilai", "Durg", "Bilaspur", "Mumbai", "Pune", "Nagpur", "Bengaluru", "Bangalore", "Delhi", "Ahmedabad", "Chennai", "Hyderabad", "Kolkata", "Jaipur", "Lucknow", "Patna", "Indore"];
export function cityFromText(text: string): string | undefined {
  const c = CITIES.find((x) => new RegExp(x, "i").test(text));
  return c === "Bangalore" ? "Bengaluru" : c;
}

export interface MatchedExpert { expert: Expert; score: number; why: string }

export function rankExperts(
  experts: Expert[],
  analysis: Pick<RouterResult, "domain_tags" | "detected_language" | "is_chhattisgarhi_likely">,
  opts: { clientCity?: string | undefined; clientLanguage?: string | undefined; textCity?: string | undefined } = {},
): MatchedExpert[] {
  const needed = tagsToSpecs(analysis.domain_tags);
  const cgUser = analysis.is_chhattisgarhi_likely || opts.clientLanguage === "Chhattisgarhi";
  const lang = analysis.detected_language;
  const now = Date.now();

  return experts
    .map((e) => {
      const matched = needed.filter((s) => e.specializations.includes(s));
      const overlap = needed.length ? matched.length / needed.length : 0;

      let langScore = 0;
      if (cgUser) {
        if (e.languages.includes("Chhattisgarhi")) langScore = 1;
        else if (e.languages.includes("Hindi")) langScore = 0.6;
      } else if (e.languages.includes(lang)) langScore = 1;
      else if ((lang === "Hinglish" || lang === "Hindi") && e.languages.includes("Hindi")) langScore = 0.8;
      else if (e.languages.includes("English")) langScore = 0.4;

      const online = e.status === "Online" ? 1 : 0;
      const ageDays = (now - e.updatedAt) / 86_400_000;
      const recency = Math.max(0, 1 - ageDays / 365);

      const quality = Math.min(1, (e.rating || 0) / 5);
      const score = 0.6 * overlap + 0.22 * langScore + 0.1 * online + 0.05 * quality + 0.03 * recency;
            // A city named in the problem text is a real preference; the profile city is only a tie-breaker.
      const cityBonus = opts.textCity && opts.textCity === e.city ? 0.03 : opts.clientCity && opts.clientCity === e.city ? 0.0005 : 0;

      const why: string[] = [];
      if (matched.length) why.push(`Covers ${matched.join(", ")}`);
      if (langScore >= 0.8) why.push(`speaks ${cgUser && e.languages.includes("Chhattisgarhi") ? "Chhattisgarhi" : lang === "Hinglish" ? "Hindi" : lang}`);
      if (e.status === "Online") why.push("online now");
      if (cityBonus) why.push(`based in ${e.city}`);
      return { expert: e, score: score + cityBonus, why: why.join(" · ") || "General match" };
    })
    .sort((a, b) => b.score - a.score);
}
