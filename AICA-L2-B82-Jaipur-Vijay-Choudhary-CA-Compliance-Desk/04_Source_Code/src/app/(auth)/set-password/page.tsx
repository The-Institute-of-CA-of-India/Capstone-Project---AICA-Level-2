import type { Metadata } from "next";
import { ActionForm, Field } from "@/components/action-form";
import { setPassword } from "../actions";

export const metadata: Metadata = { title: "Choose a password" };

export default function SetPasswordPage() {
  return (
    <ActionForm action={setPassword} submit="Save password">
      <Field label="New password" name="password" type="password" autoComplete="new-password" minLength={10} />
      <Field label="Repeat password" name="confirm" type="password" autoComplete="new-password" />
    </ActionForm>
  );
}
