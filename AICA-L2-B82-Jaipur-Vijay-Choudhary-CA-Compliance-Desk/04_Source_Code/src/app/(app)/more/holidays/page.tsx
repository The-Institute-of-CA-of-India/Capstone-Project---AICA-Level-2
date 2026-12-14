import type { Metadata } from "next";
import { ActionForm, Field } from "@/components/action-form";
import { Page } from "@/components/page";
import { requireOwner } from "@/lib/auth";
import { loadHolidays } from "@/lib/data";
import { formatDate } from "@/lib/dates";
import { addHoliday, removeHoliday } from "../rules/actions";

export const metadata: Metadata = { title: "Holidays" };

export default async function HolidaysPage() {
  await requireOwner();
  const holidays = await loadHolidays();
  return (
    <Page title="Holidays">
      <p className="text-slate-600">Shown next to due dates. Due dates are not moved.</p>
      <ActionForm action={addHoliday} submit="Add holiday" resetOnSuccess>
        <Field label="Date" name="holiday_date" type="date" />
        <Field label="Name" name="name" />
      </ActionForm>
      <ul className="space-y-2">
        {[...holidays].map(([date, name]) => (
          <li key={date} className="card flex items-center justify-between gap-2">
            <span>
              <span className="block font-semibold">{formatDate(date)}</span>
              <span className="text-sm text-slate-600">{name}</span>
            </span>
            <form action={removeHoliday}>
              <input type="hidden" name="holiday_date" value={date} />
              <button className="btn btn-secondary">Remove</button>
            </form>
          </li>
        ))}
      </ul>
    </Page>
  );
}
