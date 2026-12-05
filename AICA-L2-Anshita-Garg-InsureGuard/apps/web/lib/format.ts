/**
 * Money formatting. Amounts are stored as whole INR rupees and shown in
 * crore (Cr) or lakh (L) using Indian digit grouping.
 *   1 lakh  = 1,00,000 rupees
 *   1 crore = 1,00,00,000 rupees
 */

export const LAKH = 100_000;
export const CRORE = 10_000_000;

export type INRUnit = "auto" | "crore" | "lakh" | "rupees";

export type FormatINROptions = {
  /** "auto" (default) picks crore, lakh or rupees by size. */
  unit?: INRUnit;
  /** Decimal places for crore and lakh (default 2). Rupees never show decimals. */
  decimals?: number;
  /** Text returned for null, undefined or NaN (default "—"). */
  empty?: string;
};

function group(value: number, decimals: number): string {
  return new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value);
}

/**
 * Format rupees for display.
 *
 *   formatINR(125_000_000)              → "₹12.50 Cr"
 *   formatINR(4_500_000)                → "₹45.00 L"
 *   formatINR(85_000)                   → "₹85,000"
 *   formatINR(12_345_678_900)           → "₹1,234.57 Cr"
 *   formatINR(4_500_000, { unit: "crore" }) → "₹0.45 Cr"
 *   formatINR(-20_000_000)              → "-₹2.00 Cr"
 */
export function formatINR(
  rupees: number | string | null | undefined,
  { unit = "auto", decimals = 2, empty = "—" }: FormatINROptions = {},
): string {
  if (rupees === null || rupees === undefined || rupees === "") return empty;
  const value = typeof rupees === "string" ? Number(rupees) : rupees;
  if (!Number.isFinite(value)) return empty;

  const sign = value < 0 ? "-" : "";
  const abs = Math.abs(value);

  // Choose the unit on the rounded figure, so 99,99,999 shows as "₹1.00 Cr", not "₹100.00 L".
  const roundedLakh = Number((abs / LAKH).toFixed(decimals));
  const resolved: Exclude<INRUnit, "auto"> =
    unit !== "auto"
      ? unit
      : roundedLakh >= 100
        ? "crore"
        : Math.round(abs) >= LAKH
          ? "lakh"
          : "rupees";

  switch (resolved) {
    case "crore":
      return `${sign}₹${group(abs / CRORE, decimals)} Cr`;
    case "lakh":
      return `${sign}₹${group(abs / LAKH, decimals)} L`;
    case "rupees":
      return `${sign}₹${group(Math.round(abs), 0)}`;
  }
}

/**
 * Always in crore, with fewer decimals for big figures so tiles stay readable:
 *   ≥ ₹1,000 Cr → 0 dp ("₹1,34,044 Cr"), otherwise 2 dp ("₹223.58 Cr", "₹0.45 Cr").
 */
export function formatCrore(rupees: number | string | null | undefined, empty = "—"): string {
  const value = typeof rupees === "string" ? Number(rupees) : rupees;
  if (value === null || value === undefined || !Number.isFinite(value)) return empty;
  const decimals = Math.abs(value) >= 1_000 * CRORE ? 0 : 2;
  return formatINR(value, { unit: "crore", decimals, empty });
}

/** Signed percentage change, e.g. 0.0152 → "+1.5%". */
export function formatChange(fraction: number | null | undefined): string | null {
  if (fraction === null || fraction === undefined || !Number.isFinite(fraction)) return null;
  const pct = fraction * 100;
  return `${pct >= 0 ? "+" : "−"}${Math.abs(pct).toFixed(1)}%`;
}

/** "2026-03-31" → "31 Mar 2026" (read as a calendar date, no time-zone shift). */
export function formatDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Intl.DateTimeFormat("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(Date.UTC(y, m - 1, d)));
}

/** Rupees to crore as a plain number, for charts and maths. */
export function toCrore(rupees: number): number {
  return rupees / CRORE;
}

/** A rate held as a fraction (0.0125) shown as a percentage, with more decimals below 1%. */
export function formatRate(fraction: number | null | undefined, empty = "—"): string {
  if (fraction === null || fraction === undefined || !Number.isFinite(fraction)) return empty;
  const pct = fraction * 100;
  return `${pct.toFixed(pct < 1 ? 3 : 2)}%`;
}
