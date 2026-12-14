import type { Metadata } from "next";
import Link from "next/link";
import { Page } from "@/components/page";
import { requireMember } from "@/lib/auth";
import { signOut } from "../../(auth)/actions";

export const metadata: Metadata = { title: "More" };

export default async function MorePage() {
  const profile = await requireMember();
  return (
    <Page title="More">
      <div className="card">
        <p className="font-semibold">{profile.full_name || profile.email}</p>
        <p className="text-sm break-all text-slate-600">{profile.email}</p>
        <p className="text-sm text-slate-600">{profile.role === "owner" ? "Owner" : "Staff"}</p>
      </div>
      {profile.role === "owner" &&
        [
          ["/more/rules", "Rules and client types"],
          ["/more/extensions", "Deadline extensions"],
          ["/more/holidays", "Holidays"],
          ["/more/templates", "Message templates"],
          ["/more/staff", "Manage staff"],
          ["/more/audit", "Audit log"],
        ].map(([href, label]) => (
          <Link key={href} href={href} className="btn btn-secondary w-full">
            {label}
          </Link>
        ))}
      <Link href="/set-password" className="btn btn-secondary w-full">
        Change password
      </Link>
      <form action={signOut}>
        <button className="btn btn-secondary w-full">Sign out</button>
      </form>
    </Page>
  );
}
