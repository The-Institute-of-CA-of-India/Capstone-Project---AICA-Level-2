import { formatDate, type IsoDate } from "../dates";
import { type Frequency, periodLabel } from "../due-dates";

export type TemplateKind = "compliance" | "payment";

export const PLACEHOLDERS: Record<TemplateKind, readonly string[]> = {
  compliance: ["name", "firm", "compliance", "period", "due_date"],
  payment: ["name", "firm", "amount"],
};

const PLACEHOLDER = /\{([^{}]*)\}/g;

/** Placeholders in the text that would not be filled, e.g. a typing mistake. */
export function unknownPlaceholders(body: string, kind: TemplateKind): string[] {
  const found = [...body.matchAll(PLACEHOLDER)].map((m) => m[1]);
  return [...new Set(found.filter((name) => !PLACEHOLDERS[kind].includes(name)))];
}

/** Throws rather than let a "{...}" reach a client. */
export function fillTemplate(body: string, values: Record<string, string>): string {
  return body.replace(PLACEHOLDER, (_, name: string) => {
    if (!Object.hasOwn(values, name)) throw new Error(`No value for {${name}} in the template`);
    return values[name];
  });
}

export function complianceValues(input: {
  firm_name: string;
  proprietor_name: string;
  compliance: string;
  frequency: Frequency;
  period_start: IsoDate;
  due_date: IsoDate;
}): Record<string, string> {
  return {
    name: input.proprietor_name.trim() || input.firm_name,
    firm: input.firm_name,
    compliance: input.compliance,
    period: periodLabel(input.period_start, input.frequency),
    due_date: formatDate(input.due_date),
  };
}
