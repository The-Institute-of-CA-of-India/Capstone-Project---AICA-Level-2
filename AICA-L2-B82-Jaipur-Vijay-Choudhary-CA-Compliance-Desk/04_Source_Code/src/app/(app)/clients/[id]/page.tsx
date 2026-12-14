import type { Metadata } from "next";
import Link from "next/link";
import { requireMember } from "@/lib/auth";
import { formatDate } from "@/lib/dates";
import { Compliances } from "./compliances";
import { loadClient } from "./load";
import { Logins } from "./logins";
import { Notes } from "./notes";
import { Payments } from "./payments";

export const metadata: Metadata = { title: "Client" };

const TABS = [
  { key: "compliances", label: "Compliances" },
  { key: "payments", label: "Payments", ownerOnly: true },
  { key: "logins", label: "Logins", ownerOnly: true },
  { key: "notes", label: "Notes" },
];

export default async function ClientPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ tab?: string; filed?: string; all?: string }>;
}) {
  const profile = await requireMember();
  const client = await loadClient((await params).id);
  const query = await searchParams;
  const tabs = TABS.filter((t) => profile.role === "owner" || !t.ownerOnly);
  const tab = tabs.find((t) => t.key === query.tab)?.key ?? "compliances";

  const details = [
    ["Proprietor", client.proprietor_name],
    ["Mobile", client.mobile && `+${client.mobile}`],
    ["Email", client.email],
    ["GSTIN", client.gstin],
    ["PAN", client.pan],
    ["GST scheme", client.gst_scheme],
    ["Tracking from", formatDate(client.track_from)],
  ].filter(([, value]) => value);

  return (
    <div className="space-y-4">
      <header>
        <h1 className="text-2xl font-bold">{client.firm_name}</h1>
        {!client.active && <p className="font-medium text-orange-800">Inactive client</p>}
        <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 text-sm">
          {details.map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-slate-500">{label}</dt>
              <dd className="break-all">{value}</dd>
            </div>
          ))}
        </dl>
      </header>
      <Link href={`/clients/${client.id}/edit`} className="btn btn-secondary w-full">
        Edit client
      </Link>
      <nav aria-label="Client sections" className="flex border-b border-slate-300">
        {tabs.map((t) => (
          <Link
            key={t.key}
            href={`/clients/${client.id}?tab=${t.key}`}
            aria-current={t.key === tab ? "page" : undefined}
            className={`flex min-h-12 flex-1 items-center justify-center text-sm ${
              t.key === tab ? "border-b-4 border-teal-700 font-bold text-teal-800" : "text-slate-600"
            }`}
          >
            {t.label}
          </Link>
        ))}
      </nav>

      {tab === "compliances" && (
        <Compliances client={client} isOwner={profile.role === "owner"} filed={query.filed} all={Boolean(query.all)} />
      )}
      {tab === "notes" && <Notes clientId={client.id} isOwner={profile.role === "owner"} />}
      {tab === "payments" && <Payments client={client} />}
      {tab === "logins" && <Logins clientId={client.id} />}
    </div>
  );
}
