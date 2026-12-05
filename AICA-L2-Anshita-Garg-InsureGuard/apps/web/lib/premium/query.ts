export type PremiumOptions = { classes: string[]; fys: string[] };

/** Builds the query string for a selection; "all" is written as no parameter. */
export function premiumQuery(sel: PremiumOptions, options: PremiumOptions): string {
  const params = new URLSearchParams();
  if (sel.classes.length && sel.classes.length < options.classes.length) {
    for (const c of sel.classes) params.append("class", c);
  }
  if (sel.fys.length && sel.fys.length < options.fys.length) {
    for (const f of sel.fys) params.append("fy", f);
  }
  return params.toString();
}
