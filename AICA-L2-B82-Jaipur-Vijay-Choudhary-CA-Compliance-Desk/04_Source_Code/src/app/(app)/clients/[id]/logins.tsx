import { ActionForm, Field } from "@/components/action-form";
import { formatDate, todayInIndia } from "@/lib/dates";
import { createClient } from "@/lib/supabase/server";
import { Reveal } from "./reveal";
import { addLogin, deleteLogin } from "./vault-actions";

export async function Logins({ clientId }: { clientId: string }) {
  const db = await createClient();
  const { data, error } = await db.rpc("vault_list", { p_client_id: clientId });
  if (error) throw new Error(error.message);
  const entries = data as { id: string; label: string; updated_at: string }[];

  return (
    <div className="space-y-4">
      {entries.length === 0 && <p className="card text-slate-600">No logins saved.</p>}
      <ul className="space-y-3">
        {entries.map((entry) => (
          <li key={entry.id} className="card space-y-2">
            <div>
              <p className="font-semibold">{entry.label}</p>
              <p className="text-sm text-slate-500">Saved {formatDate(todayInIndia(new Date(entry.updated_at)))}</p>
            </div>
            <Reveal id={entry.id} />
            <details>
              <summary className="min-h-10 cursor-pointer py-2 text-sm text-red-800">Delete</summary>
              <form action={deleteLogin}>
                <input type="hidden" name="id" value={entry.id} />
                <input type="hidden" name="client_id" value={clientId} />
                <button className="btn btn-secondary w-full">Yes, delete permanently</button>
              </form>
            </details>
          </li>
        ))}
      </ul>

      <details className="card">
        <summary className="min-h-8 cursor-pointer font-semibold">+ Add login</summary>
        <div className="mt-3">
          <ActionForm action={addLogin} submit="Encrypt and save" resetOnSuccess>
            <input type="hidden" name="client_id" value={clientId} />
            <Field label="Portal" name="label" list="portals" autoComplete="off" />
            <datalist id="portals">
              <option value="GST portal" />
              <option value="TRACES" />
              <option value="Income tax e-filing" />
              <option value="API user" />
              <option value="EPFO" />
              <option value="ESIC" />
            </datalist>
            <Field label="Portal username" name="username" autoComplete="off" autoCapitalize="none" spellCheck={false} />
            <Field label="Portal password" name="password" type="password" autoComplete="new-password" />
          </ActionForm>
          <p className="mt-2 text-sm text-slate-600">
            To change a password, add the new entry and delete the old one.
          </p>
        </div>
      </details>
    </div>
  );
}
