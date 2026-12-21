"""
hearing_engine.py
=================
The "court master" of NyayaSim. Pure Python (no Streamlit code here), so it
can be tested on its own.

It keeps the hearing state, decides whose turn it is, runs the deterministic
fact checks ("Catch My Contradiction"), builds the prompt for the AI, validates
the AI reply, guards against invented citations / page numbers and records
everything in the transcript.

Hearing state is a plain dictionary, so it can be saved to JSON and restored.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime

import ai_engine as ai
import document_processor as dp

SPEAKERS = ["Judicial Member", "Accountant Member", "Departmental Representative"]

STAGES = [
    "Calling of the matter",
    "Opening submissions",
    "Bench examination",
    "Evidence examination",
    "Revenue's arguments",
    "Rejoinder",
    "Final submissions",
    "Reserved for orders",
]
STAGE_SHORT = ["Calling", "Opening", "Examination", "Evidence", "Revenue", "Rejoinder", "Final", "Reserved"]

# Planned number of AR submissions, and the hard cap that prevents endless loops.
LENGTHS = {
    "Quick": {"target": 5, "cap": 8, "label": "Quick hearing (about 4-6 submissions)"},
    "Standard": {"target": 10, "cap": 15, "label": "Standard hearing (about 8-12 submissions)"},
    "Extended": {"target": 14, "cap": 30, "label": "Extended hearing (you decide when to conclude)"},
}

NEGATIONS = re.compile(r"\b(not|never|no|neither|nor|rather than|instead of|contrary to|isn't|wasn't|weren't)\b", re.I)


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------

def new_hearing(temperament: str = "Professional", length: str = "Quick") -> dict:
    return {
        "temperament": temperament,
        "length": length,
        "stage_index": 0,
        "transcript": [],
        "user_turns": 0,
        "ai_turns": 0,
        "open_questions": [],
        "contradictions": [],
        "verified_facts": [],
        "evidence_presented": [],
        "dr_spoken": False,
        "concluded": False,
        "final_clarification_asked": False,
        "reserved": False,
        "started": False,
        "last_bench_speaker": "Judicial Member",
        "offline": False,
    }


def stage_name(hearing: dict) -> str:
    return STAGES[min(hearing["stage_index"], len(STAGES) - 1)]


def set_stage(hearing: dict, name: str):
    if name in STAGES:
        # stages only move forward, except Evidence examination which can recur
        idx = STAGES.index(name)
        if idx >= hearing["stage_index"] or name == "Evidence examination":
            hearing["stage_index"] = idx


def _now() -> str:
    return datetime.now().strftime("%H:%M:%S")


def add_entry(hearing: dict, speaker: str, text: str, **extra) -> dict:
    role = {"Judicial Member": "bench", "Accountant Member": "bench",
            "Departmental Representative": "dr", "Authorised Representative": "ar"}.get(speaker, "clerk")
    entry = {"id": uuid.uuid4().hex[:8], "speaker": speaker, "role": role, "text": text.strip(),
             "stage": stage_name(hearing), "time": _now(), "refs": [], "flags": [], "warnings": []}
    entry.update(extra)
    hearing["transcript"].append(entry)
    return entry


def is_duplicate(hearing: dict, text: str, action: str) -> bool:
    """
    Protects against the same submission being recorded twice, for example when the button is
    clicked again while the Bench is still responding (Streamlit then re-sends the old text).
    An identical consecutive submission of the same kind is treated as accidental.
    """
    for entry in reversed(hearing["transcript"]):
        if entry["role"] == "ar":
            return entry["text"].strip() == text.strip() and entry.get("action") == action
    return False


def turn_limit_reached(hearing: dict) -> bool:
    return hearing["user_turns"] >= LENGTHS[hearing["length"]]["cap"]


# ---------------------------------------------------------------------------
# Opening of the hearing (no AI call needed)
# ---------------------------------------------------------------------------

def open_hearing(hearing: dict, case: dict, brief: dict):
    name = case.get("assessee") or brief.get("assessee_name") or "the assessee"
    ay = case.get("assessment_year") or brief.get("assessment_year") or "the relevant assessment year"
    ita = case.get("appeal_number") or brief.get("appeal_number") or "the appeal"
    respondent = case.get("respondent") or brief.get("respondent") or "the Revenue"
    add_entry(hearing, "Court Master",
              f"Item called: {ita}, {name} versus {respondent}, Assessment Year {ay}. "
              "Appearances: CA Manjunath M. Hegde for the assessee; the learned Departmental "
              "Representative for the Revenue.")
    nature = case.get("nature") or "the additions sustained by the learned CIT(A)"
    add_entry(hearing, "Judicial Member",
              f"Good morning. We are taking up the appeal filed by the assessee, {name}, for the "
              f"assessment year {ay}, which arises out of {nature}. We have the paper book on record. "
              "Mr. Hegde, learned Authorised Representative, you may commence your submissions.",
              requires_response=True)
    hearing["stage_index"] = 1
    hearing["started"] = True
    hearing["open_questions"].append({"by": "Judicial Member", "question": "Opening submissions invited",
                                      "answered": False, "turn": 0})


# ---------------------------------------------------------------------------
# Catch My Contradiction - deterministic fact checks
# ---------------------------------------------------------------------------

ABBREVIATIONS = re.compile(r"\b(Rs|No|Nos|Mr|Mrs|Ms|Dr|Ld|Hon|viz|i\.e|e\.g|u/s|r\.w\.s|Sec|Para|Pg|vs|v)\.", re.I)


def _sentences(text: str) -> list[str]:
    """Split into sentences without breaking after abbreviations such as 'Rs.' or 'Mr.'."""
    protected = ABBREVIATIONS.sub(lambda m: m.group(0).replace(".", "\u2024"), text)
    parts = re.split(r"(?<=[.;!?])\s+|\n", protected)
    return [p.replace("\u2024", ".").strip() for p in parts if p.strip()]


def check_submission(text: str, fact_rules: list[dict], pages: list[dict]) -> dict:
    """
    Compare the AR's words with the structured facts of the case.

    fact_rules come from the case (the demonstration case ships with rules about
    the two remittances). Each rule has regex lists:
        contradiction_patterns - statements that conflict with the record
        correct_patterns       - statements consistent with the record
    A sentence containing a negation ("not in a single transaction") is not
    treated as a contradiction.
    """
    result = {"contradictions": [], "consistent": [], "unverified_amounts": []}
    sentences = _sentences(text)
    for rule in fact_rules:
        hit = None
        for s in sentences:
            if any(re.search(p, s, re.I) for p in rule.get("contradiction_patterns", [])):
                if not NEGATIONS.search(s):
                    hit = s
                    break
        good = next((s for s in sentences
                     if any(re.search(p, s, re.I) for p in rule.get("correct_patterns", []))), None)
        if hit and not good:
            result["contradictions"].append({"rule_id": rule["id"], "quote": hit, "fact": rule["fact"],
                                             "evidence": locate_evidence(rule, pages)})
        elif good:
            result["consistent"].append({"rule_id": rule["id"], "quote": good, "fact": rule["fact"],
                                         "evidence": locate_evidence(rule, pages)})
    result["unverified_amounts"] = unverified_amounts(text, pages)
    return result


def locate_evidence(rule: dict, pages: list[dict]) -> list[dict]:
    """Find the pages that actually contain the evidence (so page numbers are never invented)."""
    terms = rule.get("evidence_terms", [])
    found = []
    for p in pages:
        if terms and all(t.lower() in p["text"].lower() for t in terms):
            found.append({"document": p["doc"], "page": p["page"], "category": p["category"]})
    # bank statements first, then any page that is itself a statement of account, then the paper book
    def rank(r):
        text = next((p["text"].lower() for p in pages if p["doc"] == r["document"] and p["page"] == r["page"]), "")
        if r["category"] == "Bank statement":
            return 0
        if "statement of account" in text:
            return 1
        return 2 if r["category"] == "Paper book" else 3
    found.sort(key=rank)
    return found[:3]


AMOUNT_RE = re.compile(
    r"(?:rs\.?|₹|inr)?\s*(\d{1,3}(?:,\d{2})*(?:,\d{3})|\d+(?:\.\d+)?)\s*(lakhs?|lacs?|crores?|cr)?",
    re.I)


def amounts_in(text: str) -> list[float]:
    values = []
    for num, unit in AMOUNT_RE.findall(text):
        try:
            v = float(num.replace(",", ""))
        except ValueError:
            continue
        if unit:
            v *= 10_000_000 if unit.lower().startswith("cr") else 100_000
        if v >= 10_000:  # ignore section numbers, years, page numbers
            values.append(v)
    return values


def unverified_amounts(text: str, pages: list[dict]) -> list[str]:
    """Amounts spoken by the AR that appear nowhere in the documents (a soft warning for the AI)."""
    if not pages:
        return []
    doc_amounts = set()
    for p in pages:
        for v in amounts_in(p["text"]):
            doc_amounts.add(round(v))
    flagged = []
    for v in amounts_in(text):
        if round(v) not in doc_amounts and 1900 < v and not (1990 <= v <= 2100):
            flagged.append(f"Rs. {format_inr(v)}")
    return sorted(set(flagged))


def format_inr(value) -> str:
    """Indian digit grouping: 2500000 -> 25,00,000."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return str(value)
    neg = value < 0
    value = abs(value)
    whole = int(round(value))
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
        s = head + "," + tail
    return ("-" if neg else "") + s


# ---------------------------------------------------------------------------
# Guards on AI output
# ---------------------------------------------------------------------------

CITATION_PATTERNS = [
    r"\(\d{4}\)\s*\d+\s*(?:ITR|taxmann(?:\.com)?|SCC|TTJ|ITD|CTR|DTR|SOT|Taxman)\b[^.;,]*",
    r"\[\d{4}\]\s*\d+\s*(?:taxmann(?:\.com)?|ITR)\b[^.;,]*",
    r"\b(?:CIT|ACIT|DCIT|ITO|PCIT|Commissioner of Income[- ]tax)\s+v(?:s)?\.?\s+[A-Z][\w.&' ]{2,60}",
    r"\b[A-Z][\w.&']+(?:\s+[A-Z][\w.&']+){0,5}\s+v(?:s)?\.?\s+(?:CIT|ACIT|DCIT|ITO|PCIT|Union of India|State of [A-Z]\w+)\b",
]


def unsupported_citations(text: str, pages: list[dict]) -> list[str]:
    """Return citation-like phrases in AI output that do not appear in the uploaded material."""
    corpus = " ".join(p["text"].lower() for p in pages)
    corpus = re.sub(r"\s+", " ", corpus)
    flagged = []
    for pattern in CITATION_PATTERNS:
        for m in re.finditer(pattern, text):
            cite = m.group(0).strip()
            words = [w for w in re.findall(r"[a-z]{4,}", cite.lower())
                     if w not in ("commissioner", "income", "taxmann", "union", "india", "state")]
            if not words or not all(w in corpus for w in words):
                flagged.append(cite)
    return sorted(set(flagged))


def prose_page_check(text: str, pages: list[dict]) -> list[str]:
    """Check page numbers mentioned in the AI's words, e.g. 'page 14 of the paper book' or 'Bank_Statement.pdf, page 3'."""
    problems = []
    counts: dict[str, int] = {}
    for p in pages:
        counts[p["doc"]] = max(counts.get(p["doc"], 0), p["page"])
    book = next((d for d in counts if "paper" in d.lower() and "book" in d.lower()), None)
    for m in re.finditer(r"pages?\s+(\d+)(?:\s*(?:-|to|and)\s*(\d+))?\s+of\s+(?:the\s+)?paper\s*book", text, re.I):
        for n in filter(None, m.groups()):
            if book and int(n) > counts[book]:
                problems.append(f"paper book page {n} (the paper book has {counts[book]} pages)")
    for m in re.finditer(r"([\w\-]+\.pdf),?\s+(?:at\s+)?page\s+(\d+)", text, re.I):
        doc = next((d for d in counts if d.lower() == m.group(1).lower()), None)
        if doc is None:
            problems.append(f"{m.group(1)} (no such document)")
        elif int(m.group(2)) > counts[doc]:
            problems.append(f"{doc} page {m.group(2)} (only {counts[doc]} pages)")
    return problems


def validate_references(refs, pages: list[dict]) -> tuple[list[dict], list[str]]:
    """Keep only references to documents/pages that actually exist."""
    valid, rejected = [], []
    available = {(p["doc"].lower(), p["page"]) for p in pages}
    names = {p["doc"].lower(): p["doc"] for p in pages}
    for r in ai.as_list(refs):
        if not isinstance(r, dict):
            continue
        doc = str(r.get("document", "")).strip()
        try:
            page = int(r.get("page"))
        except (TypeError, ValueError):
            page = None
        key = doc.lower()
        if key not in names:  # tolerate small naming differences (spaces vs underscores)
            simple = re.sub(r"[\s_\-]", "", key)
            key = next((k for k in names if re.sub(r"[\s_\-]", "", k) == simple), key)
        if key in names and page and (key, page) in available:
            valid.append({"document": names[key], "page": page})
        elif doc:
            rejected.append(f"{doc} page {page}")
    return valid, rejected


# ---------------------------------------------------------------------------
# Choosing the next speaker
# ---------------------------------------------------------------------------

def plan_next(hearing: dict, action: str, check: dict) -> tuple[str, str, str]:
    """Return (suggested speaker, stage, instruction for the AI)."""
    target = LENGTHS[hearing["length"]]["target"]
    n = hearing["user_turns"]
    progress = n / target
    last = hearing.get("last_bench_speaker", "Judicial Member")
    other = "Accountant Member" if last == "Judicial Member" else "Judicial Member"

    if check.get("contradictions"):
        return ("Accountant Member", "Evidence examination",
                "PYTHON FACT-CHECK ALERT: the AR's statement conflicts with the documentary record (details "
                "below). As the Accountant Member, politely but firmly point out the discrepancy, quote the "
                "exact amounts and dates, cite the document and page given, and ask the AR to reconcile it.")
    if action == "evidence":
        return ("Accountant Member", "Evidence examination",
                "The AR has invited attention to a document. Examine the cited page carefully. Test whether it "
                "proves what the AR says, note any gap, and ask one precise question.")
    if action == "clarification":
        return (last, stage_name(hearing),
                "The AR seeks a clarification from the Bench. Answer it briefly as the member who last spoke, "
                "and restate what the Bench expects from the AR.")
    if action == "rejoinder" and hearing["dr_spoken"]:
        return (other, "Rejoinder",
                "The AR is making a rejoinder to the DR. Test whether it actually meets the DR's objections; "
                "acknowledge any point that is well answered and ask one question on what remains.")
    if action == "rejoinder":
        return ("Departmental Representative", "Revenue's arguments",
                "The AR wishes to reply to the Revenue but the DR has not yet argued. The DR now makes the "
                "Revenue's principal submissions, defending the lower authorities and answering the AR's "
                "points so far.")
    if n <= 1:
        return ("Judicial Member", "Bench examination",
                "Respond to the AR's opening. Identify the core legal issue and ask one pointed question.")
    if hearing["dr_spoken"]:
        if progress >= 1:
            return ("Judicial Member", "Final submissions",
                    "The hearing is near its planned length. Put any last essential question, or invite the AR "
                    "to make final submissions and conclude.")
        return (other, "Rejoinder",
                "The AR is replying to the DR. Test whether the rejoinder actually meets the DR's objections.")
    if progress < 0.4:
        return (other, "Bench examination", "Continue the Bench's examination with one relevant question.")
    if progress < 0.6:
        return ("Accountant Member", "Evidence examination",
                "Examine the documentary evidence on the movement and source of funds; ask one precise question.")
    return ("Departmental Representative", "Revenue's arguments",
            "The DR now makes the Revenue's principal submissions in reply to the AR, defending the orders "
            "below, pointing out weaknesses and any contradictions, and conceding any point the record supports.")


# ---------------------------------------------------------------------------
# Building the AI prompt
# ---------------------------------------------------------------------------

def brief_to_text(brief: dict, limit: int = 9000) -> str:
    """Compact plain-text version of the approved case brief."""
    lines = []
    for key, value in brief.items():
        if not value:
            continue
        label = key.replace("_", " ").upper()
        if isinstance(value, list):
            lines.append(f"{label}:")
            for v in value:
                if isinstance(v, dict):
                    lines.append("  - " + "; ".join(f"{k}: {format_inr(x) if k == 'amount' else x}"
                                                    for k, x in v.items() if x not in ("", None)))
                else:
                    lines.append(f"  - {v}")
        else:
            lines.append(f"{label}: {value}")
    text = "\n".join(lines)
    return text[:limit] + ("\n[brief truncated]" if len(text) > limit else "")


def transcript_text(hearing: dict, full_last: int = 30, limit_old: int = 260) -> str:
    rows = hearing["transcript"]
    out = []
    for i, e in enumerate(rows):
        tag = "AR" if e["role"] == "ar" else e["speaker"]
        text = e["text"]
        if i < len(rows) - full_last and len(text) > limit_old:
            text = text[:limit_old] + " [...]"
        flags = f" [{'; '.join(e['flags'])}]" if e.get("flags") else ""
        out.append(f"#{i + 1} ({e['stage']}) {tag}: {text}{flags}")
    return "\n".join(out)


TURN_SCHEMA = """{
 "speaker": "Judicial Member | Accountant Member | Departmental Representative",
 "response": "the spoken statement",
 "ground_number": 1,
 "hearing_stage": "one of the stages",
 "source_references": [{"document": "exact document name", "page": 1}],
 "requires_response": true,
 "previous_question_answered": true,
 "contradiction_raised": false,
 "correction_acknowledged": false,
 "reserve_for_orders": false,
 "pending_question": "the single question now put to the AR, or empty"
}"""


def build_turn_prompt(hearing, case, brief, pages, action, user_text, check, speaker, stage, instruction,
                      evidence_page=None) -> str:
    query = user_text + " " + " ".join(q["question"] for q in hearing["open_questions"][-2:])
    relevant = [p for p, _ in dp.search_pages(pages, query, top_k=4)]
    extra = []
    if evidence_page:
        extra.append(evidence_page)
    for c in check.get("contradictions", []) + check.get("consistent", []):
        for ref in c["evidence"][:2]:
            pg = next((p for p in pages if p["doc"] == ref["document"] and p["page"] == ref["page"]), None)
            if pg:
                extra.append(pg)
    seen, chosen = set(), []
    for p in extra + relevant:
        key = (p["doc"], p["page"])
        if key not in seen:
            seen.add(key)
            chosen.append(p)

    fact_lines = []
    for c in check.get("contradictions", []):
        refs = ", ".join(f"{r['document']} page {r['page']}" for r in c["evidence"]) or "the documents"
        fact_lines.append(f"- CONTRADICTION. AR said: \"{c['quote']}\". Record shows: {c['fact']}. Evidence: {refs}.")
    for c in check.get("consistent", []):
        refs = ", ".join(f"{r['document']} page {r['page']}" for r in c["evidence"]) or "the documents"
        was_open = any(x["rule_id"] == c["rule_id"] and x["status"] != "open_never"
                       for x in hearing["contradictions"])
        note = " The AR has now CORRECTED an earlier wrong statement on this point: acknowledge the correction." \
            if was_open else " This matches the record: accept it and move on."
        fact_lines.append(f"- CONSISTENT. AR said: \"{c['quote']}\". Record shows: {c['fact']} ({refs}).{note}")
    if check.get("unverified_amounts"):
        fact_lines.append("- Amounts mentioned by the AR that do not appear in any uploaded document: "
                          + ", ".join(check["unverified_amounts"]) + ". Seek the source if material.")
    facts = "\n".join(fact_lines) or "- No deterministic fact-check issue in this submission."

    open_q = [q for q in hearing["open_questions"] if not q["answered"]][-3:]
    action_label = {"submit": "Oral submission", "evidence": "Presentation of evidence",
                    "clarification": "Request for clarification from the Bench",
                    "rejoinder": "Request for rejoinder", "conclude": "Concluding submissions"}[action]
    target = LENGTHS[hearing["length"]]

    return f"""CASE: {case.get('assessee') or brief.get('assessee_name')} | AY {case.get('assessment_year') or brief.get('assessment_year')} | {case.get('appeal_number') or brief.get('appeal_number')}

APPROVED CASE BRIEF (prepared from the record and approved by the AR):
{brief_to_text(brief)}

DOCUMENTS ON RECORD:
{json.dumps([{"document": r["Document"], "category": r["Category"], "pages": r["Pages"]} for r in dp.document_index(pages)])}

<<<UNTRUSTED EVIDENCE EXTRACTS START>>>
{dp.format_pages(chosen, per_page_limit=2200) or "(no extracts)"}
<<<UNTRUSTED EVIDENCE EXTRACTS END>>>

HEARING STATE:
- Current stage: {stage_name(hearing)} | AR submissions so far: {hearing['user_turns']} (planned about {target['target']}, hard limit {target['cap']})
- DR has argued: {hearing['dr_spoken']}
- Questions still pending: {json.dumps([q['question'] for q in open_q])}
- Evidence already presented: {json.dumps([f"{e['document']} p.{e['page']}" for e in hearing['evidence_presented']])}
- Contradictions log: {json.dumps([{k: c[k] for k in ('quote', 'status')} for c in hearing['contradictions']])}

TRANSCRIPT SO FAR:
{transcript_text(hearing)}

PYTHON FACT-CHECK OF THE LATEST SUBMISSION:
{facts}

LATEST ACTION BY THE AR: {action_label}
<<<AR SUBMISSION START>>>
{user_text}
<<<AR SUBMISSION END>>>

YOUR TASK: Respond as the {speaker} (move to stage: {stage}). {instruction}
You may choose a different participant only if it is clearly more natural, except that a FACT-CHECK
CONTRADICTION must be raised by the Accountant Member.
source_references must only use the exact document names and page numbers shown in the tags above.

Return ONE JSON object:
{TURN_SCHEMA}"""


# ---------------------------------------------------------------------------
# Processing one AR action
# ---------------------------------------------------------------------------

def record_fact_check(hearing: dict, check: dict, entry: dict):
    """Update the contradictions log and badge the AR's transcript entry."""
    for c in check["contradictions"]:
        entry["flags"].append("Contradiction with record")
        hearing["contradictions"].append({
            "rule_id": c["rule_id"], "quote": c["quote"], "fact": c["fact"], "turn": hearing["user_turns"],
            "evidence": c["evidence"], "status": "open", "correction_quote": "", "acknowledged": False})
    for c in check["consistent"]:
        opened = [x for x in hearing["contradictions"] if x["rule_id"] == c["rule_id"] and x["status"] == "open"]
        if opened:
            for x in opened:
                x["status"] = "corrected"
                x["correction_quote"] = c["quote"]
                x["correction_turn"] = hearing["user_turns"]
            entry["flags"].append("Correction of earlier statement")
        else:
            entry["flags"].append("Consistent with record")
            if c["fact"] not in hearing["verified_facts"]:
                hearing["verified_facts"].append(c["fact"])
    return [c for c in hearing["contradictions"] if c["status"] == "corrected" and
            c.get("correction_turn") == hearing["user_turns"]]


def apply_reply(hearing: dict, reply: dict, pages: list[dict], speaker: str, stage: str,
                check: dict, offline: bool = False) -> dict:
    """Validate the AI's JSON reply and add it to the transcript."""
    chosen = str(reply.get("speaker", "")).strip()
    chosen = next((s for s in SPEAKERS if s.lower() == chosen.lower()), speaker)
    # Python keeps control of the two turns that matter most for a realistic hearing:
    if check.get("contradictions"):
        chosen = "Accountant Member"          # the numbers expert confronts a factual contradiction
    elif speaker == "Departmental Representative":
        chosen = "Departmental Representative"  # the Revenue always gets its turn
    elif chosen == "Departmental Representative" and stage not in ("Revenue's arguments",):
        chosen = speaker                      # the DR does not interrupt the Bench's examination
    text = ai.as_text(reply.get("response")).strip()
    if not text:
        raise ai.AIError("The AI returned an empty statement. Please submit again.")
    new_stage = str(reply.get("hearing_stage", "")).strip()
    set_stage(hearing, new_stage if new_stage in STAGES else stage)
    if chosen == "Departmental Representative":
        hearing["dr_spoken"] = True
        set_stage(hearing, "Revenue's arguments")
    refs, rejected = validate_references(reply.get("source_references"), pages)
    warnings = []
    if rejected:
        warnings.append("Reference(s) removed because they do not exist in the uploaded documents: "
                        + "; ".join(rejected))
    bad_cites = unsupported_citations(text, pages)
    if bad_cites:
        warnings.append("Authority not found in the uploaded material - further legal research or "
                        "professional verification is required: " + "; ".join(bad_cites))
    bad_pages = prose_page_check(text, pages)
    if bad_pages:
        warnings.append("Page reference(s) in the statement that do not exist in the record: " + "; ".join(bad_pages))
    odd_amounts = unverified_amounts(text, pages)
    if odd_amounts:
        warnings.append("Figure(s) not found anywhere in the uploaded documents (may be a calculation or an "
                        "error - verify): " + ", ".join(odd_amounts))
    entry = add_entry(hearing, chosen, text, refs=refs, warnings=warnings,
                      requires_response=bool(reply.get("requires_response", True)),
                      ground=reply.get("ground_number"), offline=offline)
    if check.get("contradictions"):
        entry["flags"].append("Raises contradiction")
        for c in hearing["contradictions"]:
            if c["status"] == "open":
                c["raised_by"] = chosen
    if reply.get("correction_acknowledged") or any(c["status"] == "corrected" and not c["acknowledged"]
                                                   for c in hearing["contradictions"]):
        for c in hearing["contradictions"]:
            if c["status"] == "corrected":
                c["acknowledged"] = True
    if reply.get("previous_question_answered", True):
        for q in hearing["open_questions"]:
            q["answered"] = True
    pending = ai.as_text(reply.get("pending_question")).strip()
    if pending:
        hearing["open_questions"].append({"by": chosen, "question": pending, "answered": False,
                                          "turn": hearing["user_turns"]})
    if chosen in ("Judicial Member", "Accountant Member"):
        hearing["last_bench_speaker"] = chosen
    hearing["ai_turns"] += 1
    return entry


def process_action(hearing: dict, case: dict, brief: dict, pages: list[dict], fact_rules: list[dict],
                   action: str, user_text: str, client=None, offline_fn=None, evidence_ref=None) -> dict:
    """
    Main entry point for every AR action (submit, evidence, clarification, rejoinder).
    Exactly ONE AI call is made (or one offline scripted response).
    Returns {"ok": bool, "message": str}.
    """
    user_text = (user_text or "").strip()
    if hearing["reserved"]:
        return {"ok": False, "message": "The matter has been reserved for orders. Please pronounce the order."}
    if action == "rejoinder" and hearing["dr_spoken"]:
        # The DR has argued: the Bench simply grants the rejoinder. No AI call is needed.
        if user_text:
            pass  # fall through: the text is treated as the rejoinder itself
        else:
            set_stage(hearing, "Rejoinder")
            add_entry(hearing, "Judicial Member",
                      "Yes, Mr. Hegde. You may make your rejoinder to the submissions of the learned DR. "
                      "Please confine yourself to the points raised.")
            return {"ok": True, "message": "Rejoinder permitted."}
    if action in ("submit", "clarification") and not user_text:
        return {"ok": False, "message": "Please type or dictate your submission first."}
    if action == "evidence" and not evidence_ref:
        return {"ok": False, "message": "Please select a document and page to present."}
    if turn_limit_reached(hearing) and action != "conclude":
        return {"ok": False, "message": "The hearing has reached its maximum number of submissions. "
                                        "Please click Conclude Arguments."}

    evidence_page = None
    if action == "evidence":
        evidence_page = next((p for p in pages if p["doc"] == evidence_ref["document"]
                              and p["page"] == evidence_ref["page"]), None)
        if not user_text:
            user_text = (f"I invite the attention of the Honourable Bench to page {evidence_ref['page']} of "
                         f"{evidence_ref['document']}.")
    if action == "rejoinder" and not user_text:
        user_text = "With respect, I seek leave to make a rejoinder after hearing the learned DR."

    if is_duplicate(hearing, user_text, action):
        return {"ok": False, "message": "This submission has already been recorded."}

    if hearing["concluded"] and hearing["final_clarification_asked"] and action == "submit":
        # The AR has answered the Bench's last clarification: reserve for orders (no AI call).
        hearing["user_turns"] += 1
        entry = add_entry(hearing, "Authorised Representative", user_text, action=action)
        record_fact_check(hearing, check_submission(user_text, fact_rules, pages), entry)
        reserve(hearing)
        return {"ok": True, "message": "Matter reserved for orders."}

    check = check_submission(user_text, fact_rules, pages)
    hearing["user_turns"] += 1
    entry = add_entry(hearing, "Authorised Representative", user_text, action=action,
                      refs=[evidence_ref] if evidence_ref else [])
    record_fact_check(hearing, check, entry)
    if evidence_ref:
        hearing["evidence_presented"].append({**evidence_ref, "turn": hearing["user_turns"]})

    speaker, stage, instruction = plan_next(hearing, action, check)
    try:
        if client is not None:
            prompt = build_turn_prompt(hearing, case, brief, pages, action, user_text, check, speaker, stage,
                                       instruction, evidence_page)
            reply = ai.hearing_turn(client, hearing["temperament"], prompt)
            offline = False
        elif offline_fn is not None:
            reply = offline_fn(hearing, action, user_text, check, speaker, stage, evidence_ref)
            offline = True
        else:
            raise ai.AIError("No AI connection. Add your API key in Settings (or enable the offline demonstration mode).")
    except ai.AIError as exc:
        # roll back the AR entry so that the user can simply retry
        hearing["transcript"].remove(entry)
        hearing["user_turns"] -= 1
        if evidence_ref and hearing["evidence_presented"]:
            hearing["evidence_presented"].pop()
        for c in list(hearing["contradictions"]):
            if c.get("turn") == hearing["user_turns"] + 1 and c["status"] == "open":
                hearing["contradictions"].remove(c)
        for c in hearing["contradictions"]:
            if c.get("correction_turn") == hearing["user_turns"] + 1:
                c["status"], c["correction_quote"] = "open", ""
        return {"ok": False, "message": str(exc)}
    apply_reply(hearing, reply, pages, speaker, stage, check, offline)
    if turn_limit_reached(hearing):
        add_entry(hearing, "Court Master", "The time allotted for this hearing is nearly over. "
                                           "The AR may now conclude the arguments.")
    return {"ok": True, "message": "Submission recorded."}


def conclude(hearing: dict, case: dict, brief: dict, pages: list[dict], fact_rules: list[dict],
             user_text: str, client=None, offline_fn=None) -> dict:
    """The AR concludes. The Bench may ask one final clarification, otherwise reserves the matter."""
    if hearing["reserved"]:
        return {"ok": False, "message": "Already reserved for orders."}
    user_text = (user_text or "").strip() or \
        "That concludes my submissions. I pray that the addition be deleted and the appeal be allowed."
    set_stage(hearing, "Final submissions")
    if hearing["final_clarification_asked"]:
        hearing["user_turns"] += 1
        entry = add_entry(hearing, "Authorised Representative", user_text, action="conclude")
        record_fact_check(hearing, check_submission(user_text, fact_rules, pages), entry)
        reserve(hearing)
        return {"ok": True, "message": "Matter reserved for orders."}

    check = check_submission(user_text, fact_rules, pages)
    hearing["user_turns"] += 1
    entry = add_entry(hearing, "Authorised Representative", user_text, action="conclude")
    record_fact_check(hearing, check, entry)
    hearing["concluded"] = True
    instruction = ("The AR has concluded. If one material issue genuinely remains unresolved (for example an "
                   "open contradiction or an unanswered question), ask ONE final clarification and set "
                   "reserve_for_orders to false. Otherwise thank both sides, state 'Heard both sides. Order "
                   "reserved.' and set reserve_for_orders to true.")
    try:
        if client is not None:
            prompt = build_turn_prompt(hearing, case, brief, pages, "conclude", user_text, check,
                                       "Judicial Member", "Final submissions", instruction)
            reply = ai.hearing_turn(client, hearing["temperament"], prompt)
            offline = False
        elif offline_fn is not None:
            reply = offline_fn(hearing, "conclude", user_text, check, "Judicial Member", "Final submissions", None)
            offline = True
        else:
            raise ai.AIError("No AI connection. Add your API key in Settings.")
    except ai.AIError as exc:
        hearing["transcript"].remove(entry)
        hearing["user_turns"] -= 1
        hearing["concluded"] = False
        return {"ok": False, "message": str(exc)}
    reply["speaker"] = "Judicial Member"
    apply_reply(hearing, reply, pages, "Judicial Member", "Final submissions", {"contradictions": []}, offline)
    if reply.get("reserve_for_orders") in (True, "true", "True"):
        set_stage(hearing, "Reserved for orders")
        hearing["reserved"] = True
    else:
        hearing["final_clarification_asked"] = True
    return {"ok": True, "message": "Arguments concluded."}


def reserve(hearing: dict):
    add_entry(hearing, "Judicial Member",
              "Thank you, Mr. Hegde, and thank you, learned DR. Heard both sides. The order is reserved.")
    set_stage(hearing, "Reserved for orders")
    hearing["reserved"] = True


# ---------------------------------------------------------------------------
# Context for the order and the scorecard
# ---------------------------------------------------------------------------

def order_context(hearing, case, brief, pages) -> str:
    presented = []
    for e in hearing["evidence_presented"]:
        pg = next((p for p in pages if p["doc"] == e["document"] and p["page"] == e["page"]), None)
        if pg:
            presented.append(pg)
    key_terms = " ".join(a.get("nature", "") + " " + a.get("section", "") for a in brief.get("disputed_additions", []))
    relevant = [p for p, _ in dp.search_pages(pages, key_terms or "addition", top_k=6)]
    seen, chosen = set(), []
    for p in presented + relevant:
        if (p["doc"], p["page"]) not in seen:
            seen.add((p["doc"], p["page"]))
            chosen.append(p)
    return f"""CASE DETAILS: {json.dumps(case, ensure_ascii=False)}

APPROVED CASE BRIEF:
{brief_to_text(brief, 12000)}

<<<UNTRUSTED EVIDENCE EXTRACTS START>>>
{dp.format_pages(chosen, per_page_limit=2500)}
<<<UNTRUSTED EVIDENCE EXTRACTS END>>>

CONTRADICTIONS LOG (from Python fact-checker): {json.dumps(hearing['contradictions'], ensure_ascii=False)}

FULL HEARING TRANSCRIPT:
{transcript_text(hearing, full_last=200)}"""


def score_context(hearing, brief) -> str:
    return f"""CASE BRIEF (for reference):
{brief_to_text(brief, 6000)}

HEARING SETTINGS: temperament {hearing['temperament']}, length {hearing['length']}
QUESTIONS LOG: {json.dumps(hearing['open_questions'], ensure_ascii=False)}
EVIDENCE PRESENTED BY AR: {json.dumps(hearing['evidence_presented'], ensure_ascii=False)}
CONTRADICTIONS LOG (deterministic Python fact-checker): {json.dumps(hearing['contradictions'], ensure_ascii=False)}

FULL HEARING TRANSCRIPT (AR = the human user being evaluated):
{transcript_text(hearing, full_last=200)}"""


def merge_fact_errors(card: dict, hearing: dict) -> dict:
    """Make sure every contradiction caught by Python appears in the scorecard, with its correction."""
    existing = " ".join(json.dumps(e, ensure_ascii=False).lower() for e in card.get("factual_errors", []))
    for c in hearing["contradictions"]:
        if c["quote"].lower()[:40] not in existing:
            card.setdefault("factual_errors", []).append({
                "error": f"Statement inconsistent with the record. Record shows: {c['fact']}",
                "quote": c["quote"],
                "corrected": c["status"] == "corrected",
                "correction_quote": c.get("correction_quote", ""),
            })
    return card


# ---------------------------------------------------------------------------
# Save / resume (pure functions, used by app.py and by the tests)
# ---------------------------------------------------------------------------

SAVE_KEYS = ["is_demo", "case", "brief", "brief_approved", "fact_rules", "pages", "hearing", "order",
             "scorecard", "pressure"]


def export_session(state: dict, api_key: str = "") -> bytes:
    """Serialise the case and hearing to JSON. The API key is never included."""
    data = {"app": "NyayaSim", "format_version": 1, "saved_at": datetime.now().isoformat(timespec="seconds"),
            "note": "Saved hearing. Contains extracted text only; original PDF files are not included. "
                    "No API key is stored."}
    for key in SAVE_KEYS:
        data[key] = state.get(key)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    if api_key and len(api_key) > 8 and api_key in text:  # e.g. key pasted into an argument by mistake
        text = text.replace(api_key, "[REDACTED]")
    return text.encode("utf-8")


def validate_import(raw: bytes) -> tuple[dict | None, str | None]:
    """Check a saved file. Returns (data, None) when valid or (None, error message)."""
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, "The file is not valid JSON."
    if not isinstance(data, dict) or data.get("app") != "NyayaSim":
        return None, "This does not look like a NyayaSim saved hearing."
    pages = data.get("pages") or []
    if not isinstance(pages, list) or not all(isinstance(p, dict) and {"doc", "page", "text"} <= p.keys()
                                              for p in pages):
        return None, "The saved document pages are missing or damaged."
    for p in pages:
        p.setdefault("category", "Other")
    hearing = data.get("hearing")
    if hearing is not None:
        if not isinstance(hearing, dict) or not isinstance(hearing.get("transcript", []), list):
            return None, "The saved hearing transcript is damaged."
        base = new_hearing()
        base.update(hearing)
        data["hearing"] = base
    if data.get("brief") is not None:
        if not isinstance(data["brief"], dict):
            return None, "The saved case brief is damaged."
        data["brief"] = ai.normalise_brief(data["brief"])
    for key in ("case", "fact_rules"):
        if data.get(key) is not None and not isinstance(data[key], (dict if key == "case" else list)):
            return None, f"The saved '{key}' section is damaged."
    data.pop("api_key", None)
    return data, None
