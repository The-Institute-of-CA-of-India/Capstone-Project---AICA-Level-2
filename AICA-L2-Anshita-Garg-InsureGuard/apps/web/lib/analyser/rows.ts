/** Turn an analysis into table rows (Item, Value, Source clause, Page). Pure; no React. */

import { CRORE, formatCrore, formatDate, formatINR } from "../format";

import type { Analysis, ProvenanceCheck, Sourced } from "./types";

export type Row = {
  key: string;
  section: string;
  item: string;
  value: string;
  /** Wording as written, when it adds to the formatted value. */
  detail: string | null;
  sourceClause: string | null;
  clauseRef: string | null;
  page: number | null;
  provenance: ProvenanceCheck | null;
  /** True when the document does not state this item. */
  missing: boolean;
};

export const NOT_STATED = "Not stated in the document";

export function money(rupees: number): string {
  return rupees >= CRORE ? formatCrore(rupees) : formatINR(rupees);
}

function src(s: Sourced) {
  return { sourceClause: s.source_clause, clauseRef: s.clause_ref, page: s.page, provenance: s.provenance_check ?? null, missing: false };
}

function missing(section: string, item: string, key: string): Row {
  return { key, section, item, value: NOT_STATED, detail: null, sourceClause: null, clauseRef: null, page: null, provenance: null, missing: true };
}

function period(start: string | null, end: string | null): string | null {
  if (!start && !end) return null;
  return `${start ? formatDate(start) : "?"} to ${end ? formatDate(end) : "?"}`;
}

export function buildRows(a: Analysis): Row[] {
  const rows: Row[] = [];
  const S = "Schedule";

  for (const [key, label] of [["policy_number", "Policy number"], ["insured", "Insured"], ["insurer", "Insurer"]] as const) {
    const it = a[key];
    rows.push(it ? { key, section: S, item: label, value: it.value, detail: null, ...src(it) } : missing(S, label, key));
  }

  const si = a.sum_insured;
  rows.push(
    si
      ? {
          key: "sum_insured",
          section: S,
          item: "Sum insured",
          value: si.amount_inr !== null ? money(si.amount_inr) : si.text,
          detail: [si.amount_inr !== null ? si.text : null, si.basis ? `Basis: ${si.basis}` : null].filter(Boolean).join(" · ") || null,
          ...src(si),
        }
      : missing(S, "Sum insured", "sum_insured"),
  );

  const p = a.period;
  rows.push(
    p
      ? { key: "period", section: S, item: "Period", value: period(p.start_date, p.end_date) ?? p.text, detail: period(p.start_date, p.end_date) ? p.text : null, ...src(p) }
      : missing(S, "Period", "period"),
  );

  if (a.deductibles.length === 0) rows.push(missing(S, "Deductible", "deductible"));
  a.deductibles.forEach((d, i) =>
    rows.push({
      key: `deductible-${i}`,
      section: S,
      item: a.deductibles.length > 1 ? `Deductible: ${d.applies_to}` : "Deductible",
      value: d.amount_inr !== null ? money(d.amount_inr) : d.text,
      detail: [a.deductibles.length > 1 ? null : d.applies_to, d.amount_inr !== null ? d.text : null].filter(Boolean).join(" · ") || null,
      ...src(d),
    }),
  );

  const n = a.claim_notification_period;
  rows.push(
    n
      ? { key: "claim_notification_period", section: S, item: "Claim notification period", value: n.days !== null ? `${n.days} days` : n.text, detail: n.days !== null ? n.text : null, ...src(n) }
      : missing(S, "Claim notification period", "claim_notification_period"),
  );

  const list = (section: string, key: string, items: { item: string; value: string; detail: string | null; s: Sourced }[]) => {
    if (items.length === 0) {
      rows.push({ ...missing(section, `No ${section.toLowerCase()} found`, `${key}-none`), value: "None found in the document" });
      return;
    }
    items.forEach((x, i) => rows.push({ key: `${key}-${i}`, section, item: x.item, value: x.value, detail: x.detail, ...src(x.s) }));
  };

  list(
    "Sub-limits",
    "sub_limit",
    a.sub_limits.map((s) => ({
      item: s.name,
      value: s.amount_inr !== null ? money(s.amount_inr) : s.limit_text,
      detail: s.amount_inr !== null ? s.limit_text : null,
      s,
    })),
  );
  list("Exclusions", "exclusion", a.exclusions.map((t) => ({ item: t.title, value: t.summary, detail: null, s: t })));
  list("Warranties", "warranty", a.warranties.map((t) => ({ item: t.title, value: t.summary, detail: null, s: t })));
  list("Conditions", "condition", a.conditions.map((t) => ({ item: t.title, value: t.summary, detail: null, s: t })));
  return rows;
}

/** "exclusions.fire_and_explosion.pressure_vessel" -> "Exclusions · Fire and explosion · Pressure vessel" */
export function fieldLabel(field: string): string {
  return field
    .split(".")
    .map((part) => part.replace(/_/g, " ").trim())
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" · ");
}

export function provenanceCounts(rows: Row[]) {
  const c = { verified: 0, page_corrected: 0, not_found: 0 };
  for (const r of rows) if (r.provenance) c[r.provenance]++;
  return c;
}
