"""
Generative-AI layer (Google Gemini). Every function has an OFFLINE fallback so the app still
works - and the demo never breaks - when no API key / internet is available.

Privacy note: only aggregated figures and the specific transactions being explained are sent to
the model. Use dummy or anonymised data. On Gemini's free tier, Google may use prompts to improve
its products - another reason to never upload real client data.
"""
import json
import re

import pandas as pd

from . import loader

DEFAULT_MODEL = "gemini-4-hydrogen"
# Models with a FREE allowance on the Gemini API free tier (checked in AI Studio > Rate Limit, Dec 2026).
# Models showing 0/0 there (Gemini 4 Neon/Carbon/Argon, 3.1 Pro, 2.x Flash, 2.5 Flash/Pro) are never used.
# Commentary & audit notes: best quality first (20 requests/day each), then the high-volume Flash-Lite models.
PREFERRED_MODELS = ["gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3-flash",
                    "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
# Chat sends more data and is used most, so it goes to Flash-Lite (15/min, 500/day each on the free tier),
# which also keeps the small Hydrogen allowance for commentary.
CHAT_PREFERRED = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
NOT_TEXT = ("image", "tts", "audio", "live", "omni", "banana", "embedding", "preview", "cyber", "robotics",
            "transcribe", "translate")

SYSTEM = ("You are a senior Chartered Accountant (India) assisting with month-end close, MIS reporting and "
          "internal audit. Be precise, factual and concise. Use Indian number formats (lakh/crore, Rs). "
          "Never invent numbers: use only the figures provided. If data is insufficient, say so.")


def is_text_model(name):
    return "gemini" in name and not any(t in name for t in NOT_TEXT)


def _resolve(name, available):
    """Exact model id, or the closest available id that starts with it (e.g. a dated version)."""
    if name in available:
        return name
    cands = sorted([m for m in available if m.startswith(name) and is_text_model(m)], reverse=True)
    return cands[0] if cands else None


def pick_models(available, override=None):
    """Ordered list of FREE models to use: optional override first, then the preferred list.
    Unknown or paid-only models are not used as fallbacks."""
    order = []
    for m in ([override] if override else []) + PREFERRED_MODELS:
        r = _resolve(m, available) if m else None
        if r and r not in order:
            order.append(r)
    if not order:  # list names changed - fall back to any lightweight flash text model
        order = sorted([m for m in available if is_text_model(m) and "flash" in m], reverse=True)[:3]
    return order


def pick_chat_models(available):
    out = []
    for m in CHAT_PREFERRED:
        r = _resolve(m, available)
        if r and r not in out:
            out.append(r)
    return out


class Gemini:
    """counter: a dict shared across reruns, e.g. {"used": 0, "limit": 40} - protects the free quota
    when the app is published and opened by many people."""

    def __init__(self, api_key=None, model=DEFAULT_MODEL, counter=None):
        self.counter = counter if counter is not None else {"used": 0, "limit": 10**9}
        self.api_key = (api_key or "").strip()
        self.model = model or DEFAULT_MODEL
        self.fallbacks = []
        self.chat_models = []
        self.last_detail = ""
        self.client = None
        self.error = None
        if self.api_key:
            try:
                from google import genai
                self.client = genai.Client(api_key=self.api_key)
            except Exception as e:  # pragma: no cover
                self.error = f"Could not start Gemini client: {e}"

    @property
    def online(self):
        return self.client is not None

    def list_models(self):
        if not self.online:
            return []
        try:
            names = []
            for m in self.client.models.list():
                acts = getattr(m, "supported_actions", None) or []
                if (not acts or "generateContent" in acts) and "gemini" in m.name:
                    names.append(m.name.replace("models/", ""))
            return sorted(set(names))
        except Exception as e:
            self.error = str(e)
            return []

    @property
    def calls_left(self):
        return max(0, self.counter["limit"] - self.counter["used"])

    @staticmethod
    def _retry_seconds(msg):
        """Google's 429 responses say how long to wait, e.g. "retryDelay': '17s'" or "retry in 17.2s"."""
        m = re.search(r"retry(?:Delay)?['\"]?\s*[:=]?\s*['\"]?(?:in\s*)?(\d+(?:\.\d+)?)\s*s", msg, re.I)
        return float(m.group(1)) if m else None

    @staticmethod
    def _quota_detail(msg):
        """Pull the useful part out of Google's 429 text: which limit, its value and the model."""
        metric = re.search(r"metric:\s*([\w./_-]+)", msg)
        limit = re.search(r"limit:\s*(\d+)", msg)
        model = re.search(r"model:\s*([\w.-]+)", msg)
        if not (metric or limit):
            return ""
        name = metric.group(1).split("/")[-1] if metric else "quota"
        mdl = model.group(1).rstrip(".") if model else ""
        return f"Google limit '{name}'" + (f" = {limit.group(1)}" if limit else "") + (f" for {mdl}" if mdl else "")

    def ask(self, prompt, system=SYSTEM, temperature=0.2, max_wait=20, prefer=None):
        """
        Call Gemini politely:
          - busy / per-minute quota (429): wait the delay Google asks for (max `max_wait` s), retry the same
            model once, then try ONE other model; never fire a burst of requests.
          - daily quota reached: do not retry that model at all.
          - model unavailable (404 / 403 / not supported): move to the next stable model.
        prefer: models to try first for this call only (e.g. Flash-Lite for chat).
        """
        if not self.online:
            return None
        if self.calls_left <= 0:
            self.error = "AI call limit for this session reached - using offline template."
            return None
        self.counter["used"] += 1
        import time
        from google.genai import types
        first = [m for m in (prefer or []) if m]
        queue = []
        for m in first + [self.model] + list(self.fallbacks):
            if m and m not in queue:
                queue.append(m)
        attempts, waited, busy_hits, last = 0, False, 0, ""
        self.last_detail = ""
        i = 0
        while i < len(queue) and attempts < 3:
            model = queue[i]
            attempts += 1
            try:
                resp = self.client.models.generate_content(
                    model=model, contents=prompt,
                    config=types.GenerateContentConfig(system_instruction=system, temperature=temperature))
                text = (resp.text or "").strip()
                if not prefer and model != self.model:
                    self.counter["switched_to"] = model   # remembered for the rest of the session
                    self.model = model
                return text
            except Exception as e:
                last = str(e)
                busy = "429" in last or "RESOURCE_EXHAUSTED" in last or "quota" in last.lower()
                if busy:
                    busy_hits += 1
                    self.last_detail = self._quota_detail(last) or self.last_detail
                    daily = bool(re.search(r"per_?day|PerDay|daily", last, re.I))
                    delay = self._retry_seconds(last)
                    if not daily and not waited and (delay is None or delay <= max_wait):
                        time.sleep(min(delay if delay is not None else 8, max_wait))
                        waited = True
                        continue            # per-minute limit: retry the same model once after waiting
                    if busy_hits >= 3:
                        break               # still busy - stop instead of using more quota
                i += 1                      # unavailable, daily limit or still busy - next model
        if busy_hits:
            self.error = ("the free Gemini quota is used up for now (too many requests this minute or today). "
                          "Please try again later" + (f" [{self.last_detail}]" if self.last_detail else ""))
        else:
            self.error = f"Gemini error: {last[:150]}"
        return None


# ---------------------------------------------------------------------------- account mapping
KEYWORDS = {
    "Revenue from Operations": ["sales", "revenue", "turnover", "export", "scrap sale", "service income"],
    "Other Income": ["interest income", "dividend", "misc income", "other income", "rent received", "gain"],
    "Cost of Materials Consumed": ["raw material", "consum", "stores", "packing", "purchase", "material"],
    "Employee Benefits Expense": ["salary", "salaries", "wages", "bonus", "pf", "esic", "gratuity", "staff welfare"],
    "Power & Fuel": ["power", "electric", "diesel", "fuel", "gas"],
    "Finance Costs": ["interest on", "bank charge", "loan", "finance cost"],
    "Depreciation & Amortisation": ["depreciation", "amortisation", "amortization"],
    "Other Expenses": ["rent", "repair", "freight", "consult", "professional", "legal", "travel", "insurance",
                       "printing", "advert", "security", "software", "telephone", "misc", "audit", "csr"],
}


def suggest_mapping(ai, unmapped_df, coa):
    """Return DataFrame: account_code, account_name, suggested_head, confidence, reason, source."""
    heads = [h for h in loader.HEAD_ORDER]
    examples = coa.dropna(subset=["reporting_head"])
    examples = examples[examples["type"] == "PL"][["account_name", "reporting_head"]].head(40)
    items = unmapped_df[["account_code", "account_name"]].to_dict("records")
    if ai is not None and ai.online:
        prompt = (
            "Map each new general-ledger account to ONE reporting head of a Schedule III Statement of Profit & Loss.\n"
            f"Allowed heads: {heads}\n"
            f"Examples of existing mapping:\n{examples.to_csv(index=False)}\n"
            f"Accounts to map: {json.dumps(items)}\n"
            'Reply ONLY with a JSON list: [{"account_code":..., "suggested_head":"...", "confidence":0-100, '
            '"reason":"one short sentence"}]')
        txt = ai.ask(prompt, temperature=0)
        if txt:
            try:
                data = json.loads(re.search(r"\[.*\]", txt, re.S).group(0))
                out = pd.DataFrame(data)
                out = out.merge(unmapped_df[["account_code", "account_name"]], on="account_code", how="right")
                out["source"] = "Gemini"
                return out[["account_code", "account_name", "suggested_head", "confidence", "reason", "source"]]
            except Exception:
                pass
    rows = []
    for it in items:
        name = it["account_name"].lower()
        best, hit = "Other Expenses", None
        for head, kws in KEYWORDS.items():
            for k in kws:
                if k in name:
                    best, hit = head, k
                    break
            if hit:
                break
        rows.append(dict(account_code=it["account_code"], account_name=it["account_name"], suggested_head=best,
                         confidence=70 if hit else 40,
                         reason=f"Keyword '{hit}' found in account name" if hit else "No keyword match - default head",
                         source="Rules (offline)"))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------- variance commentary
def _pct(x, signed=True):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "n/a"
    if x != x or x in (float("inf"), float("-inf")):
        return "n/a"
    return f"{x:+.1f}%" if signed else f"{x:.1f}%"


def _move_phrase(row):
    """How far the account is from its expectation, in words that also work for a brand-new account."""
    if _pct(row["vs_expected_pct"]) == "n/a":
        return "a new account with no comparable history (expected value nil)"
    return (f"{_pct(row['vs_expected_pct'])} vs expected, outside its normal range of "
            f"+/-{_pct(row['normal_band_pct'], False)}")

def _driver_text(drv):
    if not drv:
        return "No transaction detail available."
    lines = [f"Transactions this period: {drv['n_current']} (previous: {drv['n_previous']})"]
    pc = drv["party_change"]
    if len(pc):
        lines.append("Party-wise change vs previous period:")
        for _, r in pc.iterrows():
            lines.append(f"  - {r['party']}: now Rs {loader.fmt_inr(r['current'])}, before Rs {loader.fmt_inr(r['previous'])}, "
                         f"change Rs {loader.fmt_inr(r['change'])}")
    lg = drv["largest"]
    if len(lg):
        lines.append("Largest entries this period:")
        for _, r in lg.head(3).iterrows():
            lines.append(f"  - {r.iloc[0]} | {r['party']} | inv {r['invoice_no']} | {r['narration']} | Rs {loader.fmt_inr(r['amount'])}")
    if drv["new_parties"]:
        lines.append("New parties (not seen in last 6 months): " + ", ".join(drv["new_parties"]))
    return "\n".join(lines)


def variance_commentary(ai, row, drv, period_label):
    facts = (f"Account: {row['account_name']} ({row['reporting_head']}), period {period_label}\n"
             f"Actual Rs {loader.fmt_inr(row['actual'])}; expected (history-based) Rs {loader.fmt_inr(row['expected'])}; "
             f"position: {_move_phrase(row)}; "
             f"previous period Rs {loader.fmt_inr(row['previous'])}; same period last year Rs {loader.fmt_inr(row['same_period_ly'])}; "
             f"budget Rs {loader.fmt_inr(row['budget'])}. Status {row['status']}, {row['direction']}.\n"
             + _driver_text(drv))
    if ai is not None and ai.online:
        txt = ai.ask("Write CFO-ready variance commentary (3-5 sentences) for the MIS. Explain WHAT moved, WHY "
                     "(use the transaction drivers), and WHAT ACTION the finance/audit team should take (e.g. "
                     "accrual, reclassification, capitalisation review, duplicate check). Facts:\n" + facts)
        if txt:
            return txt, "Gemini"
    # offline template
    if _pct(row["vs_expected_pct"]) == "n/a":
        s = (f"{row['account_name']} is Rs {loader.fmt_inr(row['actual'])} this period and has no comparable history: "
             "it is a new account or has not been used before.")
    else:
        s = (f"{row['account_name']} is Rs {loader.fmt_inr(row['actual'])} against an expected Rs {loader.fmt_inr(row['expected'])} "
             f"({_pct(row['vs_expected_pct'])}), outside its normal range of +/-{_pct(row['normal_band_pct'], False)}.")
    if drv and len(drv["party_change"]):
        top = drv["party_change"].iloc[0]
        s += f" The main driver is {top['party']} (change of Rs {loader.fmt_inr(top['change'])})."
    if drv and len(drv["largest"]):
        big = drv["largest"].iloc[0]
        s += f" Largest entry: Rs {loader.fmt_inr(big['amount'])} - '{big['narration']}'."
    if row["actual"] == 0:
        s += " No entry has been booked this period - check for a missed accrual."
    else:
        s += " Review supporting documents and confirm classification before finalising the MIS."
    return s, "Template (offline)"


# ---------------------------------------------------------------------------- audit observation
def audit_observation(ai, finding_type, details):
    """Draft an internal-audit observation: Observation / Risk / Recommendation / Management action."""
    if ai is not None and ai.online:
        txt = ai.ask(f"Draft an internal audit observation for this exception ({finding_type}). Use headings "
                     "Observation, Risk & Impact, Recommendation, Suggested Management Response. Keep it under "
                     f"170 words. Details:\n{details}")
        if txt:
            return txt, "Gemini"
    return (f"**Observation:** {finding_type} identified - {details}\n\n"
            "**Risk & Impact:** Possible misstatement of expenses / leakage of funds; weak control over "
            "transaction approval and review.\n\n"
            "**Recommendation:** Obtain supporting documents, confirm with the party, reverse/rectify if "
            "unsupported, and strengthen system controls (duplicate check, approval matrix, posting rights).\n\n"
            "**Suggested Management Response:** Will verify and rectify before closing the books; control to be "
            "implemented in the ERP."), "Template (offline)"


# ---------------------------------------------------------------------------- executive summary
def executive_summary(ai, company, period_label, kpis, flags_df, audit_counts):
    flag_txt = "\n".join(f"- {r.account_name}: {r.status}, "
                         + ("new account, no comparable history" if _pct(r.vs_expected_pct) == "n/a"
                            else f"{_pct(r.vs_expected_pct)} vs expected") + f", {r.direction}"
                         for r in flags_df.head(8).itertuples()) or "- none"
    facts = (f"Company: {company}. Period: {period_label}.\nKPIs: {json.dumps(kpis)}\n"
             f"Flagged variances:\n{flag_txt}\nAudit analytics: {json.dumps(audit_counts)}")
    if ai is not None and ai.online:
        txt = ai.ask("Write an executive summary for the monthly MIS / board note: 1 short paragraph on "
                     "performance, then 3-5 bullet points on key variances and control exceptions, then 2-3 "
                     "recommended actions. Facts:\n" + facts)
        if txt:
            return txt, "Gemini"
    k = kpis
    s = (f"For {period_label}, revenue from operations was Rs {k.get('Revenue (L)', '-')} lakh with EBITDA margin of "
         f"{k.get('EBITDA Margin %', '-')}%. ")
    s += f"{len(flags_df)} account(s) moved outside their normal range:\n" + flag_txt
    s += (f"\n\nAudit analytics: {audit_counts.get('anomalies', 0)} high-risk transactions, "
          f"{audit_counts.get('duplicates', 0)} possible duplicate payment(s), "
          f"{audit_counts.get('missing_recurring', 0)} missing recurring entr(y/ies).\n\n"
          "Recommended actions: rectify missing accruals and duplicates before close; review high-risk entries "
          "with supporting documents; confirm classification of one-off items.")
    return s, "Template (offline)"


# ---------------------------------------------------------------------------- chat
STOPWORDS = {"the", "and", "for", "why", "did", "what", "which", "how", "was", "were", "with", "from", "this",
             "that", "year", "month", "march", "april", "may", "june", "july", "august", "september", "october",
             "november", "december", "january", "february", "compare", "top", "spend", "vendors", "vendor",
             "expenses", "expense", "grew", "faster", "than", "revenue", "show", "give", "list", "total", "over",
             "last", "into", "about", "between", "change", "changes", "costs", "cost", "account", "accounts"}


def _fy(p):
    return f"FY{str(p.year)[-2:] if p.month < 4 else str(p.year + 1)[-2:]}"


def build_context(d, question="", detail_months=6, top_parties=20):
    """
    Compact data pack for the chat - sized to stay well inside the free per-minute token allowance:
      - head-level P&L by quarter + key ratios
      - every account: FY totals and the latest months
      - full monthly series ONLY for accounts the question mentions (e.g. 'repairs')
      - top parties by FY spend, and party detail for the accounts the question mentions
    """
    L = lambda x: (x / 1e5).round(1)
    ctx = []
    hq = loader.pl_summary(d, freq="Q")
    hq.columns = [str(c) for c in hq.columns]
    ctx += ["NOTE: Indian financial year. FY26 = Apr-2025 to Mar-2026 (also written FY 2025-26); FY25 = Apr-2024 to "
            "Mar-2025. Q1 = Apr-Jun, Q4 = Jan-Mar. Amounts in Rs lakh unless stated.",
            "P&L BY QUARTER (Rs lakh; % rows are percentages):",
            pd.concat([L(hq.iloc[:13]), hq.iloc[13:].round(1)]).to_csv()]
    m = loader.pl_matrix(d, level="account", freq="M")
    months = list(m.columns)
    fys = sorted({_fy(p) for p in months})
    acc = pd.DataFrame(index=m.index)
    for fy in fys:
        cols = [p for p in months if _fy(p) == fy]
        acc[f"{fy} ({len(cols)}m)"] = m[cols].sum(axis=1)
    for p in months[-detail_months:]:
        acc[p.strftime("%b-%y")] = m[p]
    acc = L(acc).reset_index()[["account_name", "reporting_head"] + list(acc.columns)]
    ctx += [f"ACCOUNTS: FY TOTALS AND LAST {detail_months} MONTHS (Rs lakh):", acc.to_csv(index=False)]

    words = [w for w in re.findall(r"[a-z]{4,}", (question or "").lower()) if w not in STOPWORDS]
    names = m.index.get_level_values(1)
    hit = [n for n in names if any(w in n.lower() or n.lower().startswith(w[:5]) for w in words)][:4]
    for n in hit:
        s = L(m[names == n].iloc[0])
        s.index = [p.strftime("%b-%y") for p in s.index]
        ctx += [f"MONTHLY SERIES - {n} (Rs lakh):", s.to_frame("amount").T.to_csv(index=False)]

    if d.get("gl") is not None:
        gl = d["gl"].assign(fy=d["gl"]["month"].map(_fy))
        tp = gl.pivot_table(index=["party", "account_name"], columns="fy", values="amount", aggfunc="sum", fill_value=0)
        tp = L(tp.loc[tp.sum(axis=1).sort_values(ascending=False).index[:top_parties]])
        ctx += [f"TOP {top_parties} PARTIES BY SPEND/SALES, FY TOTALS (Rs lakh):", tp.to_csv()]
        for n in hit:
            g = gl[gl.account_name == n]
            last = sorted(g.month.unique())[-3:]
            pp = g[g.month.isin(last)].pivot_table(index="party", columns="month", values="amount", aggfunc="sum",
                                                    fill_value=0)
            pp.columns = [p.strftime("%b-%y") for p in pp.columns]
            big = g[g.month == last[-1]].nlargest(3, "amount")[["date", "party", "narration", "amount"]]
            ctx += [f"{n} - PARTIES, LAST 3 MONTHS (Rs lakh):", L(pp).to_csv(),
                    f"{n} - LARGEST ENTRIES {last[-1].strftime('%b-%y')} (Rs):", big.to_csv(index=False)]
    return "\n".join(ctx)


def chat(ai, question, context, history=None, extra_findings=""):
    if ai is None or not ai.online:
        return ("Chat needs a Gemini API key (add it in the sidebar). Offline, use the Dashboard and Variance "
                "pages for the same figures."), "Offline"
    hist = ""
    for h in (history or [])[-4:]:
        content = h["content"] if len(h["content"]) <= 500 else h["content"][:500] + " ..."
        hist += f"{h['role'].upper()}: {content}\n"
    prompt = (f"DATA (the only source of truth):\n{context}\n\nAUDIT FINDINGS:\n{extra_findings}\n\n"
              f"CONVERSATION SO FAR:\n{hist}\nUSER QUESTION: {question}\n\n"
              "Answer using only the data above. Show key numbers (Rs lakh) and, where helpful, a small markdown "
              "table. If the question cannot be answered from this data, say exactly what is missing.")
    txt = ai.ask(prompt, temperature=0.1, prefer=getattr(ai, "chat_models", None))
    if not txt:
        return (f"⏳ The AI is not available right now - {ai.error or 'no response'}. "
                "All figures are still available on the Dashboard and Variance pages."), "Offline"
    return txt, "Gemini"
