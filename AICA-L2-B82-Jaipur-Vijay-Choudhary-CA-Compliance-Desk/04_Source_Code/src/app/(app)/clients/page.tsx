import type { Metadata } from "next";
import Link from "next/link";
import { Page } from "@/components/page";
import { requireMember } from "@/lib/auth";
import { loadClients, loadRules } from "@/lib/data";

export const metadata: Metadata = { title: "Clients" };

export default async function ClientsPage({
  searchParams,
}: {
  searchParams: Promise<{ q?: string; inactive?: string }>;
}) {
  await requireMember();
  const { q = "", inactive } = await searchParams;
  const [clients, { types }] = await Promise.all([loadClients(), loadRules()]);
  const typeName = new Map(types.map((t) => [t.id, t.name]));
  const needle = q.trim().toLowerCase();

  const shown = clients.filter(
    (c) =>
      c.active !== Boolean(inactive) &&
      [c.firm_name, c.proprietor_name, c.mobile, c.gstin, c.pan].some((v) => v?.toLowerCase().includes(needle)),
  );

  return (
    <Page title="Clients">
      <Link href="/clients/new" className="btn btn-primary w-full">
        Add client
      </Link>
      <form className="flex gap-2" role="search">
        <input
          type="search"
          name="q"
          defaultValue={q}
          aria-label="Search clients"
          placeholder="Name, mobile, GSTIN, PAN"
          className="field"
        />
        {inactive && <input type="hidden" name="inactive" value="1" />}
        <button className="btn btn-secondary">Search</button>
      </form>
      <p className="text-sm text-slate-600">
        {shown.length} {inactive ? "inactive" : "active"} client(s) ·{" "}
        <Link href={inactive ? "/clients" : "/clients?inactive=1"} className="inline-block py-2 underline">
          Show {inactive ? "active" : "inactive"}
        </Link>
      </p>
      <ul className="space-y-2">
        {shown.map((c) => (
          <li key={c.id}>
            <Link href={`/clients/${c.id}`} className="card block active:bg-slate-100">
              <span className="block font-semibold">{c.firm_name}</span>
              <span className="block text-sm text-slate-600">
                {[c.proprietor_name, c.type_id ? typeName.get(c.type_id) : "No type"].filter(Boolean).join(" · ")}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Page>
  );
}
