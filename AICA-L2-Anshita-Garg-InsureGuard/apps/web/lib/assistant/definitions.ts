/**
 * Tool definitions sent to Claude, the zod schema that checks each call's input
 * before it runs, and the dispatcher. Server-side only (imported by the route).
 */

import "server-only";

import type Anthropic from "@anthropic-ai/sdk";
import { z } from "zod";

import {
  analysePolicyGap,
  CLAIM_SORTS,
  CLAIM_STATUS_FILTERS,
  claimsSummary,
  comparePremiumRates,
  getClaimStatus,
  getExpiringPolicies,
  listClaims,
  MAX_EXPIRY_DAYS,
  MAX_LIST,
  MAX_TREND_YEARS,
  premiumTrend,
  type TableSource,
} from "./tools";

type ToolSpec = {
  definition: Anthropic.Beta.BetaTool;
  input: z.ZodType;
  run: (src: TableSource, input: never, asOf: string) => Promise<unknown>;
};

const fy = z.string().min(7).max(12);

function tool(name: string, description: string, properties: Record<string, unknown>, required: string[]): Anthropic.Beta.BetaTool {
  return {
    name,
    description,
    input_schema: { type: "object", properties, required, additionalProperties: false },
    // Inputs stream as they are generated; each one is checked with zod before it runs.
    eager_input_streaming: true,
  };
}

export const TOOLS: Record<string, ToolSpec> = {
  get_expiring_policies: {
    definition: tool(
      "get_expiring_policies",
      "Active policies whose period ends within the next `days` days of the as-at date, soonest first: days left, RAG (red <=30, amber <=60, yellow <=90, green), lead insurer, broker, latest premium in crore and renewal checklist progress.",
      { days: { type: "integer", minimum: 1, maximum: MAX_EXPIRY_DAYS, description: "Look-ahead window in days, 1 to 730." } },
      ["days"],
    ),
    input: z.object({ days: z.number().int().min(1).max(MAX_EXPIRY_DAYS) }).strict(),
    run: (src, input: { days: number }, asOf) => getExpiringPolicies(src, input, asOf),
  },
  get_claim_status: {
    definition: tool(
      "get_claim_status",
      "Status and figures of one claim by claim number: dates, days to intimate (delayed if over 7), cause, surveyor, reserve, paid, outstanding and incurred in crore, last payment. For a draft claim: estimated loss and days to the insurer notification deadline. Returns found=false with similar numbers if it does not exist.",
      { claim_no: { type: "string", description: "Claim number, e.g. CLM/2025-26/OFF/006." } },
      ["claim_no"],
    ),
    input: z.object({ claim_no: z.string().min(1).max(60) }).strict(),
    run: (src, input: { claim_no: string }, asOf) => getClaimStatus(src, input, asOf),
  },
  premium_trend: {
    definition: tool(
      "premium_trend",
      "Premium by financial year for ONE policy class: premium, sum insured, rate on sum insured, deductible, year-on-year change and CAGR. Returns found=false with the list of classes if the class is unknown.",
      {
        policy_class: { type: "string", description: "Class name (e.g. 'Marine Cargo') or code (e.g. 'MC')." },
        years: { type: "integer", minimum: 1, maximum: MAX_TREND_YEARS, description: "Most recent financial years, 1 to 10." },
      },
      ["policy_class", "years"],
    ),
    input: z.object({ policy_class: z.string().min(1).max(60), years: z.number().int().min(1).max(MAX_TREND_YEARS) }).strict(),
    run: (src, input: { policy_class: string; years: number }) => premiumTrend(src, input),
  },
  claims_summary: {
    definition: tool(
      "claims_summary",
      "Claims with a date of loss in a financial-year range: totals (count, open, paid, outstanding, incurred, delayed intimations, loss ratio, largest loss), by FY with loss ratio where premium exists, by class and by status. Drafts are reported separately.",
      {
        from_fy: { type: "string", description: "First FY of loss, e.g. FY2021-22." },
        to_fy: { type: "string", description: "Last FY of loss, e.g. FY2025-26." },
      },
      ["from_fy", "to_fy"],
    ),
    input: z.object({ from_fy: fy, to_fy: fy }).strict(),
    run: (src, input: { from_fy: string; to_fy: string }, asOf) => claimsSummary(src, input, asOf),
  },
  analyse_policy_gap: {
    definition: tool(
      "analyse_policy_gap",
      "Reads the latest AI analysis of a policy's wording and lists gaps against the register, most serious first (unverified analysis, quotes not found, sum insured/deductible/period mismatches, missing or short notification period), each with source clause and page. Also lists sub-limits and exclusions.",
      { policy_id: { type: "string", description: "Policy UUID or policy number, e.g. IG/OFF/2025-26/0001." } },
      ["policy_id"],
    ),
    input: z.object({ policy_id: z.string().min(1).max(60) }).strict(),
    run: (src, input: { policy_id: string }, asOf) => analysePolicyGap(src, input, asOf),
  },
  list_claims: {
    definition: tool(
      "list_claims",
      "Lists individual claims with filters and sorting, e.g. the largest open claims (status=open, sort_by=incurred) or claims intimated late (delayed_only=true, sort_by=days_to_intimate). Delayed = intimated more than 7 days after the loss. Drafts are excluded. Returns at most `limit` rows plus the total matching.",
      {
        status: { type: "string", enum: [...CLAIM_STATUS_FILTERS], description: "open = intimated, under survey or open. Default all." },
        delayed_only: { type: "boolean", description: "Only claims intimated more than 7 days after the loss." },
        sort_by: { type: "string", enum: [...CLAIM_SORTS], description: "Default incurred (largest first)." },
        from_fy: { type: "string", description: "Optional first FY of loss, e.g. FY2021-22." },
        to_fy: { type: "string", description: "Optional last FY of loss." },
        policy_class: { type: "string", description: "Optional class name or code." },
        limit: { type: "integer", minimum: 1, maximum: MAX_LIST, description: "Rows to return, 1 to 25. Default 10." },
      },
      [],
    ),
    input: z
      .object({
        status: z.enum(CLAIM_STATUS_FILTERS).optional(),
        delayed_only: z.boolean().optional(),
        sort_by: z.enum(CLAIM_SORTS).optional(),
        from_fy: fy.optional(),
        to_fy: fy.optional(),
        policy_class: z.string().min(1).max(60).optional(),
        limit: z.number().int().min(1).max(MAX_LIST).optional(),
      })
      .strict(),
    run: (src, input: Parameters<typeof listClaims>[1], asOf) => listClaims(src, input, asOf),
  },
  compare_premium_rates: {
    definition: tool(
      "compare_premium_rates",
      "Compares every policy class at once: rate on sum insured (premium ÷ sum insured) in the latest FY against `years` years earlier, with the rate, premium and sum insured change in percent, highest rate increase first. Use it for questions across classes; use premium_trend for one class year by year.",
      { years: { type: "integer", minimum: 1, maximum: MAX_TREND_YEARS, description: "How many years back to compare, e.g. 3." } },
      ["years"],
    ),
    input: z.object({ years: z.number().int().min(1).max(MAX_TREND_YEARS) }).strict(),
    run: (src, input: { years: number }) => comparePremiumRates(src, input),
  },
};

export const TOOL_DEFINITIONS: Anthropic.Beta.BetaTool[] = Object.values(TOOLS).map((t) => t.definition);
