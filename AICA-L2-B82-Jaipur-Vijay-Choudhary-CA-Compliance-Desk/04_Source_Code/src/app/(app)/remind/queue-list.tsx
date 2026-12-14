import Link from "next/link";
import { activeChannel } from "@/lib/messaging/channel";
import { composeQueued, type QueuedRow } from "@/lib/messaging/compose-queued";
import { createClient } from "@/lib/supabase/server";
import { removeReminder } from "./actions";
import { SendButton } from "./send-button";

const PAGE_SIZE = 40;

export async function QueueList({ only }: { only?: string }) {
  const db = await createClient();
  let query = db
    .from("reminders")
    .select("id, kind, client_id, filing_id", { count: "exact" })
    .eq("status", "queued");
  if (only) query = query.eq("id", only);
  const queued = await query.order("queued_at").order("id").limit(PAGE_SIZE);
  if (queued.error) throw new Error(queued.error.message);
  if (!queued.data.length) {
    return <p className="card text-slate-600">{only ? "That reminder has been dealt with." : "The queue is empty."}</p>;
  }

  const items = await composeQueued(db, queued.data as QueuedRow[]);
  const total = queued.count ?? queued.data.length;

  return (
    <>
      <p className="text-sm text-slate-600">
        {only ? (
          <Link href="/remind" className="inline-block py-2 underline">
            Show the whole queue
          </Link>
        ) : (
          `${total} waiting${total > PAGE_SIZE ? `, showing the first ${PAGE_SIZE}` : ""}`
        )}
      </p>
      <ul className="space-y-3">
        {items.map(({ id, title, detail, message }) => (
          <li key={id} className="card space-y-3">
            <div>
              <p className="text-lg font-bold">{title}</p>
              <p className="text-sm text-slate-600">{detail}</p>
            </div>
            {"problem" in message ? (
              <p role="alert" className="rounded-lg border border-orange-400 bg-orange-50 p-3 text-orange-900">
                {message.problem}
              </p>
            ) : (
              <>
                <p className="rounded-lg bg-green-50 p-3 text-sm break-words whitespace-pre-wrap">{message.text}</p>
                <p className="text-sm text-slate-600">To +{message.phone}</p>
                <SendButton id={id} text={message.text} href={activeChannel.link?.(message) ?? null} />
              </>
            )}
            <form action={removeReminder}>
              <input type="hidden" name="id" value={id} />
              <button className="btn btn-secondary w-full">Remove from queue</button>
            </form>
          </li>
        ))}
      </ul>
    </>
  );
}
