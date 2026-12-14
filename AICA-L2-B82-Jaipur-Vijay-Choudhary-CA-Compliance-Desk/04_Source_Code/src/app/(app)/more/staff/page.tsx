import type { Metadata } from "next";
import { ActionForm, Field } from "@/components/action-form";
import { Page } from "@/components/page";
import { type Profile, requireOwner } from "@/lib/auth";
import { createClient } from "@/lib/supabase/server";
import { inviteStaff, setStaffActive } from "./actions";

export const metadata: Metadata = { title: "Staff" };

export default async function StaffPage() {
  await requireOwner();
  const supabase = await createClient();
  const { data, error } = await supabase
    .from("profiles")
    .select("id, full_name, email, role, active")
    .order("full_name");
  if (error) throw new Error(error.message);

  return (
    <Page title="Staff">
      <ul className="space-y-2">
        {(data as Profile[]).map((person) => (
          <li key={person.id} className="card flex items-center justify-between gap-3">
            <div className="min-w-0">
              <p className="font-semibold">{person.full_name || person.email}</p>
              <p className="truncate text-sm text-slate-600">{person.email}</p>
              <p className="text-sm text-slate-600">
                {person.role === "owner" ? "Owner" : "Staff"} · {person.active ? "Active" : "No access"}
              </p>
            </div>
            {person.role === "staff" && (
              <form action={setStaffActive}>
                <input type="hidden" name="id" value={person.id} />
                <input type="hidden" name="active" value={String(!person.active)} />
                <button className="btn btn-secondary">{person.active ? "Remove access" : "Restore"}</button>
              </form>
            )}
          </li>
        ))}
      </ul>
      <section className="card">
        <h2 className="mb-3 text-lg font-semibold">Invite staff</h2>
        <ActionForm action={inviteStaff} submit="Send invitation">
          <Field label="Name" name="full_name" autoComplete="off" />
          <Field label="Email" name="email" type="email" autoComplete="off" />
        </ActionForm>
      </section>
    </Page>
  );
}
