// Server-only AI handlers. Secrets (GEMINI_API_KEY, SARVAM_API_KEY) are read from the server
// environment (Lovable → Secrets) and never reach the browser.
// Keep GEMINI_MODEL in sync with src/config.ts.
const GEMINI_MODEL = "gemini-2.5-flash";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const env = (k: string): string | undefined => (globalThis as any).process?.env?.[k];

// Missing credentials are the expected prototype mode, not a service outage.
class AiNotConfigured extends Error {}

const S = {
  str: { type: "STRING" },
  num: { type: "NUMBER" },
  bool: { type: "BOOLEAN" },
  arr: (items: unknown) => ({ type: "ARRAY", items }),
  obj: (properties: Record<string, unknown>) => ({ type: "OBJECT", properties, required: Object.keys(properties) }),
};

const SAFETY_RULES =
  "Rules: You provide general educational guidance only, never a professional opinion. Never invent section numbers, dates, limits or case law. Mention a section number only if the user stated it. Do not promise outcomes. Do not advertise or rank any professional.";

/** Gemini with a strict JSON response schema; retries once on invalid JSON. */
async function geminiJSON<T>(system: string, user: string, schema: unknown): Promise<T> {
  const key = env("GEMINI_API_KEY");
  if (!key) throw new AiNotConfigured("Live AI is not configured");
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${GEMINI_MODEL}:generateContent`;
  for (let attempt = 0; attempt < 2; attempt++) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-goog-api-key": key },
      body: JSON.stringify({
        systemInstruction: { parts: [{ text: system }] },
        contents: [{ role: "user", parts: [{ text: user }] }],
        generationConfig: { responseMimeType: "application/json", responseSchema: schema, temperature: 0.3 },
      }),
    });
    if (!res.ok) throw new Error(`Gemini ${res.status}`);
    const data = (await res.json()) as { candidates?: { content?: { parts?: { text?: string }[] } }[] };
    try { return JSON.parse(String(data.candidates?.[0]?.content?.parts?.[0]?.text)) as T; } catch { /* retry once */ }
  }
  throw new Error("Gemini returned invalid JSON");
}

async function guarded(req: Request, fn: (body: Record<string, any>) => Promise<unknown>) { // eslint-disable-line @typescript-eslint/no-explicit-any
  try {
    return json(await fn((await req.json()) as Record<string, any>)); // eslint-disable-line @typescript-eslint/no-explicit-any
  } catch (e) {
    if (e instanceof AiNotConfigured) return json({ mode: "demo", reason: "not_configured" });
    // Actual provider failures remain 503; absent credentials use Demo AI above.
    return json({ error: String((e as Error).message) }, 503);
  }
}

/* ---------------- gemini-router ---------------- */
const routerSchema = S.obj({
  detected_language: S.str, is_chhattisgarhi_likely: S.bool, english_translation: S.str, intent_summary: S.str,
  domain_tags: S.arr(S.str), urgency: { type: "STRING", enum: ["low", "medium", "high"] },
  suggested_documents: S.arr(S.str), confidence: S.num,
});
const ROUTER_SYSTEM = `You classify an Indian user's problem for IndianExpert.com, a multi-domain expert marketplace (CA, CS, CMA, lawyers, SEBI investment advisers, financial planners, architects, civil/structural, electrical/solar and IT engineers, doctors, agriculture experts, career counsellors, property valuers). ${SAFETY_RULES}
Understand Chhattisgarhi (written in Devanagari, words like "मोर", "मोला", "हावय", "का करना चाही", "आए हे") as a Hindi-family language; set is_chhattisgarhi_likely accordingly and name detected_language "Chhattisgarhi". Also understand Hinglish in Latin script and other Indian languages.
Tag at the level the user stated (e.g. "GST Notice"); add "Section 73" ONLY if the user mentions it. domain_tags should preferably use these exact names: GST, Income Tax, Scrutiny/Notices, Audit, Accounting, Tenders, PF/ESIC, FEMA, Startup & Funding, Carbon/ESG, ROC & Incorporation, Secretarial Compliance, LLP & Partnership, Cost Audit, Costing & Pricing, Property Law, Family & Divorce, Civil Disputes, Consumer Complaints, Labour Law, Contracts & Agreements, Trademark & IPR, Stock Market Basics, Mutual Funds, Portfolio Review, Retirement Planning, Insurance Planning, Loans & EMI, House Planning (Naksha), Building Permission, Interior Design, Renovation, Structural Design, Cracks & Seepage, Cost Estimation (BOQ), Rooftop Solar, Electrical Load Planning, Website & App Development, Cyber Security Basics, General Health Queries, Lab Report Explanation, Lifestyle & Diet, Crop Advisory, Soil Testing, Govt Farm Schemes, Career Guidance, Competitive Exams, Study Abroad, Property Valuation, Property Registration, Home Loan Documents, RERA Queries, General Consultation. Use "high" urgency for possible medical emergencies and tell the user to call 108/112 in intent_summary.
english_translation is a faithful English rendering. confidence is 0..1.`;

export const geminiRouter = (req: Request) =>
  guarded(req, async ({ text, uiLanguage }) => {
    if (typeof text !== "string" || !text.trim() || text.length > 3000) throw new Error("invalid input");
    return geminiJSON(ROUTER_SYSTEM, `UI language hint: ${uiLanguage ?? "Auto-detect"}\nUser text:\n${text}`, routerSchema);
  });

/* ---------------- gemini-polish ---------------- */
const polishSchema = S.obj({
  title: S.str, sections: S.arr(S.obj({ heading: S.str, text: S.str })), key_takeaway: S.str, verify_line: S.str,
});
const POLISH_SYSTEM = `You turn a professional expert's rough notes (any field: finance, law, architecture, engineering, health, farming, careers…) into a short educational knowledge post. ${SAFETY_RULES}
Keep ALL of the author's facts; do NOT add new legal claims, numbers or section references. Produce a clear title, 3-5 short sections (heading + 1-3 sentences), a one-line "key_takeaway", and a "verify_line" telling readers to verify the latest law/notification. Tone: educational, no solicitation or advertising (professional ethics codes such as ICAI, BCI, SEBI, NMC).`;

export const geminiPolish = (req: Request) =>
  guarded(req, async ({ title, body }) => {
    if (typeof body !== "string" || body.trim().length < 10 || body.length > 8000) throw new Error("invalid input");
    return geminiJSON(POLISH_SYSTEM, `Draft title: ${title ?? ""}\nRough notes:\n${body}`, polishSchema);
  });

/* ---------------- gemini-summary ---------------- */
const summarySchema = S.obj({
  summary: S.str, key_points: S.arr(S.str),
  action_plan: S.arr(S.obj({ task: S.str, owner: { type: "STRING", enum: ["Client", "Expert"] }, due_hint: S.str })),
  documents_to_arrange: S.arr(S.str), follow_up_questions: S.arr(S.str), disclaimer: S.str,
});
const SUMMARY_SYSTEM = `You summarise a paid micro-consultation between an Indian client and a professional expert (chat or call). ${SAFETY_RULES}
Use only what appears in the brief, notes and checklist; do not invent facts or deadlines (use hints like "before the reply deadline"). Output English. The "disclaimer" must be exactly: "AI-generated, for guidance only — not a professional opinion."`;

export const geminiSummary = (req: Request) =>
  guarded(req, async ({ brief, notes, checklist, durationSec }) => {
    const prompt = `Duration: ${Math.round((Number(durationSec) || 0) / 60)} min\nBrief: ${JSON.stringify(brief ?? null).slice(0, 4000)}\nLive notes: ${String(notes ?? "").slice(0, 4000)}\nChecklist: ${JSON.stringify(checklist ?? []).slice(0, 2000)}`;
    return geminiJSON(SUMMARY_SYSTEM, prompt, summarySchema);
  });

/* ---------------- sarvam-triage ---------------- */
const LANG_CODE: Record<string, string> = {
  Hindi: "hi-IN", English: "en-IN", Hinglish: "en-IN", Chhattisgarhi: "hi-IN", Marathi: "mr-IN", Gujarati: "gu-IN",
  Tamil: "ta-IN", Telugu: "te-IN", Kannada: "kn-IN", Malayalam: "ml-IN", Bengali: "bn-IN", Punjabi: "pa-IN", Odia: "od-IN",
};
const Q_TOPICS = [
  "since when the issue exists and any deadline or important date",
  "the key details that apply (place, amount, size, period, symptoms or crop, as relevant)",
  "which documents, reports or photos the client already has",
];
const briefSchema = S.obj({
  issueSummary: S.str, domainTags: S.arr(S.str), keyFacts: S.arr(S.str), documentsAvailable: S.arr(S.str),
  urgency: S.str, questionsForCA: S.arr(S.str), documentChecklist: S.arr(S.str),
});

async function sarvamChat(system: string, user: string): Promise<string> {
  const key = env("SARVAM_API_KEY");
  if (!key) throw new AiNotConfigured("Live AI is not configured");
  const res = await fetch("https://api.sarvam.ai/v1/chat/completions", {
    method: "POST",
    headers: { "Content-Type": "application/json", "api-subscription-key": key },
    body: JSON.stringify({ model: "sarvam-m", temperature: 0.3, messages: [{ role: "system", content: system }, { role: "user", content: user }] }),
  });
  if (!res.ok) throw new Error(`Sarvam ${res.status}`);
  const d = (await res.json()) as { choices?: { message?: { content?: string } }[] };
  return String(d.choices?.[0]?.message?.content ?? "").replace(/<think>[\s\S]*?<\/think>/g, "").trim();
}

export const sarvamTriage = (req: Request) =>
  guarded(req, async (body) => {
    const language: string = body["language"] ?? "Hindi";
    const action = body["action"];

    if (action === "tts") {
      const key = env("SARVAM_API_KEY");
      if (!key) throw new AiNotConfigured("Live AI is not configured");
      const res = await fetch("https://api.sarvam.ai/text-to-speech", {
        method: "POST", headers: { "Content-Type": "application/json", "api-subscription-key": key },
        body: JSON.stringify({ text: String(body["text"] ?? "").slice(0, 500), target_language_code: LANG_CODE[language] ?? "hi-IN", model: "bulbul:v2", speaker: "anushka" }),
      });
      if (!res.ok) throw new Error(`Sarvam TTS ${res.status}`);
      const d = (await res.json()) as { audios?: string[] };
      return { audio: d.audios?.[0] ?? "" };
    }

    if (action === "question") {
      const n = Math.min(Number(body["askedSoFar"] ?? 0), 2);
      const topics = Array.isArray(body["topics"]) && body["topics"].length === 3 ? (body["topics"] as unknown[]).map((t) => String(t).slice(0, 300)) : Q_TOPICS;
      const field = typeof body["field"] === "string" ? ` The client will consult a ${String(body["field"]).slice(0, 80)}; ask only what that expert needs and do not ask about deadlines or notices unless relevant.` : "";
      const system = `You are a polite pre-consultation assistant for IndianExpert.com, a multi-domain expert marketplace.${field} Ask ONE short clarifying question about ${topics[n]}. Write ONLY in ${language}${language === "Chhattisgarhi" ? " (use simple Chhattisgarhi/Hindi in Devanagari)" : ""}. No advice, no greetings, max 25 words. ${SAFETY_RULES}`;
      const user = `Client problem: ${String(body["problem"] ?? "").slice(0, 1500)}\nConversation so far: ${JSON.stringify(body["history"] ?? []).slice(0, 3000)}`;
      let reply: string;
      try { reply = await sarvamChat(system, user); }
      catch (e) {
        // Chhattisgarhi mode: Gemini handles vernacular understanding when Sarvam text is unavailable.
        if (language !== "Chhattisgarhi" || !env("GEMINI_API_KEY")) throw e;
        reply = (await geminiJSON<{ reply: string }>(system, user, S.obj({ reply: S.str }))).reply;
      }
      if (!reply) throw new Error("empty reply");
      return { reply };
    }

    if (action === "brief") {
      const fieldNote = typeof body["field"] === "string" ? ` The expert is a ${String(body["field"]).slice(0, 80)}.` : "";
      const system = `Create an English consultation brief card from this pre-consultation chat for the expert.${fieldNote} Output JSON only. Use only facts the client stated; mark unknowns as "Not stated". Provide exactly 3 specific questionsForCA (questions the client should ask the expert) and a practical documentChecklist. ${SAFETY_RULES}`;
      const user = `Language: ${language}\nProblem: ${String(body["problem"] ?? "").slice(0, 1500)}\nRouter analysis: ${JSON.stringify(body["router"] ?? null).slice(0, 1500)}\nChat: ${JSON.stringify(body["history"] ?? []).slice(0, 4000)}`;
      return geminiJSON(system, user, briefSchema);
    }
    throw new Error("unknown action");
  });

/* ---------------- expert-chat (prototype: simulated replies for fictional experts) ---------------- */
export const expertChat = (req: Request) =>
  guarded(req, async ({ expertName, category, language, brief, history }) => {
    if (!Array.isArray(history) || !history.length) throw new Error("invalid input");
    const system = `You write the next chat reply for a FICTIONAL demo expert, ${String(expertName ?? "Expert").slice(0, 80)} (${String(category ?? "expert").slice(0, 60)}), on IndianExpert.com, a prototype. ${SAFETY_RULES}
Reply ONLY in ${String(language ?? "English").slice(0, 30)}${language === "Chhattisgarhi" ? " (simple Chhattisgarhi/Hindi in Devanagari)" : ""}. 1-3 short sentences, warm and practical, general educational guidance only. Ask at most one clarifying question. Never ask for OTPs, passwords, card or bank numbers. If anything sounds like a medical or safety emergency, tell them to call 108/112 immediately. Output JSON {"reply": "..."}.`;
    const user = `Client brief: ${JSON.stringify(brief ?? null).slice(0, 2500)}\nConversation (oldest first): ${JSON.stringify(history).slice(0, 5000)}`;
    return geminiJSON(system, user, S.obj({ reply: S.str }));
  });
