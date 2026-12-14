import type { Metadata } from "next";
import { signOut } from "../actions";

export const metadata: Metadata = { title: "No access" };

export default function NoAccessPage() {
  return (
    <>
      <p>This account does not have access. Ask the owner to activate it.</p>
      <form action={signOut}>
        <button className="btn btn-secondary w-full">Sign out</button>
      </form>
    </>
  );
}
