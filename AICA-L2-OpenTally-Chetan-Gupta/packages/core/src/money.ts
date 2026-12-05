/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Money: integer paise only. Bare number kabhi float nahi — accounting books exact rehne chahiye.
 * Indian digit grouping sirf display par lagti hai (lakh/crore), storage par kabhi nahi.
 */

export type Paise = number;
/** Quantity in milli-units: 2.5 kg => 2500. Fractions of a unit teen decimal tak. */
export type Milli = number;

const MAX_SAFE = Number.MAX_SAFE_INTEGER;

export function assertPaise(value: number): Paise {
  if (!Number.isSafeInteger(value)) {
    throw new RangeError(`paise must be a safe integer, got ${value}`);
  }
  return value;
}

export function assertMilli(value: number): Milli {
  if (!Number.isSafeInteger(value)) {
    throw new RangeError(`quantity must be a safe integer (milli-units), got ${value}`);
  }
  return value;
}

/** "1234.56" | 1234.56 => 123456 paise. Do se zyada decimal par reject, silently round nahi. */
export function parseRupees(input: string | number): Paise {
  const text = typeof input === "number" ? input.toFixed(2) : input.trim();
  const match = /^(-)?(\d+)(?:\.(\d{1,2}))?$/.exec(text);
  if (!match) throw new Error(`not a rupee amount: ${String(input)}`);
  const [, sign, whole, frac] = match;
  const paise = Number(whole) * 100 + Number((frac ?? "").padEnd(2, "0") || "0");
  const signed = sign === "-" ? -paise : paise;
  return assertPaise(signed);
}

/** Quantity text => milli units. "2.5" => 2500. */
export function parseQuantity(input: string | number): Milli {
  const text = typeof input === "number" ? String(input) : input.trim();
  const match = /^(-)?(\d+)(?:\.(\d{1,3}))?$/.exec(text);
  if (!match) throw new Error(`not a quantity: ${String(input)}`);
  const [, sign, whole, frac] = match;
  const milli = Number(whole) * 1000 + Number((frac ?? "").padEnd(3, "0") || "0");
  return assertMilli(sign === "-" ? -milli : milli);
}

export function formatQuantity(qty: Milli): string {
  const sign = qty < 0 ? "-" : "";
  const abs = Math.abs(qty);
  const whole = Math.floor(abs / 1000);
  const frac = abs % 1000;
  if (frac === 0) return `${sign}${whole}`;
  return `${sign}${whole}.${String(frac).padStart(3, "0").replace(/0+$/, "")}`;
}

/** paise => "1234.56" (machine form, dot decimal). */
export function toRupeeString(paise: Paise): string {
  assertPaise(paise);
  const sign = paise < 0 ? "-" : "";
  const abs = Math.abs(paise);
  const whole = Math.floor(abs / 100);
  const frac = abs % 100;
  return `${sign}${whole}.${String(frac).padStart(2, "0")}`;
}

/** paise => "1,23,45,678.90" (Indian grouping, last group of 3 then groups of 2). */
export function formatIndian(paise: Paise): string {
  const text = toRupeeString(paise);
  const dot = text.indexOf(".");
  const whole = text.slice(0, dot);
  const frac = text.slice(dot + 1);
  const negative = whole.startsWith("-");
  const digits = negative ? whole.slice(1) : whole;
  let grouped: string;
  if (digits.length <= 3) {
    grouped = digits;
  } else {
    const last3 = digits.slice(-3);
    const rest = digits.slice(0, -3);
    grouped = `${rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",")},${last3}`;
  }
  return `${negative ? "-" : ""}${grouped}.${frac}`;
}

export function sum(values: readonly Paise[]): Paise {
  let total = 0;
  for (const value of values) total += assertPaise(value);
  return assertPaise(total);
}

/** Half-up division on integers, no float involved for the common case. */
export function divRoundHalfUp(numerator: number, denominator: number): number {
  if (denominator <= 0) throw new RangeError("denominator must be positive");
  const sign = numerator < 0 ? -1 : 1;
  const abs = Math.abs(numerator);
  const quotient = Math.floor(abs / denominator);
  const remainder = abs % denominator;
  const rounded = remainder * 2 >= denominator ? quotient + 1 : quotient;
  return sign * rounded;
}

/** Rate in basis points (18% GST = 1800 bp) applied to an amount, half-up. */
export function applyRateBp(amount: Paise, rateBp: number): Paise {
  if (!Number.isSafeInteger(rateBp) || rateBp < 0) {
    throw new RangeError(`rate must be non-negative basis points, got ${rateBp}`);
  }
  return assertPaise(divRoundHalfUp(amount * rateBp, 10_000));
}

/**
 * Split a total across weights without losing or inventing a paisa.
 * Last non-zero weight absorbs the rounding remainder (Tally-style: the total must tie).
 */
export function allocateProportionally(total: Paise, weights: readonly number[]): Paise[] {
  if (weights.length === 0) throw new Error("need at least one weight");
  const weightSum = weights.reduce((a, b) => a + b, 0);
  if (weightSum <= 0) throw new Error("weights must sum above zero");
  const parts = weights.map((w) => divRoundHalfUp(total * w, weightSum));
  const drift = total - parts.reduce((a, b) => a + b, 0);
  if (drift !== 0) {
    const target = parts.findIndex((_, i) => weights[i]! > 0);
    if (target === -1) throw new Error("no non-zero weight to absorb rounding drift");
    parts[target] = assertPaise(parts[target]! + drift);
  }
  return parts;
}

export { MAX_SAFE };
