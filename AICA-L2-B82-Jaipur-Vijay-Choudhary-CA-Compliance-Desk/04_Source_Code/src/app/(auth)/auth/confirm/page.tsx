import type { Metadata } from "next";
import { ActionForm } from "@/components/action-form";
import { confirmLink } from "../../actions";

export const metadata: Metadata = { title: "Continue" };

export default async function ConfirmPage({
  searchParams,
}: {
  searchParams: Promise<{ token_hash?: string; type?: string }>;
}) {
  const { token_hash = "", type = "" } = await searchParams;
  return (
    <>
      <p>Continue to choose your password.</p>
      <ActionForm action={confirmLink} submit="Continue">
        <input type="hidden" name="token_hash" value={token_hash} />
        <input type="hidden" name="type" value={type} />
      </ActionForm>
    </>
  );
}
