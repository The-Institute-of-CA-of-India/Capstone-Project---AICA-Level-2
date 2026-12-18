/** Distinct colours for salesmen on maps and charts. */
export const SALES_COLORS = ["#0d9488", "#7c3aed", "#db2777", "#ea580c", "#2563eb", "#65a30d", "#0891b2", "#b45309", "#4f46e5", "#be123c"];
export const colorFor = (ids: string[], id: string) => SALES_COLORS[Math.max(0, ids.indexOf(id)) % SALES_COLORS.length];
