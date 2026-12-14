import { z } from "zod";
import { todayInIndia } from "./dates";
import { normalisePhone } from "./phone";

const text = (max: number) => z.string().trim().max(max);
const required = (label: string, max = 120) => text(max).min(1, `Enter ${label}`);
/** Empty form fields become null. */
const optional = <T extends z.ZodType>(schema: T) =>
  z.preprocess((v) => (typeof v === "string" && v.trim() === "" ? null : (v ?? null)), schema.nullable());

const date = z.iso.date("Enter a valid date");
const month = z.string().regex(/^\d{4}-(0[1-9]|1[0-2])$/, "Pick a month");
const day = z.coerce.number().int().min(1, "Day must be 1 to 31").max(31, "Day must be 1 to 31");
const monthNumber = z.coerce.number().int().min(1).max(12);
const offset = z.coerce.number().int().min(0).max(12);
const checkbox = z.preprocess((v) => v === "on", z.boolean());
export const id = z.uuid();

export const clientSchema = z.object({
  firm_name: required("the firm name"),
  proprietor_name: text(120),
  type_id: optional(id),
  mobile: optional(
    z.string().transform((value, ctx) => {
      const phone = normalisePhone(value);
      if (phone) return phone;
      ctx.addIssue({ code: "custom", message: "Enter one 10-digit mobile number" });
      return z.NEVER;
    }),
  ),
  email: optional(z.string().trim().pipe(z.email("Enter a valid email address"))),
  gstin: optional(
    z.string().trim().toUpperCase().regex(/^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]{3}$/, "GSTIN should be 15 characters, like 08AAAAA0000A1Z5"),
  ),
  pan: optional(z.string().trim().toUpperCase().regex(/^[A-Z]{5}\d{4}[A-Z]$/, "PAN should look like AAAAA0000A")),
  gst_scheme: optional(text(40)),
  active: checkbox,
  enrol_month: optional(month.transform((m) => `${m}-01`)),
  track_from: date,
});

export const markFiledSchema = z.object({
  id,
  return_to: z.string().regex(/^\/(today|clients\/[0-9a-f-]{36})$/),
  filed_on: optional(date.refine((d) => d <= todayInIndia(), "Filed date cannot be in the future")),
  ack_no: optional(text(60)),
});

export const noteSchema = z.object({
  client_id: id,
  body: required("a note", 2000),
  link: optional(z.url({ protocol: /^https?$/, error: "Link must start with http:// or https://" })),
});

export const frequency = z.enum(["monthly", "quarterly", "annual", "per_client"]);

export const complianceSchema = z
  .object({
    id: optional(id),
    name: required("a name", 60),
    frequency,
    due_day: optional(day),
    due_month_offset: offset,
    active: checkbox,
    auto_remind: checkbox,
  })
  .refine((v) => v.frequency === "per_client" || v.due_day !== null, "Enter the due day");

export const exceptionSchema = z.object({
  compliance_id: id,
  period_month: monthNumber,
  due_day: day,
  due_month_offset: offset,
});

export const clientRuleSchema = z.object({
  mode: z.enum(["inherit", "add", "remove"]),
  due_day: optional(day),
  due_month: optional(monthNumber),
});

export const overrideSchema = z.object({
  compliance_id: id,
  period: month,
  due_date: date,
  reason: required("the reason", 200),
});

const amount = z.coerce
  .number("Enter an amount")
  .multipleOf(0.01, "Use at most 2 decimal places")
  .max(1_000_000_000, "Amount is too large");
const positiveAmount = amount.positive("Amount must be more than zero");
const pastDate = date.refine((d) => d <= todayInIndia(), "Date cannot be in the future");

export const billSchema = z.object({
  client_id: id,
  bill_date: pastDate,
  amount: positiveAmount,
  description: optional(text(120)),
});

export const receiptSchema = z.object({
  client_id: id,
  received_on: pastDate,
  amount: positiveAmount,
  mode: optional(text(30)),
  reference: optional(text(60)),
});

export const openingSchema = z.object({
  client_id: id,
  bill_date: pastDate,
  amount: amount.min(-1_000_000_000),
});

export const billingSchema = z.object({
  client_id: id,
  monthly_fee: amount.min(0, "Fee cannot be negative"),
  bill_day: day,
});

export const loginEntrySchema = z.object({
  client_id: id,
  label: required("the portal name", 60),
  username: required("the username", 200),
  // Not trimmed: spaces can be part of a password.
  password: z.string().min(1, "Enter the password").max(200),
});

export const holidaySchema = z.object({ holiday_date: date, name: required("a name", 80) });
