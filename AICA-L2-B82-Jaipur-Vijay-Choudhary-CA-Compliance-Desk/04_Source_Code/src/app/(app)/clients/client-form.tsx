import { ActionForm, Check, Field, Select } from "@/components/action-form";
import type { Client, ClientType } from "@/lib/data";
import { startOfMonth, todayInIndia } from "@/lib/dates";
import { saveClient } from "./actions";

export function ClientForm({ client, types }: { client?: Client; types: ClientType[] }) {
  return (
    <ActionForm action={saveClient} submit="Save client">
      {client && <input type="hidden" name="id" value={client.id} />}
      <Field label="Firm name" name="firm_name" defaultValue={client?.firm_name} />
      <Field label="Proprietor" name="proprietor_name" defaultValue={client?.proprietor_name} required={false} />
      <Select label="Client type" name="type_id" defaultValue={client?.type_id ?? ""}>
        <option value="">No type</option>
        {types.map((t) => (
          <option key={t.id} value={t.id}>
            {t.name}
          </option>
        ))}
      </Select>
      <Field label="WhatsApp number" name="mobile" type="tel" inputMode="tel" defaultValue={client?.mobile ?? ""} required={false} />
      <Field label="Email" name="email" type="email" defaultValue={client?.email ?? ""} required={false} />
      <Field label="GSTIN" name="gstin" autoCapitalize="characters" defaultValue={client?.gstin ?? ""} required={false} />
      <Field label="PAN" name="pan" autoCapitalize="characters" defaultValue={client?.pan ?? ""} required={false} />
      <Field label="GST scheme" name="gst_scheme" list="gst-schemes" defaultValue={client?.gst_scheme ?? ""} required={false} />
      <datalist id="gst-schemes">
        <option value="Regular" />
        <option value="QRMP" />
        <option value="Composition" />
      </datalist>
      <Field label="Enrol month" name="enrol_month" type="month" defaultValue={client?.enrol_month?.slice(0, 7) ?? ""} required={false} />
      <Field
        label="Track due dates from"
        name="track_from"
        type="date"
        defaultValue={client?.track_from ?? startOfMonth(todayInIndia())}
      />
      <Check label="Active" name="active" defaultChecked={client?.active ?? true} />
    </ActionForm>
  );
}
