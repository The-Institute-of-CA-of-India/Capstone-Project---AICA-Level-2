import { z } from "zod";
import { AI_DISCLAIMER, AI_TIMEOUT_MS, categoryOfSpec } from "@/config";
import { tagsToSpecs } from "./matching";
import { intakeQuestion, intakeSet } from "./intake";
import type { AiResult, BriefCard, ChatMsg, PolishResult, RouterResult, SummaryResult, TriageTurn } from "@/types";

/* ------------------------------------------------------------------ */
/* Server-route caller (/api/*). Keys live ONLY in server-side secrets. */
/* Any failure => caller falls back to the built-in Demo AI.            */
/* ------------------------------------------------------------------ */
async function callFn<T>(name: string, body: unknown, schema: z.ZodType<T>): Promise<T> {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), AI_TIMEOUT_MS);
  try {
    const res = await fetch(`/api/${name}`, {
      method: "POST",
      signal: ctl.signal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(`fn-${res.status}`);
    const json = await res.json();
    if (json?.mode === "demo") throw new Error("Live AI is not configured; use Demo AI");
    if (json?.error) throw new Error(String(json.error));
    return schema.parse(json);
  } finally {
    clearTimeout(timer);
  }
}

/* ------------------------------------------------------------------ */
/* Schemas                                                             */
/* ------------------------------------------------------------------ */
const routerSchema = z.object({
  detected_language: z.string(),
  is_chhattisgarhi_likely: z.boolean(),
  english_translation: z.string(),
  intent_summary: z.string(),
  domain_tags: z.array(z.string()),
  urgency: z.enum(["low", "medium", "high"]),
  suggested_documents: z.array(z.string()),
  confidence: z.number().min(0).max(1),
});

const polishSchema = z.object({
  title: z.string(),
  sections: z.array(z.object({ heading: z.string(), text: z.string() })).min(1),
  key_takeaway: z.string(),
  verify_line: z.string(),
});

const triageQSchema = z.object({ reply: z.string() });
const briefSchema = z.object({
  issueSummary: z.string(),
  domainTags: z.array(z.string()),
  keyFacts: z.array(z.string()),
  documentsAvailable: z.array(z.string()),
  urgency: z.string(),
  questionsForCA: z.array(z.string()),
  documentChecklist: z.array(z.string()),
});
const summarySchema = z.object({
  summary: z.string(),
  key_points: z.array(z.string()),
  action_plan: z.array(z.object({ task: z.string(), owner: z.enum(["Client", "Expert"]), due_hint: z.string() })),
  documents_to_arrange: z.array(z.string()),
  follow_up_questions: z.array(z.string()),
  disclaimer: z.string(),
});

async function withRetry<T>(fn: () => Promise<T>): Promise<T> {
  try { return await fn(); } catch (e) {
    if (e instanceof z.ZodError) return await fn(); // retry once on invalid JSON
    throw e;
  }
}

/* ------------------------------------------------------------------ */
/* 1. Problem router                                                   */
/* ------------------------------------------------------------------ */
const CG_WORDS = /(मोला|मोर|हावय|हावे|हे\b|का करना चाही|करना चाही|तुमन|नइ|अउ|बर\b|काबर|कइसे|आए हे|आय हे)/;
const HI_ROMAN = /\b(mujhe|mera|meri|kya|kaise|karu|karna|aaya|hai|nahi|chahiye|ka|ke|ki|se|ko|hum|aap|batao|notice aaya|reply)\b/i;

export function demoRoute(text: string, uiLang?: string): RouterResult {
  const t = text.trim();
  const hasDev = /[ऀ-ॿ]/.test(t);
  const hasLatin = /[A-Za-z]/.test(t);
  const cg = hasDev && CG_WORDS.test(t);
  let lang = "English";
  if (cg) lang = "Chhattisgarhi";
  else if (hasDev) lang = /(आहे|काय|मला)/.test(t) ? "Marathi" : "Hindi";
  else if (/[஀-௿]/.test(t)) lang = "Tamil";
  else if (/[ఀ-౿]/.test(t)) lang = "Telugu";
  else if (/[઀-૿]/.test(t)) lang = "Gujarati";
  else if (/[ಀ-೿]/.test(t)) lang = "Kannada";
  else if (/[ঀ-৿]/.test(t)) lang = "Bengali";
  else if (hasLatin && HI_ROMAN.test(t)) lang = "Hinglish";
  else if (uiLang && uiLang !== "Auto-detect") lang = uiLang;

  const low = t.toLowerCase();
  const tags: string[] = [];
  const docs: string[] = [];
  const has = (re: RegExp) => re.test(low) || re.test(t);
  const notice = has(/notice|नोटिस|नोटीस|show.?cause/);
  const urgentHealth = has(/chest pain|सीने में दर्द|breathless|सांस नहीं|unconscious|बेहोश|bleeding|खून बह/);
  if (has(/gst|जीएसटी|जी\.?एस\.?टी/)) {
    tags.push(notice ? "GST Notice" : "GST");
    docs.push("The notice copy and its reference number", "GST returns for the period", "Purchase and sales invoices", "ITC reconciliation (books vs GSTR-2B)");
  }
  if (has(/income.?tax|इनकम टैक्स|आयकर|\bitr\b|scrutiny|स्क्रूटनी|\btds\b/)) {
    tags.push(has(/scrutiny|स्क्रूटनी|notice|नोटिस/) ? "Income Tax Scrutiny" : "Income Tax");
    docs.push("Notice copy from the income-tax portal", "Filed return and computation", "Form 26AS / AIS", "Bank statements and supporting proofs");
  }
  if (has(/private limited|pvt|company|कंपनी|llp|incorporat|register|roc/)) {
    tags.push("ROC Incorporation");
    docs.push("PAN and ID/address proof of directors", "Proposed company names", "Registered office proof");
  }
  if (has(/\bpf\b|\bepf\b|esic|\besi\b|प्रोविडेंट/)) { tags.push("PF/ESIC"); docs.push("Wage register", "Challans and monthly returns"); }
  if (has(/fema|foreign|export|import|nri/)) { tags.push("FEMA"); docs.push("Foreign remittance records", "Bank advice / FIRC"); }
  if (has(/tender|टेंडर|\bgem\b/)) { tags.push("Tenders"); docs.push("Tender document", "Eligibility and turnover certificates"); }
  if (has(/audit|ऑडिट/)) { tags.push("Audit"); docs.push("Trial balance", "Ledgers and bank statements"); }
  if (has(/carbon|esg|brsr/)) { tags.push("Carbon/ESG"); docs.push("Energy and fuel consumption data"); }
  // ---- non-finance domains (keywords in English, Hindi and Chhattisgarhi)
  const rules: [RegExp, string, string[]][] = [
    [/naksha|नक्शा|नक्सा|house plan|floor plan|मकान का प्लान/, "House Planning (Naksha)", ["Plot size and direction (north/road side)", "Photos of the plot", "Any rough sketch you have"]],
    [/building permission|भवन अनुज्ञा|sanction|नक्शा पास/, "Building Permission", ["Ownership papers of the plot", "Proposed drawings", "Local authority forms"]],
    [/interior|इंटीरियर|modular kitchen|wardrobe/, "Interior Design", ["Floor plan with measurements", "Photos of the rooms", "Budget range"]],
    [/renovat|मरम्मत|रिनोवेशन/, "Renovation", ["Photos of the area", "Approximate budget"]],
    [/crack|दरार|seepage|सीलन|leak|लीकेज|damp/, "Cracks & Seepage", ["Close-up photos of cracks/seepage", "Age of the building", "When the problem started"]],
    [/structur|beam|column|slab|स्लैब|कॉलम/, "Structural Design", ["Structural drawings if available", "Photos of the area"]],
    [/estimate|boq|construction cost|निर्माण लागत|लागत/, "Cost Estimation (BOQ)", ["Drawings / plan", "Contractor's estimate"]],
    [/solar|सोलर/, "Rooftop Solar", ["Last 6–12 months' electricity bills", "Roof photos and size"]],
    [/wiring|वायरिंग|electric load|बिजली का लोड/, "Electrical Load Planning", ["List of appliances", "Electricity bill"]],
    [/divorce|तलाक|maintenance|भरण.?पोषण|custody|family dispute|पारिवारिक/, "Family & Divorce", ["Marriage certificate / proof", "Any notices or court papers", "Timeline of events"]],
    [/property|प्रॉपर्टी|ज़मीन|जमीन|भूमि|plot|प्लॉट|मकान|title|बंटवारा|partition|रजिस्ट्री|registry/, "Property Law", ["Sale deed / title papers", "Land records (khasra/B1)", "Tax receipts"]],
    [/consumer|उपभोक्ता|defective|refund nahi|रिफंड नहीं/, "Consumer Complaints", ["Bill / invoice", "Warranty card", "Emails or chats with the seller"]],
    [/salary not paid|वेतन नहीं|labour|श्रम|gratuity|ग्रेच्युटी|termination/, "Labour Law", ["Appointment letter", "Salary slips", "Termination or notice letter"]],
    [/agreement|अनुबंध|contract|rent agreement|किराया/, "Contracts & Agreements", ["Draft or signed agreement", "Payment records"]],
    [/trademark|ट्रेडमार्क|copyright|patent|brand name/, "Trademark & IPR", ["Brand name and logo", "Date of first use"]],
    [/mutual fund|म्यूचुअल फंड|\bsip\b/, "Mutual Funds", ["Current investments list", "Your goals and time horizon"]],
    [/share market|शेयर|stock market|\bstocks?\b|demat|डीमैट/, "Stock Market Basics", ["Demat holdings statement (if any)", "Your goals and risk comfort"]],
    [/portfolio|पोर्टफोलियो/, "Portfolio Review", ["Holdings statement", "Goals and time horizon"]],
    [/retire|रिटायर|pension|पेंशन/, "Retirement Planning", ["Current savings and investments", "Monthly expenses"]],
    [/insurance|बीमा|term plan|health cover|policy/, "Insurance Planning", ["Existing policy documents", "Family members and ages"]],
    [/loan|लोन|ऋण|emi|ईएमआई/, "Loans & EMI", ["Loan sanction letter / statement", "Monthly income and expenses"]],
    [/website|वेबसाइट|mobile app|\bapp\b|software|सॉफ्टवेयर/, "Website & App Development", ["What the website/app should do", "Examples you like", "Budget and timeline"]],
    [/cyber|hack|हैक|online fraud|ऑनलाइन धोखा|phishing|otp fraud/, "Cyber Security Basics", ["Screenshots of messages/transactions", "Date and time of the incident"]],
    [/lab report|blood test|ब्लड टेस्ट|रिपोर्ट|report/, "Lab Report Explanation", ["The lab report (photo/PDF)", "Current medicines"]],
    [/fever|बुखार|pain|दर्द|\bbp\b|sugar|शुगर|diabetes|cough|खांसी|health|तबीयत|सेहत/, "General Health Queries", ["Symptoms and since when", "Current medicines", "Recent reports"]],
    [/diet|डाइट|weight|वजन|lifestyle/, "Lifestyle & Diet", ["Current routine and meals", "Any reports"]],
    [/crop|फसल|paddy|धान|kheti|खेती|farming|किसान|kisan|pest|कीट|fertili[sz]er|खाद|पत्ती|पत्तियाँ/, "Crop Advisory", ["Crop, variety and sowing date", "Photos of affected plants", "Fertiliser/pesticide used"]],
    [/soil test|मिट्टी/, "Soil Testing", ["Soil health card (if any)", "Field area"]],
    [/scheme|योजना|subsidy|सब्सिडी/, "Govt Farm Schemes", ["Land records", "Aadhaar-linked bank details (do not share numbers in chat)"]],
    [/career|करियर|कैरियर|after 12th|12वीं के बाद|course|कोर्स|job|नौकरी/, "Career Guidance", ["Marks / qualifications", "Interests and constraints"]],
    [/exam|परीक्षा|upsc|neet|jee|ssc|psc/, "Competitive Exams", ["Target exam and year", "Current preparation level"]],
    [/study abroad|विदेश में पढ़ाई|ielts|visa/, "Study Abroad", ["Academic records", "Budget and preferred countries"]],
    [/resume|cv|interview|इंटरव्यू/, "Resume & Interview", ["Current resume", "Target role"]],
    [/valuation|मूल्यांकन|market value|बाजार मूल्य/, "Property Valuation", ["Property papers", "Location and area details"]],
    [/home loan|होम लोन/, "Home Loan Documents", ["Property papers", "Income proof"]],
    [/rera|builder|बिल्डर|possession|पजेशन/, "RERA Queries", ["Builder-buyer agreement", "Payment receipts"]],
    [/cost audit|costing|लागत लेखा|pricing|margin/, "Costing & Pricing", ["Product-wise cost sheet", "Purchase and production data"]],
    [/\bllp\b|partnership|साझेदारी/, "LLP & Partnership", ["Partnership deed (if any)", "Partner details"]],
  ];
  for (const [re, tag, d] of rules) if (has(re) && !tags.includes(tag)) { tags.push(tag); docs.push(...d); }
  if (!tags.length) { tags.push("General Consultation"); docs.push("Any documents or photos related to your question"); }

  const urgent = has(/urgent|deadline|last date|आखिरी|अंतिम|जल्दी|आज|kal|कल|notice|नोटिस/);
  return {
    detected_language: lang,
    is_chhattisgarhi_likely: cg,
    english_translation:
      lang === "English" ? t : `(Demo translation) The user asks for guidance about: ${tags.join(", ")}${notice ? " — a notice has been received" : ""}.${urgentHealth ? " Possible emergency symptoms — call 108/112 now." : ""}`,
    intent_summary: `User needs general guidance on ${tags.join(" / ")}${notice ? " after receiving a notice" : ""}.`,
    domain_tags: tags,
    urgency: urgentHealth || (urgent && notice) ? "high" : urgent ? "medium" : "low",
    suggested_documents: [...new Set(docs)],
    confidence: 0.62,
  };
}

export async function routeProblem(text: string, uiLanguage = "Auto-detect"): Promise<AiResult<RouterResult>> {
  try {
    const data = await withRetry(() => callFn("gemini-router", { text, uiLanguage }, routerSchema));
    return { data, source: "gemini" };
  } catch {
    return { data: demoRoute(text, uiLanguage), source: "demo" };
  }
}

/* ------------------------------------------------------------------ */
/* 2. External-expert helpers (no scraping, no automation)             */
/* ------------------------------------------------------------------ */
function professionFor(tags: string[]): string {
  const spec = tagsToSpecs(tags)[0];
  const cat = spec ? categoryOfSpec(spec) : undefined;
  return (cat?.name ?? "consultant").replace(/\s*\(.*\)/, "").split(" / ")[0]!.toLowerCase();
}

export function buildBooleanQuery(tags: string[], city?: string): string {
  const terms = tags.map((t) => `"${t}"`).concat(tags.length ? [] : ['"consultation"']);
  const topical = terms.length > 1 ? `(${terms.join(" OR ")})` : terms[0];
  return `site:linkedin.com/in/ "${professionFor(tags)}" ${topical}${city ? ` "${city}"` : ""}`;
}

export function buildOutreachNote(tags: string[], city: string | undefined, lang: string): { en: string; local: string } {
  const topic = tags[0] ?? "a general query";
  let en = `Hello, I'm from ${city ?? "India"} and have a general doubt on ${topic}. May I connect to ask a few questions? Thank you.`;
  if (en.length > 200) en = `Hello, I have a doubt on ${topic}. May I connect to ask a few questions? Thank you.`;
  const hi = `नमस्ते जी, मुझे ${topic} पर एक सामान्य शंका है। क्या मैं जुड़कर कुछ प्रश्न पूछ सकता/सकती हूँ? धन्यवाद।`;
  const cg = `नमस्ते जी, मोला ${topic} बर एक शंका हे। का मैं जुड़ के कुछ पूछ सकथौं? धन्यवाद।`;
  let local = lang === "Chhattisgarhi" ? cg : lang === "Hinglish" ? `Namaste ji, mujhe ${topic} par ek doubt hai. Kya main connect karke kuch sawal puch sakta/sakti hoon? Dhanyavaad.` : hi;
  if (lang === "English") local = en;
  if (local.length > 200) local = local.slice(0, 197) + "…";
  return { en: en.slice(0, 200), local };
}

/* ------------------------------------------------------------------ */
/* 3. Post polish                                                      */
/* ------------------------------------------------------------------ */
export function demoPolish(title: string, body: string): PolishResult {
  const parts = body.split(/\n{2,}|\n(?=•|-|\d+\.)/).map((s) => s.replace(/^[•\-\d.\s]+/, "").trim()).filter(Boolean);
  const chunks = (parts.length ? parts : [body.trim() || "Add your notes here."]).slice(0, 4);
  return {
    title: title.trim() || "Educational note",
    sections: chunks.map((c, i) => ({ heading: ["Overview", "Key points", "Practical tips", "Common doubts"][i] ?? `Point ${i + 1}`, text: c })),
    key_takeaway: ((chunks[0] ?? "").split(/[.।]/)[0] ?? "").slice(0, 160) || "Read the notice or rule carefully before acting.",
    verify_line: "Verify the latest law, rules and notifications before acting — this is general educational information, not professional advice.",
  };
}

export function polishToBody(p: PolishResult): string {
  return `${p.sections.map((s) => `${s.heading}\n${s.text}`).join("\n\n")}\n\nKey takeaway: ${p.key_takeaway}\n\n${p.verify_line}`;
}

export async function polishPost(title: string, body: string): Promise<AiResult<PolishResult>> {
  try {
    const data = await withRetry(() => callFn("gemini-polish", { title, body }, polishSchema));
    return { data, source: "gemini" };
  } catch {
    return { data: demoPolish(title, body), source: "demo" };
  }
}

/* ------------------------------------------------------------------ */
/* 4. Pre-call triage (Sarvam)                                         */
/* ------------------------------------------------------------------ */
// Generic intake questions that fit every domain (tax, law, construction, health, farming, careers…).
const Q: Record<string, [string, string, string]> = {
  Hindi: ["यह समस्या कब से है, और क्या कोई अंतिम तारीख या ज़रूरी तिथि है?", "मुख्य जानकारी बताइए — जैसे जगह, राशि, आकार या अवधि (जो लागू हो)।", "आपके पास अभी कौन-से दस्तावेज़, रिपोर्ट या फ़ोटो हैं?"],
  Chhattisgarhi: ["ये समस्या कब ले हे, अउ कोनो आखिरी तारीख या जरूरी दिन हे का?", "मुख्य बात बतावव — जइसे जगा, रकम, आकार या अवधि (जउन लागू होय)।", "तोर करा अभी कोन-कोन से कागज, रिपोर्ट या फोटो हावय?"],
  English: ["Since when has this been an issue, and is there any deadline or important date?", "Please share the key details — e.g. place, amount, size or period, whichever applies.", "Which documents, reports or photos do you already have?"],
  Hinglish: ["Yeh problem kab se hai, aur koi deadline ya important date hai kya?", "Main details batayein — jaise jagah, amount, size ya period (jo bhi lagu ho).", "Aapke paas abhi kaun-se documents, reports ya photos hain?"],
  Marathi: ["ही समस्या केव्हापासून आहे, आणि काही अंतिम तारीख किंवा महत्त्वाची तारीख आहे का?", "मुख्य माहिती सांगा — जसे ठिकाण, रक्कम, आकार किंवा कालावधी (जे लागू असेल).", "तुमच्याकडे सध्या कोणती कागदपत्रे, अहवाल किंवा फोटो आहेत?"],
  Gujarati: ["આ સમસ્યા ક્યારથી છે, અને કોઈ છેલ્લી તારીખ કે મહત્વની તારીખ છે?", "મુખ્ય વિગતો જણાવો — જેમ કે સ્થળ, રકમ, માપ કે સમયગાળો (જે લાગુ પડે).", "તમારી પાસે હાલ કયા દસ્તાવેજો, રિપોર્ટ કે ફોટા છે?"],
  Tamil: ["இந்த பிரச்சினை எப்போதிலிருந்து உள்ளது, ஏதேனும் கடைசி தேதி அல்லது முக்கிய தேதி உள்ளதா?", "முக்கிய விவரங்களைச் சொல்லுங்கள் — இடம், தொகை, அளவு அல்லது காலம் (பொருந்துவது).", "உங்களிடம் இப்போது என்ன ஆவணங்கள், அறிக்கைகள் அல்லது புகைப்படங்கள் உள்ளன?"],
  Telugu: ["ఈ సమస్య ఎప్పటి నుంచి ఉంది, ఏదైనా చివరి తేదీ లేదా ముఖ్యమైన తేదీ ఉందా?", "ముఖ్య వివరాలు చెప్పండి — ప్రదేశం, మొత్తం, పరిమాణం లేదా కాలం (వర్తించేది).", "ప్రస్తుతం మీ వద్ద ఏ పత్రాలు, రిపోర్టులు లేదా ఫోటోలు ఉన్నాయి?"],
  Kannada: ["ಈ ಸಮಸ್ಯೆ ಯಾವಾಗಿನಿಂದ ಇದೆ, ಯಾವುದಾದರೂ ಕೊನೆಯ ದಿನಾಂಕ ಅಥವಾ ಮುಖ್ಯ ದಿನಾಂಕ ಇದೆಯೇ?", "ಮುಖ್ಯ ವಿವರಗಳನ್ನು ತಿಳಿಸಿ — ಸ್ಥಳ, ಮೊತ್ತ, ಗಾತ್ರ ಅಥವಾ ಅವಧಿ (ಅನ್ವಯವಾಗುವುದು).", "ಈಗ ನಿಮ್ಮ ಬಳಿ ಯಾವ ದಾಖಲೆಗಳು, ವರದಿಗಳು ಅಥವಾ ಫೋಟೋಗಳಿವೆ?"],
  Malayalam: ["ഈ പ്രശ്നം എപ്പോൾ മുതലാണ്, എന്തെങ്കിലും അവസാന തീയതിയോ പ്രധാന തീയതിയോ ഉണ്ടോ?", "പ്രധാന വിവരങ്ങൾ പറയൂ — സ്ഥലം, തുക, വലുപ്പം അല്ലെങ്കിൽ കാലയളവ് (ബാധകമായത്).", "ഇപ്പോൾ നിങ്ങളുടെ കയ്യിൽ ഏതൊക്കെ രേഖകൾ, റിപ്പോർട്ടുകൾ അല്ലെങ്കിൽ ഫോട്ടോകൾ ഉണ്ട്?"],
  Bengali: ["এই সমস্যা কবে থেকে, এবং কোনো শেষ তারিখ বা গুরুত্বপূর্ণ তারিখ আছে কি?", "মূল তথ্য জানান — যেমন জায়গা, টাকার পরিমাণ, মাপ বা সময়কাল (যা প্রযোজ্য)।", "আপনার কাছে এখন কোন কোন নথি, রিপোর্ট বা ছবি আছে?"],
  Punjabi: ["ਇਹ ਸਮੱਸਿਆ ਕਦੋਂ ਤੋਂ ਹੈ, ਅਤੇ ਕੀ ਕੋਈ ਆਖਰੀ ਤਾਰੀਖ ਜਾਂ ਜ਼ਰੂਰੀ ਤਾਰੀਖ ਹੈ?", "ਮੁੱਖ ਜਾਣਕਾਰੀ ਦੱਸੋ — ਜਿਵੇਂ ਥਾਂ, ਰਕਮ, ਆਕਾਰ ਜਾਂ ਮਿਆਦ (ਜੋ ਲਾਗੂ ਹੋਵੇ)।", "ਇਸ ਵੇਲੇ ਤੁਹਾਡੇ ਕੋਲ ਕਿਹੜੇ ਦਸਤਾਵੇਜ਼, ਰਿਪੋਰਟਾਂ ਜਾਂ ਫੋਟੋਆਂ ਹਨ?"],
  Odia: ["ଏହି ସମସ୍ୟା କେବେଠାରୁ ଅଛି, ଏବଂ କୌଣସି ଶେଷ ତାରିଖ ବା ଜରୁରୀ ତାରିଖ ଅଛି କି?", "ମୁଖ୍ୟ ବିବରଣୀ କୁହନ୍ତୁ — ଯେପରି ସ୍ଥାନ, ରାଶି, ଆକାର କିମ୍ବା ଅବଧି (ଯାହା ପ୍ରଯୁଜ୍ୟ)।", "ବର୍ତ୍ତମାନ ଆପଣଙ୍କ ପାଖରେ କେଉଁ ଦଲିଲ, ରିପୋର୍ଟ କିମ୍ବା ଫଟୋ ଅଛି?"],
};
export const TRIAGE_QUESTION_COUNT = 3;

export function demoTriageQuestion(language: string, index: number, category?: string): string {
  const topical = intakeQuestion(category, language, index);
  if (topical) return topical;
  const questions = Q[language] ?? Q["English"];
  return questions?.[Math.min(index, 2)] ?? "Which documents, reports or photos do you already have?";
}

export function triageGreeting(language: string): string {
  const g: Record<string, string> = {
    Hindi: "नमस्ते! शुरू करने से पहले मैं 3 छोटे सवाल पूछूँगा ताकि विशेषज्ञ को आपकी समस्या पहले से पता हो।",
    Chhattisgarhi: "जोहार! सुरु करे ले पहिली मैं 3 छोटे सवाल पूछहूँ, ताकि विशेषज्ञ ला तोर समस्या पहिली ले पता रहय।",
    English: "Hello! Before we start, I'll ask 3 short questions so the expert knows your issue in advance.",
    Hinglish: "Namaste! Shuru karne se pehle main 3 chhote sawal poochhunga taaki expert ko aapki problem pehle se pata ho.",
  };
  return g[language] ?? g["English"] ?? "Hello! Before we start, I'll ask 3 short questions so the expert knows your issue in advance.";
}

export async function triageNext(
  language: string, history: TriageTurn[], problem: string, askedSoFar: number, category?: string, field?: string,
): Promise<AiResult<string>> {
  try {
    const topics = intakeSet(category).topics;
    const r = await withRetry(() => callFn("sarvam-triage", { action: "question", language, history: history.map(({ role, text }) => ({ role, text })), problem, askedSoFar, topics, field }, triageQSchema));
    return { data: r.reply, source: "sarvam" };
  } catch {
    return { data: demoTriageQuestion(language, askedSoFar, category), source: "demo" };
  }
}

export function demoBrief(opts: {
  clientName: string; city: string; language: string; problem: string; router?: RouterResult | null; answers: string[]; category?: string; attachments?: string[];
}): Omit<BriefCard, "clientName" | "city" | "language" | "skipped" | "createdAt"> {
  const r = opts.router ?? demoRoute(opts.problem);
  const labels = intakeSet(opts.category).labels;
  const facts = opts.answers.map((a, i) => (a ? `${labels[i] ?? "Detail"}: ${a}` : "")).filter(Boolean);
  return {
    issueSummary: r.english_translation && r.detected_language !== "English" ? r.english_translation : opts.problem || r.intent_summary,
    domainTags: r.domain_tags,
    keyFacts: facts.length ? facts : ["Client has not shared further details yet."],
    documentsAvailable: [...(opts.answers[2] ? [opts.answers[2]] : []), ...(opts.attachments ?? []).map((n) => `Attached: ${n}`)],
    urgency: r.urgency === "high" ? "High — confirm the reply deadline first" : r.urgency === "medium" ? "Medium" : "Low / routine",
    questionsForCA: [
      "What is the most important thing I should do first, and by when?",
      "Which documents or details are essential, and which are optional?",
      "What are the possible next steps and the usual timeline or cost range?",
    ],
    documentChecklist: r.suggested_documents.length ? r.suggested_documents : ["Any documents or photos related to the question"],
  };
}

export async function makeBrief(opts: {
  clientName: string; city: string; language: string; problem: string; router?: RouterResult | null; history: TriageTurn[]; category?: string; field?: string;
}): Promise<AiResult<BriefCard>> {
  const users = opts.history.filter((h) => h.role === "user");
  const answers = users.map((h) => h.text.replace(/^📎.*$/m, "").trim());
  const attachments = users.flatMap((h) => (h.attachment ? [h.attachment.name] : []));
  const base = { clientName: opts.clientName, city: opts.city, language: opts.language, skipped: false, createdAt: Date.now() };
  const history = opts.history.map((h) => ({ role: h.role, text: h.attachment ? `${h.text}\n[Attached file: ${h.attachment.name}]`.trim() : h.text }));
  try {
    const b = await withRetry(() => callFn("sarvam-triage", { action: "brief", language: opts.language, history, problem: opts.problem, router: opts.router, field: opts.field }, briefSchema));
    const docs = [...b.documentsAvailable, ...attachments.map((n) => `Attached: ${n}`).filter((d) => !b.documentsAvailable.includes(d))];
    return { data: { ...base, ...b, documentsAvailable: docs }, source: "sarvam" };
  } catch {
    return { data: { ...base, ...demoBrief({ ...opts, answers, attachments }) }, source: "demo" };
  }
}

export async function speakText(text: string, language: string): Promise<string | null> {
  try {
    const r = await callFn("sarvam-triage", { action: "tts", language, text }, z.object({ audio: z.string() }));
    return `data:audio/wav;base64,${r.audio}`;
  } catch { return null; }
}

/* ------------------------------------------------------------------ */
/* 5. Post-call summary                                                */
/* ------------------------------------------------------------------ */
export function demoSummary(a: { brief: BriefCard | null; notes: string; checklist: { text: string; done: boolean }[]; durationSec: number; kind?: string }): SummaryResult {
  const tags = a.brief?.domainTags?.join(", ") || "the discussed topic";
  const pending = a.checklist.filter((c) => !c.done).map((c) => c.text);
  return {
    summary: `A ${Math.max(1, Math.ceil(a.durationSec / 60))}-minute ${a.kind === "Chat" ? "chat" : "call"} consultation on ${tags}. ${a.notes ? "Key points were captured during the session." : "No notes were captured."}`,
    key_points: [
      ...(a.notes ? a.notes.split("\n").map((s) => s.trim()).filter(Boolean).slice(0, 4) : []),
      "Confirm any deadline or important date before acting.",
      "Keep supporting documents and photos organised for the next step.",
    ],
    action_plan: [
      { task: "Collect the pending documents from the checklist", owner: "Client", due_hint: "Within 2–3 days" },
      { task: "Share the documents with the expert for review", owner: "Client", due_hint: "Before any deadline" },
      { task: "Review documents and suggest the next steps", owner: "Expert", due_hint: "After receiving documents" },
    ],
    documents_to_arrange: pending.length ? pending : a.brief?.documentChecklist ?? [],
    follow_up_questions: ["Is there any extension or alternative route available?", "What is the likely timeline from here?"],
    disclaimer: AI_DISCLAIMER,
  };
}

export async function summarizeCall(a: {
  brief: BriefCard | null; notes: string; checklist: { text: string; done: boolean }[]; durationSec: number; kind?: string;
}): Promise<AiResult<SummaryResult>> {
  try {
    const data = await withRetry(() => callFn("gemini-summary", a, summarySchema));
    return { data: { ...data, disclaimer: data.disclaimer || AI_DISCLAIMER }, source: "gemini" };
  } catch {
    return { data: demoSummary(a), source: "demo" };
  }
}

/* ------------------------------------------------------------------ */
/* 6. Chat replies (PROTOTYPE: experts are fictional, so replies are    */
/*    AI-simulated and always labelled as such in the UI).              */
/* ------------------------------------------------------------------ */
const chatReplySchema = z.object({ reply: z.string().min(1) });

export function demoExpertReply(a: { expertName: string; language: string; brief: BriefCard | null; history: ChatMsg[] }): string {
  const turn = a.history.filter((m) => m.from === "expert").length; // 0 = greeting
  const lastMsg = a.history[a.history.length - 1];
  if (turn > 0 && lastMsg?.from === "client" && lastMsg.attachment) {
    const n = lastMsg.attachment.name;
    if (a.language === "Hindi" || a.language === "Chhattisgarhi") return `धन्यवाद, आपकी फ़ाइल "${n}" मिल गई। मैं इसे देख रहा/रही हूँ — इसमें कोई ख़ास हिस्सा है जिस पर आप ध्यान दिलाना चाहेंगे?`;
    if (a.language === "Hinglish") return `Thanks, aapki file "${n}" mil gayi. Main ise dekh raha/rahi hoon — koi khaas hissa hai jis par dhyan dena hai?`;
    return `Thanks, I've received "${n}". I'm going through it — is there a specific part you'd like me to focus on?`;
  }
  const docFallback = a.language === "Hindi" || a.language === "Chhattisgarhi" ? "इससे जुड़े कागज़ात या फ़ोटो" : a.language === "Hinglish" ? "related documents ya photos" : "any related documents or photos";
  const doc = a.brief?.documentChecklist?.[Math.min(Math.max(0, turn - 1), Math.max(0, (a.brief?.documentChecklist.length ?? 1) - 1))] ?? docFallback;
  const first = a.expertName.replace(/\s*\(Demo\)/, "").split(",")[0];
  const hi = a.language === "Hindi" || a.language === "Chhattisgarhi";
  const hing = a.language === "Hinglish";
  const tag = a.brief?.domainTags?.[0];
  const topic = tag ?? (hi ? "आपके सवाल" : hing ? "aapke sawal" : "your question");
  const hasBrief = !!a.brief && !a.brief.skipped;
  const lines = hi
    ? [hasBrief ? `नमस्ते, मैं ${first}। ${topic} पर आपका इनटेक ब्रीफ़ मैंने पढ़ लिया है। सबसे पहले आप क्या जानना चाहेंगे?` : `नमस्ते, मैं ${first}। ${topic} के बारे में आपकी बात समझ रहा/रही हूँ। थोड़ा और बताइए?`,
       `ठीक है। अगले कदम के लिए "${doc}" तैयार रखें। क्या आपके पास यह अभी है?`,
       "समझ गया/गई। सामान्य तौर पर पहले तथ्य और तारीखें साफ़ करें, फिर दस्तावेज़ों के साथ आगे बढ़ें। और कुछ पूछना है?",
       "यह सामान्य जानकारी है। अंतिम फ़ैसले से पहले दस्तावेज़ देखकर ही सलाह पक्की होगी।"]
    : hing
    ? [hasBrief ? `Namaste, main ${first}. ${topic} par aapka intake brief maine padh liya hai. Sabse pehle kya jaanna chahenge?` : `Namaste, main ${first}. ${topic} ke baare mein samajh raha/rahi hoon. Thoda aur batayein?`,
       `Theek hai. Next step ke liye "${doc}" ready rakhein. Kya yeh abhi aapke paas hai?`,
       "Samajh gaya/gayi. Pehle facts aur dates clear karein, phir documents ke saath aage badhein. Aur kuch?",
       "Yeh general guidance hai. Final decision se pehle documents dekh kar hi advice pakki hogi."]
    : [hasBrief ? `Hello, this is ${first}. I've read your intake brief on ${topic}. What would you like to know first?` : `Hello, this is ${first}. I understand your question on ${topic}. Could you tell me a little more?`,
       `Thanks. For the next step, please keep "${doc}" ready. Do you have it with you now?`,
       "Understood. In general, first get the facts and dates clear, then move ahead with the documents. Anything else?",
       "This is general guidance — a firm view needs a look at your actual documents."];
  return lines[Math.min(turn, lines.length - 1)]!;
}

export async function expertReply(a: { expertName: string; category: string; language: string; brief: BriefCard | null; history: ChatMsg[] }): Promise<AiResult<string>> {
  try {
    const r = await withRetry(() => callFn("expert-chat", { ...a, history: a.history.slice(-12).map((m) => ({ from: m.from, text: m.attachment ? `${m.text}\n[Client attached a file: ${m.attachment.name} (${m.attachment.type})]`.trim() : m.text })) }, chatReplySchema));
    return { data: r.reply, source: "gemini" };
  } catch {
    return { data: demoExpertReply(a), source: "demo" };
  }
}
