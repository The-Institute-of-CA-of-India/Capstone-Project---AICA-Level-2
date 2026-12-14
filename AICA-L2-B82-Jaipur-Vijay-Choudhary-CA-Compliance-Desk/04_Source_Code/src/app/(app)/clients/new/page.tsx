import type { Metadata } from "next";
import { Page } from "@/components/page";
import { requireMember } from "@/lib/auth";
import { loadRules } from "@/lib/data";
import { ClientForm } from "../client-form";

export const metadata: Metadata = { title: "Add client" };

export default async function NewClientPage() {
  await requireMember();
  const { types } = await loadRules();
  return (
    <Page title="Add client">
      <ClientForm types={types} />
    </Page>
  );
}
