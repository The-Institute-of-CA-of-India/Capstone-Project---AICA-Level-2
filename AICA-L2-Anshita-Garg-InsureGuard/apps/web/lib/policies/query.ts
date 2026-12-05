import type { PolicyFilters, PolicyOptions } from "./compute";

/** Query string for a filter selection; empty search and "all" selections are omitted. */
export function policiesQuery(f: PolicyFilters, options: PolicyOptions, asOf?: string | null): string {
  const params = new URLSearchParams();
  if (f.q) params.set("q", f.q);
  if (f.classes.length && f.classes.length < options.classes.length) for (const c of f.classes) params.append("class", c);
  if (f.insurers.length && f.insurers.length < options.insurers.length) for (const i of f.insurers) params.append("insurer", i);
  if (f.statuses.length && f.statuses.length < options.statuses.length) for (const s of f.statuses) params.append("status", s);
  if (f.expiry) params.set("expiry", f.expiry);
  if (asOf) params.set("asOf", asOf);
  return params.toString();
}

/** Link to a policy's detail page, keeping ?asOf= when it was set in the URL. */
export function policyHref(id: string, asOf?: string | null): string {
  return `/policies/${id}${asOf ? `?asOf=${encodeURIComponent(asOf)}` : ""}`;
}
