import { ActionForm, Field } from "@/components/action-form";
import { formatDate, todayInIndia } from "@/lib/dates";
import { createClient } from "@/lib/supabase/server";
import { addNote, deleteNote } from "../actions";

export async function Notes({ clientId, isOwner }: { clientId: string; isOwner: boolean }) {
  const db = await createClient();
  const { data, error } = await db
    .from("client_notes")
    .select("id, body, link, created_at")
    .eq("client_id", clientId)
    .order("created_at", { ascending: false });
  if (error) throw new Error(error.message);

  return (
    <div className="space-y-4">
      <ActionForm action={addNote} submit="Add note" resetOnSuccess>
        <input type="hidden" name="client_id" value={clientId} />
        <label className="block">
          <span className="mb-1 block text-sm font-medium text-slate-700">Note (no passwords here)</span>
          <textarea name="body" required rows={3} maxLength={2000} className="field py-2" />
        </label>
        <Field label="Document link (optional)" name="link" type="url" required={false} />
      </ActionForm>
      <ul className="space-y-2">
        {data.map((note) => (
          <li key={note.id} className="card">
            <p className="break-words whitespace-pre-wrap">{note.body}</p>
            {note.link && (
              <a href={note.link} target="_blank" rel="noreferrer" className="block py-2 break-all text-teal-800 underline">
                {note.link}
              </a>
            )}
            <p className="text-sm text-slate-500">{formatDate(todayInIndia(new Date(note.created_at)))}</p>
            {isOwner && (
              <form action={deleteNote} className="mt-2">
                <input type="hidden" name="id" value={note.id} />
                <button className="btn btn-secondary">Delete note</button>
              </form>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
