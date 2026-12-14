import type { Metadata } from "next";
import { ActionForm, Check } from "@/components/action-form";
import { Page } from "@/components/page";
import { requireMember } from "@/lib/auth";
import { loadRules } from "@/lib/data";
import { deleteClient } from "../../actions";
import { ClientForm } from "../../client-form";
import { loadClient } from "../load";

export const metadata: Metadata = { title: "Edit client" };

export default async function EditClientPage({ params }: { params: Promise<{ id: string }> }) {
  const profile = await requireMember();
  const [client, { types }] = await Promise.all([loadClient((await params).id), loadRules()]);
  return (
    <Page title="Edit client">
      <ClientForm client={client} types={types} />
      {profile.role === "owner" && (
        <details>
          <summary className="min-h-12 cursor-pointer py-3 text-red-800">Delete this client</summary>
          <ActionForm action={deleteClient} submit="Delete permanently">
            <input type="hidden" name="id" value={client.id} />
            <Check label="Delete this client and all their filings. This cannot be undone." name="confirm" />
          </ActionForm>
        </details>
      )}
    </Page>
  );
}
