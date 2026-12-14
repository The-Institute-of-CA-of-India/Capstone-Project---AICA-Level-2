import type { Filing } from "../data";
import { formatMoney } from "../ledger";
import type { OutboundMessage } from "./channel";
import { complianceValues, fillTemplate } from "./templates";

export type Template = { key: string; body: string };
export type Composed = OutboundMessage | { problem: string };

function build(
  phone: string,
  template: Template | undefined,
  values: Record<string, string>,
): Composed {
  if (!template) return { problem: "No message template found" };
  try {
    return { phone, text: fillTemplate(template.body, values), templateKey: template.key, values };
  } catch (error) {
    return { problem: error instanceof Error ? error.message : "Template error" };
  }
}

/** The message for a filing, as it would be sent right now. */
export function composeReminder(filing: Filing, templates: readonly Template[]): Composed {
  const { clients: client, compliance_types: compliance } = filing;
  if (!client.mobile) return { problem: "This client has no mobile number" };
  const template =
    templates.find((t) => t.key === compliance.code) ?? templates.find((t) => t.key === "default");
  return build(
    client.mobile,
    template,
    complianceValues({
      firm_name: client.firm_name,
      proprietor_name: client.proprietor_name,
      compliance: compliance.name,
      frequency: compliance.frequency,
      period_start: filing.period_start,
      due_date: filing.due_date,
    }),
  );
}

export function composePayment(
  client: { firm_name: string; proprietor_name: string; mobile: string | null },
  netDue: number,
  templates: readonly Template[],
): Composed {
  if (!client.mobile) return { problem: "This client has no mobile number" };
  if (!(netDue > 0)) return { problem: "Nothing is outstanding for this client" };
  return build(
    client.mobile,
    templates.find((t) => t.key === "payment"),
    {
      name: client.proprietor_name.trim() || client.firm_name,
      firm: client.firm_name,
      amount: formatMoney(netDue),
    },
  );
}
