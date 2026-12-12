"""Regenerate 05_Sample_Outputs from the demonstration engagement, entirely through the engine
(no UI, no AI call). Run from the sahakar_audit_grade folder:

    python tools/generate_sample_outputs.py  <output_dir>

Produces: DRAFT marksheet/report (before approval), APPROVED marksheet/report (after a simulated approval in
demonstration mode), the information requisition, and the working-paper JSON (secrets scrubbed). The APPROVED outputs
are built only from engine.approval.approved_assessment, i.e. from an independently re-verified result.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine import ai_assist  # noqa: E402
from engine.approval import approve_engagement, approved_assessment, assess, file_sha256  # noqa: E402
from engine.export_excel import build_workbook  # noqa: E402
from engine.inputs import zero_confirmations  # noqa: E402
from engine.readiness import _zeros_sig  # noqa: E402
from engine.regulatory import requisition  # noqa: E402
from engine.report_docx import build_report, build_requisition  # noqa: E402
from engine.inputs import empty_inputs  # noqa: E402
from engine.scoring import accept_proposal, load_framework, merge_proposals, parameter_index, propose_computed, set_decision  # noqa: E402
from engine.session_store import log_event, new_session, to_json  # noqa: E402
from engine.validation import fingerprint as vfp, validate_relationships  # noqa: E402

FW_PATH = os.path.join(ROOT, "config", "framework_camelsc_ucb_2005.json")
REG_PATH = os.path.join(ROOT, "config", "regulatory_tables.json")


def build_demo_session(FW):
    PIDX = parameter_index(FW)
    s = new_session(FW["framework_id"])
    demo = json.load(open(os.path.join(ROOT, "demo", "demo_bank_inputs.json"), encoding="utf-8"))
    s["bank"].update(demo["bank"]); s["inputs"] = demo["inputs"]
    for k, v in empty_inputs().items():
        s["inputs"].setdefault(k, v)
    log_event(s, "session", "Demonstration engagement loaded (fictional bank)")
    marks = json.load(open(os.path.join(ROOT, "demo", "demo_decisions.json"), encoding="utf-8"))
    for pid, d in marks.items():
        set_decision(s["decisions"], PIDX[pid], d["final"], d.get("rationale", ""), d.get("evidence_ref", ""), choice_index=d.get("choice_index"))
    A = assess(FW, s, file_sha256(FW_PATH), file_sha256(REG_PATH))
    merge_proposals(s["decisions"], propose_computed(FW, A["metrics"]))
    for pid in list(s["decisions"]):
        if s["decisions"][pid].get("status") == "proposed":
            accept_proposal(s["decisions"], PIDX[pid])
    vf = validate_relationships(s["inputs"])
    if vf["warnings"]:
        s["settings"]["warnings_ack_sig"] = vfp({"warnings": vf["warnings"]})
    s["settings"]["zeros_confirmed_sig"] = _zeros_sig(zero_confirmations(s["inputs"]))
    A = assess(FW, s, file_sha256(FW_PATH), file_sha256(REG_PATH))
    for f in A["flags"]:
        s["flag_resolutions"][f["key"]] = {"status": "explained", "fingerprint": f["fingerprint"], "note": "Reviewed with the engagement partner: NIM compression is structural (deposit repricing in FY 2025-26, WP E-2); management marks rest on documented board conduct and committee functioning (WP M-1 to M-6).", "by": "CA Demo Partner"}
    text, src = ai_assist.draft_basis_narrative("", "", _narrative_ctx(s, A))
    from engine.readiness import current_sig
    sig = current_sig(s, A["composite"])
    s["narrative"] = {"text": text, "source": src, "sig": sig, "user_edited": False, "confirmed_sig": sig}
    log_event(s, "report", "Basis narrative drafted (template) and confirmed")
    return s


def _narrative_ctx(s, A):
    PIDX = parameter_index(load_framework(FW_PATH))
    return {"bank": s["bank"], "metrics": {k: v.value for k, v in A["metrics"].items()}, "components": A["rows"],
            "composite": {k: v for k, v in A["composite"].items() if k != "rows"},
            "judgement_rationales": {pid: {"title": PIDX[pid]["title"], "marks": d.get("final"), "max": PIDX[pid]["max"], "rationale": d.get("rationale"), "evidence": d.get("evidence_ref")}
                                     for pid, d in s["decisions"].items() if pid in PIDX and PIDX[pid]["tier"] != "computed" and d.get("final") is not None}}


def main(out):
    os.makedirs(out, exist_ok=True)
    FW = load_framework(FW_PATH); fwh, regh = file_sha256(FW_PATH), file_sha256(REG_PATH)
    s = build_demo_session(FW)
    safe = "Sahyadri_UCB"; fy = s["bank"]["fy"]
    # ---- DRAFT (not yet approved). The builders re-assess, re-verify the approval and read the validation status themselves.
    AA = approved_assessment(FW, s, fwh, regh); assert not AA["approved"]
    open(os.path.join(out, f"Audit_Classification_Marksheet_{safe}_{fy}_DRAFT.xlsx"), "wb").write(build_workbook(s, FW_PATH, REG_PATH))
    open(os.path.join(out, f"Audit_Classification_Report_{safe}_{fy}_DRAFT.docx"), "wb").write(build_report(s, FW_PATH, REG_PATH))
    # ---- simulated approval (demonstration mode) through the only approval path
    approve_engagement(FW, s, "CA Demo Partner", "Partner, M.No. 000000 (fictional)", fwh, regh)
    AA = approved_assessment(FW, s, fwh, regh); assert AA["approved"], AA["approval_reason"]
    open(os.path.join(out, f"Audit_Classification_Marksheet_{safe}_{fy}_APPROVED.xlsx"), "wb").write(build_workbook(s, FW_PATH, REG_PATH))
    open(os.path.join(out, f"Audit_Classification_Report_{safe}_{fy}_APPROVED.docx"), "wb").write(build_report(s, FW_PATH, REG_PATH))
    req = requisition(FW, AA["readiness"]["missing_inputs"], s["decisions"], s["bank"])
    open(os.path.join(out, f"Information_Requisition_{safe}_{fy}.docx"), "wb").write(build_requisition(req))
    open(os.path.join(out, f"SAG_workingpaper_{safe}_{fy}.json"), "w", encoding="utf-8").write(to_json(s))
    print(f"composite {AA['composite']['weighted_average']} -> {AA['composite']['weighted_average_rounded']} grade {AA['composite']['grade']}; approval mode {s['approval']['mode']}; outputs in {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "sample_outputs"))
