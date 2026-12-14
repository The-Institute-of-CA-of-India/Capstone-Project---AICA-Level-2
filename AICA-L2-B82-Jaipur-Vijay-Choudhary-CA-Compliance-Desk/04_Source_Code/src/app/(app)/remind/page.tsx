import type { Metadata } from "next";
import Link from "next/link";
import { Page } from "@/components/page";
import { requireMember } from "@/lib/auth";
import { id } from "@/lib/schemas";
import { AddList } from "./add-list";
import { QueueList } from "./queue-list";
import { SentLog } from "./sent-log";

export const metadata: Metadata = { title: "Remind" };

const TABS = [
  { key: "queue", label: "Queue" },
  { key: "add", label: "Add" },
  { key: "sent", label: "Sent" },
];

export default async function RemindPage({
  searchParams,
}: {
  searchParams: Promise<{ tab?: string; id?: string }>;
}) {
  const profile = await requireMember();
  const params = await searchParams;
  const tab = TABS.find((t) => t.key === params.tab)?.key ?? "queue";
  const only = params.id && id.safeParse(params.id).success ? params.id : undefined;

  return (
    <Page title="Remind">
      <nav aria-label="Reminder sections" className="grid grid-cols-3 gap-2">
        {TABS.map((t) => (
          <Link
            key={t.key}
            href={`/remind?tab=${t.key}`}
            aria-current={t.key === tab ? "page" : undefined}
            className={`btn ${t.key === tab ? "btn-primary" : "btn-secondary"}`}
          >
            {t.label}
          </Link>
        ))}
      </nav>
      {tab === "queue" && <QueueList only={only} />}
      {tab === "add" && <AddList />}
      {tab === "sent" && <SentLog me={profile} />}
    </Page>
  );
}
