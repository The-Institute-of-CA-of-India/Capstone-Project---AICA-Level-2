"""
GST IntelliScrutiny AI - Workflow automation
=============================================
Connects the modules: notice -> AI analysis -> reconciliation -> legal
retrieval -> reply drafting -> verification. Every AI step has an
offline fallback so the workflow works without an API key.
"""
from __future__ import annotations

import json
from datetime import date

import prompts as P
from engine import (DRAFT_DISCLAIMER, ReconciliationResult, fmt_inr, fy_label, itc_regime,
                    known_amounts, parse_fy, proceedings_regime, result_to_facts,
                    verify_draft_text)
from gemini_client import GeminiClient, GeminiResult
from legal_rag import LegalRetriever, context_block, offline_answer
from notice_parser import EMPTY_FIELDS, mask_identifiers, unmask

AI_LABEL = "AI-GENERATED DRAFT (Google Gemini)"
TEMPLATE_LABEL = "OFFLINE TEMPLATE DRAFT (no AI used)"


# ---------------------------------------------------------------- notice
def ai_analyse_notice(client: GeminiClient, text: str, mask: bool = True,
                      known_name: str | None = None) -> tuple[GeminiResult, dict]:
    """Run P02+P03+P04 in one JSON request. Returns (result, mapping)."""
    sent, mapping = (mask_identifiers(text, [known_name] if known_name else None) if mask else (text, {}))
    system = P.system_prompt(P.P02_CLASSIFY, P.P03_EXTRACT, P.P04_ISSUES, P.NOTICE_JSON_SCHEMA)
    user = f"<untrusted_document>\n{sent[:60000]}\n</untrusted_document>"
    res = client.generate(system, user, json_mode=True)
    if res.ok:
        if not isinstance(res.data, dict):
            return GeminiResult(False, error_code="BAD_JSON",
                                message="Structured response was not a JSON object.", model=res.model), mapping
        data = {k: (list(v) if isinstance(v, list) else v) for k, v in EMPTY_FIELDS.items()}
        for k in data:
            if k in res.data:
                data[k] = res.data[k]
        # restore masked identifiers locally
        res.data = json.loads(unmask(json.dumps(data, ensure_ascii=False), mapping))
    return res, mapping


# ---------------------------------------------------------------- reconciliation
def ai_explain_reconciliation(client: GeminiClient, result: ReconciliationResult) -> GeminiResult:
    facts = result_to_facts(result)
    user = ("<reconciliation_facts>\n" + json.dumps(facts, indent=2, ensure_ascii=False) +
            "\n</reconciliation_facts>\n"
            f"ITC regime note: {itc_regime(result.fy_start)}")
    return client.generate(P.system_prompt(P.P05_RECON_EXPLAIN), user)


# ---------------------------------------------------------------- legal
def legal_research(client: GeminiClient | None, retriever: LegalRetriever, query: str,
                   financial_year: str | None, use_ai: bool = True) -> dict:
    hits, excluded = retriever.search(query, financial_year)
    out = {"hits": hits, "excluded": excluded, "answer": "", "source": "", "error": ""}
    if use_ai and client is not None and client.configured and hits:
        fy = parse_fy(financial_year)
        user = (f"Financial year: {fy_label(fy)}\n{proceedings_regime(fy)}\n{itc_regime(fy)}\n\n"
                f"<retrieved_sources>\n{context_block(hits)}\n</retrieved_sources>\n\n"
                f"User query: {query}")
        res = client.generate(P.system_prompt(P.P06_P07_LEGAL), user)
        if res.ok:
            out["answer"], out["source"] = res.text, "AI (Gemini) grounded on retrieved sources"
            return out
        out["error"] = res.message
    out["answer"] = offline_answer(query, hits, excluded, financial_year)
    out["source"] = "Offline retrieval (no AI)"
    return out


# ---------------------------------------------------------------- reply
def _v(d, k, ph):
    v = (d or {}).get(k)
    if v in (None, "", []):
        return f"[{ph}]"
    return str(v)


def _issues_text(notice: dict) -> list[str]:
    alls = notice.get("allegations") or []
    if not alls:
        alls = [i.get("allegation") or i.get("title") for i in (notice.get("issues") or []) if isinstance(i, dict)]
    return [a for a in alls if a]


def offline_reply(notice: dict, result: ReconciliationResult | None, explanations: str,
                  hits: list, signatory: dict | None = None) -> str:
    """Deterministic template reply (fallback when AI is unavailable)."""
    sig = signatory or {}
    fy = notice.get("financial_year") or (result.financial_year if result else None)
    L = [TEMPLATE_LABEL, DRAFT_DISCLAIMER, "", "Date: [DATE]", "",
         "To,", _v(notice, "issuing_authority", "DESIGNATION AND OFFICE OF THE PROPER OFFICER"), "",
         f"Subject: Reply to {_v(notice, 'notice_type', 'NOTICE TYPE')} reference no. "
         f"{_v(notice, 'notice_reference', 'REFERENCE NO.')} dated {_v(notice, 'notice_date', 'NOTICE DATE')} "
         f"for the Financial Year {fy or '[FINANCIAL YEAR]'}", "",
         "1. Taxpayer particulars",
         f"   Name: {_v(notice, 'taxpayer_name', 'TAXPAYER NAME')}",
         f"   GSTIN: {_v(notice, 'gstin', 'GSTIN')}",
         f"   Tax period: {_v(notice, 'tax_period', 'TAX PERIOD')}", "",
         "Respected Sir/Madam,", "",
         "2. Background",
         f"   The above-mentioned communication has been received by the taxpayer intimating certain "
         f"discrepancies in the returns furnished for the Financial Year {fy or '[FY]'}. The taxpayer "
         "respectfully submits its explanation as under, without prejudice to its rights and contentions.", "",
         "3. Summary of the discrepancies communicated"]
    alls = _issues_text(notice)
    L += [f"   ({chr(97 + i)}) {a}" for i, a in enumerate(alls)] or ["   [SUMMARISE THE DISCREPANCIES]"]
    L.append("")
    if result and result.categories:
        L.append("4. Issue-wise submissions and reconciliation")
        n = 1
        for cat, c in result.categories.items():
            L.append(f"   4.{n} {c.label}")
            L.append(f"       Gross difference as per records ({c.source_a} vs {c.source_b}): {fmt_inr(c.gross_discrepancy)}")
            for it in [x for x in result.items if x.category == cat and x.is_adjustment]:
                status = ("supported by " + it.evidence_ref) if it.is_valid_adjustment else \
                         f"NOT claimed in this reconciliation - {it.exclusion_reason}"
                L.append(f"       - {it.description or it.line_type}: {fmt_inr(it.total)} ({status})")
            L.append(f"       Reconciled with supporting evidence: {fmt_inr(c.valid_adjustments)}")
            L.append(f"       Unresolved difference under examination: {fmt_inr(c.unresolved)}")
            L.append("")
            n += 1
        L.append(f"   Overall: of the total difference of {fmt_inr(result.total_gross)}, an amount of "
                 f"{fmt_inr(result.total_valid_adjustments)} ({result.reconciled_pct}%) stands reconciled "
                 f"with documentary evidence, and {fmt_inr(result.total_unresolved)} remains unresolved.")
        L.append("")
    else:
        L += ["4. Issue-wise submissions", "   [INSERT ISSUE-WISE SUBMISSIONS AND RECONCILIATION]", ""]
    L += ["5. Additional explanations furnished by the taxpayer",
          "   " + (explanations.strip() if explanations and explanations.strip() else "[ADD EXPLANATIONS]"), ""]
    L.append("6. Legal submissions")
    if hits:
        for h in hits[:4]:
            L.append(f"   - {h.entry['reference']}: {h.entry['title']}. [ADD SPECIFIC SUBMISSION - "
                     f"research summary, verify against official text]")
    else:
        L.append("   [ADD LEGAL SUBMISSIONS AFTER VERIFICATION]")
    L.append("")
    L.append("7. Clarification on unresolved differences")
    if result and result.total_unresolved > 0:
        L.append(f"   The difference of {fmt_inr(result.total_unresolved)} which remains unresolved is under "
                 "examination by the taxpayer. Further submissions and/or appropriate action will be taken "
                 "after completion of the verification. [TAXPAYER INSTRUCTIONS REQUIRED]")
    else:
        L.append("   [NONE / ADD DETAILS]")
    L.append("")
    L += ["8. Prayer",
          "   In view of the above, it is respectfully requested that the explanation and reconciliation "
          "furnished above, together with the enclosed evidence, may kindly be considered and accepted to the "
          "extent reconciled, and that the taxpayer may be granted an opportunity of personal hearing before "
          "any adverse view is taken. The taxpayer undertakes to furnish any further information that may "
          "be required.", "",
          "9. Annexures"]
    refs = []
    if result:
        refs = sorted({it.evidence_ref for it in result.items if it.is_valid_adjustment and it.evidence_ref})
    L += [f"   Annexure {i + 1}: {r}" for i, r in enumerate(refs)] or ["   [LIST ANNEXURES]"]
    L += ["", "Yours faithfully,", "For " + _v(notice, "taxpayer_name", "TAXPAYER NAME"), "",
          "[AUTHORISED SIGNATORY]", "Name: [NAME]", "Designation: [DESIGNATION]", "",
          "Prepared by: " + sig.get("prepared_by", "[CHARTERED ACCOUNTANT / AUTHORISED REPRESENTATIVE]")]
    return "\n".join(L)


def ai_reply(client: GeminiClient, notice: dict, result: ReconciliationResult | None,
             explanations: str, hits: list, admit_liability: bool = False,
             mask: bool = True) -> GeminiResult:
    name = notice.get("taxpayer_name") or ""
    gstin = notice.get("gstin") or ""
    notice_for_ai = dict(notice)
    mapping = {}
    if mask:
        notice_for_ai["taxpayer_name"] = "{{TAXPAYER_NAME}}"
        notice_for_ai["gstin"] = "{{GSTIN}}"
        mapping = {"{{TAXPAYER_NAME}}": name or "[TAXPAYER NAME]", "{{GSTIN}}": gstin or "[GSTIN]"}
        explanations, extra = mask_identifiers(explanations or "", [name] if name else None)
        mapping.update({k: v for k, v in extra.items() if k != "{{TAXPAYER_NAME}}"})
    else:
        mapping = {"{{TAXPAYER_NAME}}": name or "[TAXPAYER NAME]", "{{GSTIN}}": gstin or "[GSTIN]"}
    if not notice_for_ai.get("issues"):
        notice_for_ai.pop("issues", None)
    facts = result_to_facts(result) if result else {}
    user = (
        f"<verified_notice>\n{json.dumps(notice_for_ai, ensure_ascii=False, default=str)}\n</verified_notice>\n"
        f"<user_explanations>\n{explanations or 'None provided'}\n</user_explanations>\n"
        f"<reconciliation_facts>\n{json.dumps(facts, ensure_ascii=False, indent=1)}\n</reconciliation_facts>\n"
        f"<retrieved_sources>\n{context_block(hits)}\n</retrieved_sources>\n"
        f"<authorisations>\nadmit_liability: {'yes' if admit_liability else 'no'}\n</authorisations>\n"
        f"Date today: {date.today().strftime('%d-%m-%Y')}")
    res = client.generate(P.system_prompt(P.P08_REPLY), user, temperature=0.3)
    if res.ok:
        body = unmask(res.text, mapping)
        res.text = f"{AI_LABEL}\n{DRAFT_DISCLAIMER}\n\n{body}"
    return res


def ai_verify_draft(client: GeminiClient, draft: str, notice: dict,
                    result: ReconciliationResult | None, hits: list) -> GeminiResult:
    masked, _ = mask_identifiers(draft, [notice.get("taxpayer_name")] if notice.get("taxpayer_name") else None)
    user = (f"<draft>\n{masked}\n</draft>\n<reconciliation_facts>\n"
            f"{json.dumps(result_to_facts(result) if result else {}, ensure_ascii=False)}\n</reconciliation_facts>\n"
            f"<retrieved_sources>\n{context_block(hits)}\n</retrieved_sources>")
    return client.generate(P.system_prompt(P.P09_VERIFY), user)


def deterministic_checks(draft: str, result: ReconciliationResult | None, notice: dict) -> list[str]:
    extras = [notice.get(k) for k in ("tax_amount", "interest_amount", "penalty_amount", "total_demand")
              if notice.get(k) not in (None, "")]
    findings = verify_draft_text(draft, None)
    if result is not None:
        from engine import verify_draft_amounts
        if result.total_unresolved > 0 and "unresolved" not in (draft or "").lower():
            findings.append(f"Draft does not mention the unresolved discrepancy of {fmt_inr(result.total_unresolved)}.")
        bad = verify_draft_amounts(draft, known_amounts(result, extras))
        if bad:
            findings.append("Amounts not traceable to the reconciliation engine or verified notice: " + ", ".join(bad))
    return findings
