import type { Metadata } from "next";
import Link from "next/link";
import { ActionForm, Field } from "@/components/action-form";
import { requestReset } from "../actions";

export const metadata: Metadata = { title: "Reset password" };

export default function ForgotPasswordPage() {
  return (
    <>
      <ActionForm action={requestReset} submit="Send reset link">
        <Field label="Email" name="email" type="email" autoComplete="username" />
      </ActionForm>
      <Link href="/login" className="py-2 text-center text-teal-800 underline">
        Back to sign in
      </Link>
    </>
  );
}
