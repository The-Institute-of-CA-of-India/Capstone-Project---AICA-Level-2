import type { ClaimsFilters, ClaimsOptions } from "./compute";

/** Query string for a filter selection; "all" and the default FY range are omitted. */
export function claimsQuery(f: ClaimsFilters, options: ClaimsOptions, asOf?: string | null): string {
  const params = new URLSearchParams();
  if (f.classes.length && f.classes.length < options.classes.length) for (const c of f.classes) params.append("class", c);
  if (f.from) params.set("from", f.from);
  if (f.to) params.set("to", f.to);
  if (f.statuses.length && f.statuses.length < options.statuses.length) for (const s of f.statuses) params.append("status", s);
  if (asOf) params.set("asOf", asOf);
  return params.toString();
}
