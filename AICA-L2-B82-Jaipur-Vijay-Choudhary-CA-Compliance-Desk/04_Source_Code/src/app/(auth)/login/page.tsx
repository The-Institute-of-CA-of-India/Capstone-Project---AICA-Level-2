import type { Metadata } from "next";
import Link from "next/link";
import { ActionForm, Field } from "@/components/action-form";
import { signIn } from "../actions";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <>
      <ActionForm action={signIn} submit="Sign in">
        <Field label="Email" name="email" type="email" autoComplete="username" />
        <Field label="Password" name="password" type="password" autoComplete="current-password" />
      </ActionForm>
      <Link href="/forgot-password" className="py-2 text-center text-teal-800 underline">
        Forgot password?
      </Link>
    </>
  );
}
