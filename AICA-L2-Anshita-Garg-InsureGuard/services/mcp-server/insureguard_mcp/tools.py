"""The read-only tools, as plain functions over a Store.

Conventions (the same as the web app and db/checks.sql):
- Money is stored in whole INR rupees and reported in crore (1 Cr = 1,00,00,000)
  as numbers rounded to 2 decimals, in fields ending `_cr`.
- Financial year runs 1 April to 31 March, labelled like FY2024-25. A claim
  belongs to the FY of its date of loss.
- outstanding = max(reserve - paid, 0); incurred = paid + outstanding.
- Draft claims (from incident emails, not yet notified to insurers) are not
  counted in claim totals; they are reported separately.
- Days left and claim ages are measured to the as-at date.

Invalid input raises InputError (shown to the model as a tool error). A
policy, claim or class that does not exist is not an error: the tool returns
{"found": false, ...} with suggestions.
"""

from __future__ import annotations

import difflib
import re
import uuid
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from .store import Store

CRORE = 10_000_000
OPEN_STATUSES = ("intimated", "under_survey", "open")
NIL_STATUSES = ("repudiated", "withdrawn")
DELAY_DAYS = 7
RENEWAL_STEPS = 6
MAX_EXPIRY_DAYS = 730
MAX_TREND_YEARS = 10
MAX_FY_SPAN = 15
MAX_LIST = 25
CLAIM_STATUS_FILTERS = ("open", "closed", "all")
CLAIM_SORTS = ("incurred", "date_of_loss", "days_to_intimate")
CLAIM_NO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/._ -]{0,59}$")
FY_RE = re.compile(r"^(?:FY)?\s*(\d{4})\s*-\s*(\d{2})$", re.IGNORECASE)


class InputError(ValueError):
    """The arguments are invalid; the message says how to fix them."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def cr(rupees: Any) -> float | None:
    if rupees is None:
        return None
    return round(float(rupees) / CRORE, 2)


def indian_group(n: float, decimals: int) -> str:
    """1234567.5 -> '12,34,567.50' (Indian digit grouping)."""
    whole, _, frac = f"{abs(n):.{decimals}f}".partition(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    text = ",".join(groups + [tail]) if groups else tail
    return ("-" if n < 0 else "") + text + (f".{frac}" if frac else "")


def money_text(rupees: float) -> str:
    """For sentences: INR 6.50 Cr, INR 11,800 Cr; INR 2.00 lakh below 1 crore; INR 10,000 below 1 lakh."""
    if abs(rupees) >= CRORE:
        value = rupees / CRORE
        return f"INR {indian_group(value, 0 if abs(value) >= 1000 else 2)} Cr"
    if abs(rupees) >= 100_000:
        return f"INR {indian_group(rupees / 100_000, 2)} lakh"
    return f"INR {indian_group(rupees, 0)}"


def to_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def fy_start(d: date) -> int:
    return d.year if d.month >= 4 else d.year - 1


def fy_label(start: int) -> str:
    return f"FY{start}-{(start + 1) % 100:02d}"


def fy_of(d: date) -> str:
    return fy_label(fy_start(d))


def parse_fy(text: str, arg: str) -> int:
    """'FY2024-25' or '2024-25' -> 2024. Raises InputError if malformed or inconsistent."""
    m = FY_RE.match(str(text or "").strip())
    if not m or (int(m.group(1)) + 1) % 100 != int(m.group(2)):
        raise InputError(f"{arg} must be a financial year like FY2024-25 (1 Apr 2024 to 31 Mar 2025); got {text!r}.")
    return int(m.group(1))


def norm(text: str) -> str:
    return re.sub(r"\s+", "", str(text or "")).upper()


def pct(new: float | None, old: float | None) -> float | None:
    if new is None or not old:
        return None
    return round((new - old) / old * 100, 1)


def outstanding(c: dict) -> float:
    return max(float(c.get("reserve") or 0) - float(c.get("paid") or 0), 0.0)


def incurred(c: dict) -> float:
    return float(c.get("paid") or 0) + outstanding(c)


class Lookup:
    """Indexes the reference tables once per call."""

    def __init__(self, store: Store):
        self.store = store
        self.policies = store.table("policies")
        self.policy_by_id = {p["id"]: p for p in self.policies}
        self.class_by_id = {c["id"]: c["name"] for c in store.table("policy_classes")}
        self.broker_by_id = {b["id"]: b["name"] for b in store.table("brokers")}
        self.insurer_by_id = {i["id"]: i["name"] for i in store.table("insurers")}
        self._layers: list[dict] | None = None
        self._premiums: list[dict] | None = None

    @property
    def layers(self) -> list[dict]:
        if self._layers is None:
            self._layers = self.store.table("policy_layers")
        return self._layers

    @property
    def premiums(self) -> list[dict]:
        if self._premiums is None:
            self._premiums = self.store.table("premium_history")
        return self._premiums

    def class_name(self, policy: dict | None) -> str:
        return self.class_by_id.get((policy or {}).get("class_id"), "Unclassified")

    def lead_insurer(self, policy_id: str) -> str | None:
        leads = sorted((l for l in self.layers if l["policy_id"] == policy_id and l["role"] == "lead"), key=lambda l: float(l["layer_from"]))
        return self.insurer_by_id.get(leads[0]["insurer_id"]) if leads else None

    def latest_premium(self, policy_id: str) -> dict | None:
        rows = [p for p in self.premiums if p["policy_id"] == policy_id]
        return max(rows, key=lambda p: p["financial_year"]) if rows else None


def rag(days_left: int) -> str:
    if days_left < 0:
        return "lapsed"
    if days_left <= 30:
        return "red"
    if days_left <= 60:
        return "amber"
    if days_left <= 90:
        return "yellow"
    return "green"


# ---------------------------------------------------------------------------
# 1. get_expiring_policies
# ---------------------------------------------------------------------------


def get_expiring_policies(store: Store, days: int, as_of: date) -> dict:
    if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= MAX_EXPIRY_DAYS:
        raise InputError(f"days must be a whole number from 1 to {MAX_EXPIRY_DAYS}; got {days!r}.")
    lk = Lookup(store)
    until = as_of + timedelta(days=days)
    tasks = store.table("renewal_tasks")
    done_by_term: dict[tuple[str, str], int] = defaultdict(int)
    for t in tasks:
        if t.get("done"):
            done_by_term[(t["policy_id"], str(t["term_end"])[:10])] += 1

    rows = []
    for p in lk.policies:
        end = to_date(p["period_end"])
        if p.get("status") != "active" or end is None or not as_of <= end <= until:
            continue
        left = (end - as_of).days
        prem = lk.latest_premium(p["id"])
        rows.append({
            "policy_no": p["policy_no"],
            "policy_id": p["id"],
            "class": lk.class_name(p),
            "insured": p["insured_entity"],
            "period_end": end.isoformat(),
            "days_left": left,
            "rag": rag(left),
            "lead_insurer": lk.lead_insurer(p["id"]),
            "broker": lk.broker_by_id.get(p.get("broker_id")) or "direct",
            "latest_premium_cr": cr(prem["premium"]) if prem else None,
            "premium_fy": prem["financial_year"] if prem else None,
            "renewal_checklist_done": f"{done_by_term[(p['id'], end.isoformat())]}/{RENEWAL_STEPS}",
        })
    rows.sort(key=lambda r: (r["period_end"], r["policy_no"]))
    lapsed = sum(1 for p in lk.policies if p.get("status") == "active" and to_date(p["period_end"]) and to_date(p["period_end"]) < as_of)
    out: dict[str, Any] = {
        "as_of": as_of.isoformat(),
        "window": f"{as_of.isoformat()} to {until.isoformat()}",
        "count": len(rows),
        "total_premium_cr": round(sum(r["latest_premium_cr"] or 0 for r in rows), 2),
        "policies": rows,
    }
    if not rows:
        out["message"] = f"No active policy expires in the next {days} days."
    if lapsed:
        out["note"] = f"{lapsed} active polic{'y has' if lapsed == 1 else 'ies have'} already passed the end date and {'is' if lapsed == 1 else 'are'} not listed."
    return out


# ---------------------------------------------------------------------------
# 2. get_claim_status
# ---------------------------------------------------------------------------


STATUS_TEXT = {
    "draft": "Draft (from an incident email; not yet notified to insurers)",
    "intimated": "Intimated", "under_survey": "Under survey", "open": "Open", "settled": "Settled",
    "closed": "Closed", "repudiated": "Repudiated", "withdrawn": "Withdrawn",
}


def get_claim_status(store: Store, claim_no: str, as_of: date) -> dict:
    text = str(claim_no or "").strip()
    if not CLAIM_NO_RE.match(text):
        raise InputError("claim_no must be a claim number like CLM/2025-26/OFF/006 (letters, digits and / . _ -, up to 60 characters).")
    claims = store.table("claims")
    want = norm(text)
    claim = next((c for c in claims if norm(c["claim_no"]) == want), None)
    if claim is None:
        numbers = [c["claim_no"] for c in claims]
        similar = difflib.get_close_matches(text.upper(), [n.upper() for n in numbers], n=5, cutoff=0.6)
        by_upper = {n.upper(): n for n in numbers}
        return {
            "found": False,
            "claim_no": text,
            "message": f"No claim has the number {text}.",
            "similar_claim_numbers": [by_upper[s] for s in similar],
        }

    lk = Lookup(store)
    policy = lk.policy_by_id.get(claim["policy_id"])
    loss = to_date(claim["date_of_loss"])
    intimated = to_date(claim.get("intimation_date"))
    status = claim["status"]
    out: dict[str, Any] = {
        "found": True,
        "as_of": as_of.isoformat(),
        "claim_no": claim["claim_no"],
        "status": status,
        "status_text": STATUS_TEXT.get(status, status),
        "policy_no": policy["policy_no"] if policy else None,
        "class": lk.class_name(policy),
        "insured": policy["insured_entity"] if policy else None,
        "date_of_loss": loss.isoformat(),
        "fy_of_loss": fy_of(loss),
        "cause": claim.get("cause_of_loss"),
        "location": claim.get("location"),
    }
    if status == "draft":
        deadline = to_date(claim.get("notification_deadline"))
        out.update({
            "estimated_loss_cr": cr(claim.get("estimated_loss")),
            "notification_deadline": deadline.isoformat() if deadline else None,
            "days_to_deadline": (deadline - as_of).days if deadline else None,
            "deadline_basis": claim.get("notification_basis"),
            "next_step": "Check the draft, send the intimation to the insurer yourself, then mark it intimated on /claims.",
        })
        return out

    payments = sorted((p for p in store.table("claim_payments") if p["claim_id"] == claim["id"]), key=lambda p: str(p["payment_date"]))
    days_to_intimate = (intimated - loss).days if intimated else None
    out.update({
        "intimation_date": intimated.isoformat() if intimated else None,
        "days_to_intimate": days_to_intimate,
        "delayed_intimation": days_to_intimate is not None and days_to_intimate > DELAY_DAYS,
        "surveyor": claim.get("surveyor"),
        "reserve_cr": cr(claim.get("reserve")),
        "paid_cr": cr(claim.get("paid")),
        "outstanding_cr": cr(outstanding(claim)),
        "incurred_cr": cr(incurred(claim)),
        "payments": len(payments),
        "last_payment": {"date": str(payments[-1]["payment_date"])[:10], "type": payments[-1]["type"], "amount_cr": cr(payments[-1]["amount"])} if payments else None,
        "closed_date": str(claim["closed_date"])[:10] if claim.get("closed_date") else None,
    })
    if status in OPEN_STATUSES:
        out["days_open"] = (as_of - loss).days
    return out


# ---------------------------------------------------------------------------
# 3. premium_trend
# ---------------------------------------------------------------------------


def _match_class(lk: Lookup, text: str) -> tuple[str | None, list[str]]:
    """(class name, candidates). Matches the name, its class code (OFF, MC...) or a unique part of the name."""
    names = sorted(set(lk.class_by_id.values()))
    q = text.strip().lower()
    for n in names:
        if n.lower() == q:
            return n, []
    codes: dict[str, set[str]] = defaultdict(set)
    for p in lk.policies:
        parts = str(p["policy_no"]).split("/")
        if len(parts) > 1:
            codes[parts[1].lower()].add(lk.class_name(p))
    if q in codes and len(codes[q]) == 1:
        return next(iter(codes[q])), []
    partial = [n for n in names if q in n.lower()]
    if len(partial) == 1:
        return partial[0], []
    return None, partial or names


def premium_trend(store: Store, policy_class: str, years: int) -> dict:
    text = str(policy_class or "").strip()
    if not text or len(text) > 60:
        raise InputError("policy_class must be a class name such as 'Marine Cargo' or a code such as 'MC'.")
    if not isinstance(years, int) or isinstance(years, bool) or not 1 <= years <= MAX_TREND_YEARS:
        raise InputError(f"years must be a whole number from 1 to {MAX_TREND_YEARS}; got {years!r}.")
    lk = Lookup(store)
    name, candidates = _match_class(lk, text)
    if name is None:
        several = 1 < len(candidates) < len(set(lk.class_by_id.values()))
        return {
            "found": False,
            "policy_class": text,
            "message": (f"'{text}' matches several policy classes." if several else f"No policy class is called '{text}'.") + " Use one of the names below.",
            "classes": candidates,
        }

    policy_ids = {p["id"] for p in lk.policies if lk.class_name(p) == name}
    by_fy: dict[str, dict[str, float]] = defaultdict(lambda: {"premium": 0.0, "sum_insured": 0.0, "deductible": 0.0, "policies": 0})
    for r in lk.premiums:
        if r["policy_id"] in policy_ids:
            agg = by_fy[r["financial_year"]]
            agg["premium"] += float(r["premium"] or 0)
            agg["sum_insured"] += float(r.get("sum_insured") or 0)
            agg["deductible"] += float(r.get("deductible") or 0)
            agg["policies"] += 1
    fys = sorted(by_fy)[-years:]
    if not fys:
        return {"found": True, "class": name, "message": f"No premium history is recorded for {name}.", "years": []}

    rows, prev = [], None
    for fy in fys:
        a = by_fy[fy]
        rows.append({
            "fy": fy,
            "premium_cr": cr(a["premium"]),
            "sum_insured_cr": cr(a["sum_insured"]) if a["sum_insured"] else None,
            "rate_on_si_pct": round(a["premium"] / a["sum_insured"] * 100, 4) if a["sum_insured"] else None,
            "deductible_cr": cr(a["deductible"]) if a["deductible"] else None,
            "change_vs_prior_pct": pct(a["premium"], prev),
        })
        prev = a["premium"]
    first, last = by_fy[fys[0]]["premium"], by_fy[fys[-1]]["premium"]
    span = len(fys) - 1
    out = {
        "found": True,
        "class": name,
        "years_shown": len(fys),
        "years": rows,
        "summary": {
            "from": fys[0],
            "to": fys[-1],
            "premium_change_pct": pct(last, first),
            "cagr_pct": round(((last / first) ** (1 / span) - 1) * 100, 1) if span and first > 0 and last > 0 else None,
            "policies_in_class": len(policy_ids),
        },
    }
    if len(fys) < years:
        out["note"] = f"Only {len(fys)} financial year{'s' if len(fys) != 1 else ''} of premium history exist for {name}."
    return out


# ---------------------------------------------------------------------------
# 4. claims_summary
# ---------------------------------------------------------------------------


def claims_summary(store: Store, from_fy: str, to_fy: str, as_of: date) -> dict:
    start, end = parse_fy(from_fy, "from_fy"), parse_fy(to_fy, "to_fy")
    if start > end:
        raise InputError(f"from_fy ({fy_label(start)}) is after to_fy ({fy_label(end)}). Put the earlier year first.")
    if end - start + 1 > MAX_FY_SPAN:
        raise InputError(f"Ask for at most {MAX_FY_SPAN} financial years at a time.")
    lk = Lookup(store)
    all_claims = store.table("claims")
    in_range = lambda c: start <= fy_start(to_date(c["date_of_loss"])) <= end  # noqa: E731
    drafts = [c for c in all_claims if c["status"] == "draft" and in_range(c)]
    claims = [c for c in all_claims if c["status"] != "draft" and in_range(c) and to_date(c["date_of_loss"]) <= as_of]

    fys = [fy_label(y) for y in range(start, end + 1)]
    premium_by_fy: dict[str, float] = defaultdict(float)
    for r in lk.premiums:
        premium_by_fy[r["financial_year"]] += float(r["premium"] or 0)

    def agg(rows: list[dict]) -> dict:
        paid = sum(float(c.get("paid") or 0) for c in rows)
        out = sum(outstanding(c) for c in rows)
        return {"count": len(rows), "paid_cr": cr(paid), "outstanding_cr": cr(out), "incurred_cr": cr(paid + out), "_incurred": paid + out}

    by_fy = []
    for fy in fys:
        rows = [c for c in claims if fy_of(to_date(c["date_of_loss"])) == fy]
        a = agg(rows)
        prem = premium_by_fy.get(fy, 0.0)
        by_fy.append({
            "fy": fy, "count": a["count"], "paid_cr": a["paid_cr"], "outstanding_cr": a["outstanding_cr"], "incurred_cr": a["incurred_cr"],
            "premium_cr": cr(prem) if prem else None,
            "loss_ratio_pct": round(a["_incurred"] / prem * 100, 1) if prem else None,
        })

    by_class_rows: dict[str, list[dict]] = defaultdict(list)
    for c in claims:
        by_class_rows[lk.class_name(lk.policy_by_id.get(c["policy_id"]))].append(c)
    by_class = sorted(
        ({"class": k, **{x: y for x, y in agg(v).items() if not x.startswith("_")}} for k, v in by_class_rows.items()),
        key=lambda r: (-(r["incurred_cr"] or 0), r["class"]),
    )
    status_counts: dict[str, int] = defaultdict(int)
    for c in claims:
        status_counts[c["status"]] += 1

    total = agg(claims)
    largest = max(claims, key=incurred, default=None)
    delayed = sum(1 for c in claims if c.get("intimation_date") and (to_date(c["intimation_date"]) - to_date(c["date_of_loss"])).days > DELAY_DAYS)
    with_prem = [r for r in by_fy if r["premium_cr"]]
    prem_total = sum(premium_by_fy.get(r["fy"], 0) for r in with_prem)
    inc_with_prem = sum(incurred(c) for c in claims if premium_by_fy.get(fy_of(to_date(c["date_of_loss"]))))
    out: dict[str, Any] = {
        "as_of": as_of.isoformat(),
        "range": f"{fys[0]} to {fys[-1]}",
        "totals": {
            "count": total["count"],
            "open": sum(status_counts.get(s, 0) for s in OPEN_STATUSES),
            "paid_cr": total["paid_cr"],
            "outstanding_cr": total["outstanding_cr"],
            "incurred_cr": total["incurred_cr"],
            "delayed_intimations": delayed,
            "loss_ratio_pct": round(inc_with_prem / prem_total * 100, 1) if prem_total else None,
            "loss_ratio_years": f"{with_prem[0]['fy']} to {with_prem[-1]['fy']}" if with_prem else None,
            "largest_loss": {
                "claim_no": largest["claim_no"],
                "class": lk.class_name(lk.policy_by_id.get(largest["policy_id"])),
                "incurred_cr": cr(incurred(largest)),
            } if largest else None,
        },
        "by_fy": by_fy,
        "by_class": by_class,
        "by_status": dict(sorted(status_counts.items())),
    }
    if drafts:
        out["drafts_not_counted"] = {
            "count": len(drafts),
            "estimated_loss_cr": cr(sum(float(c.get("estimated_loss") or 0) for c in drafts)),
            "note": "Draft claims from incident emails, not yet notified to insurers.",
        }
    if not claims:
        out["message"] = f"No claims with a date of loss in {fys[0]} to {fys[-1]}" + (f" up to {as_of.isoformat()}." if end >= fy_start(as_of) else ".")
    return out


# ---------------------------------------------------------------------------
# 5. analyse_policy_gap
# ---------------------------------------------------------------------------


def _find_policy(lk: Lookup, ref: str) -> dict | None:
    ref = ref.strip()
    try:
        return lk.policy_by_id.get(str(uuid.UUID(ref)))
    except ValueError:
        want = norm(ref)
        return next((p for p in lk.policies if norm(p["policy_no"]) == want), None)


def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def analyse_policy_gap(store: Store, policy_id: str, as_of: date) -> dict:
    ref = str(policy_id or "").strip()
    if not ref or len(ref) > 60:
        raise InputError("policy_id must be a policy UUID or a policy number such as IG/OFF/2025-26/0001.")
    lk = Lookup(store)
    policy = _find_policy(lk, ref)
    if policy is None:
        numbers = [p["policy_no"] for p in lk.policies]
        return {
            "found": False,
            "policy_id": ref,
            "message": f"No policy has the id or number {ref}.",
            "similar_policy_numbers": difflib.get_close_matches(ref.upper(), numbers, n=5, cutoff=0.5) or numbers[:12],
        }

    analyses = sorted((a for a in store.table("policy_analyses") if a["policy_id"] == policy["id"]), key=lambda a: str(a["created_at"]))
    head = {
        "found": True,
        "as_of": as_of.isoformat(),
        "policy": {
            "policy_no": policy["policy_no"],
            "policy_id": policy["id"],
            "class": lk.class_name(policy),
            "insured": policy["insured_entity"],
            "period": f"{str(policy['period_start'])[:10]} to {str(policy['period_end'])[:10]}",
            "status": policy.get("status"),
        },
    }
    if not analyses:
        return {**head, "analysis": None, "message": "This policy has no AI analysis yet. Upload its wording on /analyser to create one."}

    a = analyses[-1]
    ex: dict[str, dict] = a.get("extracted") or {}
    gaps: list[dict] = []

    def gap(severity: str, area: str, finding: str, item: dict | None = None) -> None:
        g = {"severity": severity, "area": area, "finding": finding}
        if item:
            g["source_clause"] = item.get("source_clause")
            g["page"] = item.get("page")
        gaps.append(g)

    if not a.get("verified"):
        gap("Medium", "Review", "The latest AI analysis has not been verified by a reviewer; check it against the wording.")
    for key, item in ex.items():
        if item.get("provenance_check") == "not_found":
            gap("High", key, "The quoted source text was not found in the wording; treat this value as unsupported.", item)

    prem = lk.latest_premium(policy["id"])
    si = ex.get("sum_insured")
    if si is None:
        gap("Low", "sum_insured", "Not covered by the latest analysis.")
    elif prem and prem.get("sum_insured") and _num(si.get("value")) is not None:
        reg, wording = float(prem["sum_insured"]), _num(si["value"])
        if abs(wording - reg) > 0.01 * reg:
            gap("High", "sum_insured", f"Wording says {money_text(wording)}; the register ({prem['financial_year']}) has {money_text(reg)}.", si)

    ded = ex.get("deductible")
    if ded is None:
        gap("Low", "deductible", "No deductible in the latest analysis.")
    elif prem and prem.get("deductible") and _num(ded.get("value")) is not None:
        reg, wording = float(prem["deductible"]), _num(ded["value"])
        if abs(wording - reg) > 0.01 * reg:
            gap("High", "deductible", f"Wording says {money_text(wording)}; the register ({prem['financial_year']}) has {money_text(reg)}.", ded)

    period = ex.get("period")
    if period:
        ws, we = period.get("start_date"), period.get("end_date")
        rs, re_ = str(policy["period_start"])[:10], str(policy["period_end"])[:10]
        if (ws and ws != rs) or (we and we != re_):
            gap("High", "period", f"Wording period {ws} to {we} differs from the register {rs} to {re_}.", period)

    notif = ex.get("claim_notification_period")
    reg_days = policy.get("claim_notification_days")
    if notif is None:
        gap("Medium", "claim_notification_period", "No claim notification period in the latest analysis; the deadline for notifying a loss is unknown.")
    else:
        days = _num(notif.get("value"))
        if days is not None and reg_days and int(days) != int(reg_days):
            gap("Medium", "claim_notification_period", f"Wording allows {int(days)} days; the register has {reg_days} days. Draft-claim deadlines use the register.", notif)
        if days is not None and days <= 14:
            gap("Medium", "claim_notification_period", f"Only {int(days)} days to notify a loss: a late notice can defeat a claim.", notif)

    sub_limits = []
    for key, item in ex.items():
        if key.startswith("sub_limit_"):
            v = _num(item.get("value"))
            sub_limits.append({"name": key.removeprefix("sub_limit_").replace("_", " "), "limit_cr": cr(v) if v is not None else None,
                               "limit_text": None if v is not None else item.get("value"), "source_clause": item.get("source_clause"), "page": item.get("page")})
            si_value = _num(si.get("value")) if si else (float(prem["sum_insured"]) if prem and prem.get("sum_insured") else None)
            if v is not None and si_value and v > si_value:
                gap("Low", key, "Sub-limit is larger than the sum insured.", item)
    exclusions = [{"title": item.get("title") or key.removeprefix("exclusion_").replace("_", " "), "summary": item.get("value"), "page": item.get("page")}
                  for key, item in ex.items() if key.startswith("exclusion_")]

    order = {"High": 0, "Medium": 1, "Low": 2}
    gaps.sort(key=lambda g: order[g["severity"]])
    return {
        **head,
        "analysis": {
            "id": a["id"],
            "created_at": str(a["created_at"])[:19],
            "verified": bool(a.get("verified")),
            "verified_by": a.get("verified_by"),
            "items_extracted": len(ex),
            "analyses_on_file": len(analyses),
        },
        "gap_count": {"high": sum(g["severity"] == "High" for g in gaps), "medium": sum(g["severity"] == "Medium" for g in gaps), "low": sum(g["severity"] == "Low" for g in gaps)},
        "gaps": gaps,
        "sub_limits": sub_limits,
        "exclusions": exclusions,
        "note": "Findings compare the AI-extracted wording with the policy register. AI output must be checked against the original wording.",
    }


# ---------------------------------------------------------------------------
# Shared: premium by FY for one class
# ---------------------------------------------------------------------------


def _class_by_fy(lk: Lookup, name: str) -> dict[str, dict[str, float]]:
    ids = {p["id"] for p in lk.policies if lk.class_name(p) == name}
    by_fy: dict[str, dict[str, float]] = defaultdict(lambda: {"premium": 0.0, "sum_insured": 0.0})
    for r in lk.premiums:
        if r["policy_id"] in ids:
            by_fy[r["financial_year"]]["premium"] += float(r["premium"] or 0)
            by_fy[r["financial_year"]]["sum_insured"] += float(r.get("sum_insured") or 0)
    return by_fy


# ---------------------------------------------------------------------------
# 6. list_claims
# ---------------------------------------------------------------------------


def list_claims(
    store: Store,
    as_of: date,
    status: str = "all",
    delayed_only: bool = False,
    sort_by: str = "incurred",
    from_fy: str | None = None,
    to_fy: str | None = None,
    policy_class: str | None = None,
    limit: int = 10,
) -> dict:
    """Individual claims, filtered and sorted: e.g. the largest open claims, or claims intimated late."""
    if status not in CLAIM_STATUS_FILTERS:
        raise InputError(f"status must be one of {', '.join(CLAIM_STATUS_FILTERS)}.")
    if sort_by not in CLAIM_SORTS:
        raise InputError(f"sort_by must be one of {', '.join(CLAIM_SORTS)}.")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_LIST:
        raise InputError(f"limit must be a whole number from 1 to {MAX_LIST}; got {limit!r}.")
    start = parse_fy(from_fy, "from_fy") if from_fy else None
    end = parse_fy(to_fy, "to_fy") if to_fy else None
    if start is not None and end is not None and start > end:
        raise InputError("from_fy is after to_fy. Put the earlier year first.")
    lk = Lookup(store)
    class_name = None
    if policy_class:
        class_name, candidates = _match_class(lk, str(policy_class))
        if class_name is None:
            return {"found": False, "policy_class": policy_class, "message": f"No single policy class matches '{policy_class}'.", "classes": candidates}

    rows = []
    for c in store.table("claims"):
        loss = to_date(c["date_of_loss"])
        if c["status"] == "draft" or loss > as_of:
            continue
        is_open = c["status"] in OPEN_STATUSES
        if (status == "open" and not is_open) or (status == "closed" and is_open):
            continue
        y = fy_start(loss)
        if (start is not None and y < start) or (end is not None and y > end):
            continue
        cls = lk.class_name(lk.policy_by_id.get(c["policy_id"]))
        if class_name and cls != class_name:
            continue
        intimated = to_date(c.get("intimation_date"))
        dti = (intimated - loss).days if intimated else None
        delayed = dti is not None and dti > DELAY_DAYS
        if delayed_only and not delayed:
            continue
        row = {
            "claim_no": c["claim_no"],
            "class": cls,
            "status": c["status"],
            "date_of_loss": loss.isoformat(),
            "fy_of_loss": fy_of(loss),
            "cause": c.get("cause_of_loss"),
            "days_to_intimate": dti,
            "delayed_intimation": delayed,
            "paid_cr": cr(c.get("paid")),
            "outstanding_cr": cr(outstanding(c)),
            "incurred_cr": cr(incurred(c)),
            "_inc": incurred(c),
        }
        if is_open:
            row["days_open"] = (as_of - loss).days
        rows.append(row)

    key = {
        "incurred": lambda r: -r["_inc"],
        "date_of_loss": lambda r: tuple(-ord(ch) for ch in r["date_of_loss"]),
        "days_to_intimate": lambda r: -(r["days_to_intimate"] if r["days_to_intimate"] is not None else -1),
    }[sort_by]
    rows.sort(key=key)
    return {
        "as_of": as_of.isoformat(),
        "filters": {"status": status, "delayed_only": bool(delayed_only), "sort_by": sort_by,
                    "from_fy": fy_label(start) if start is not None else None, "to_fy": fy_label(end) if end is not None else None, "policy_class": class_name},
        "matching": len(rows),
        "total_incurred_cr": cr(sum(r["_inc"] for r in rows)),
        "claims": [{k: v for k, v in r.items() if k != "_inc"} for r in rows[:limit]],
        "note": f"Delayed = intimated more than {DELAY_DAYS} days after the loss. Draft claims are not included.",
    }


# ---------------------------------------------------------------------------
# 7. compare_premium_rates
# ---------------------------------------------------------------------------


def compare_premium_rates(store: Store, years: int) -> dict:
    """Every class at once: rate on sum insured now against `years` years earlier, highest rate increase first."""
    if not isinstance(years, int) or isinstance(years, bool) or not 1 <= years <= MAX_TREND_YEARS:
        raise InputError(f"years must be a whole number from 1 to {MAX_TREND_YEARS}; got {years!r}.")
    lk = Lookup(store)
    rows = []
    for name in sorted(set(lk.class_by_id.values())):
        by_fy = _class_by_fy(lk, name)
        fys = sorted(by_fy)
        if len(fys) < 2:
            rows.append({"class": name, "from": fys[0] if fys else None, "to": fys[0] if fys else None,
                         "rate_change_pct": None, "premium_change_pct": None, "note": "Not enough premium history."})
            continue
        frm, to = fys[max(0, len(fys) - 1 - years)], fys[-1]
        a, b = by_fy[frm], by_fy[to]
        ra = a["premium"] / a["sum_insured"] if a["sum_insured"] else None
        rb = b["premium"] / b["sum_insured"] if b["sum_insured"] else None
        rows.append({
            "class": name,
            "from": frm,
            "to": to,
            "rate_from_pct": round(ra * 100, 4) if ra is not None else None,
            "rate_to_pct": round(rb * 100, 4) if rb is not None else None,
            "rate_change_pct": pct(rb, ra) if ra is not None and rb is not None else None,
            "premium_from_cr": cr(a["premium"]),
            "premium_to_cr": cr(b["premium"]),
            "premium_change_pct": pct(b["premium"], a["premium"]),
            "sum_insured_change_pct": pct(b["sum_insured"], a["sum_insured"]) if a["sum_insured"] and b["sum_insured"] else None,
        })
    rows.sort(key=lambda r: (-(r["rate_change_pct"] if r["rate_change_pct"] is not None else float("-inf")), r["class"]))
    return {
        "years": years,
        "basis": f"Rate = premium ÷ sum insured for the class. Change from the FY {years} year{'' if years == 1 else 's'} before the latest to the latest FY.",
        "classes": rows,
    }
