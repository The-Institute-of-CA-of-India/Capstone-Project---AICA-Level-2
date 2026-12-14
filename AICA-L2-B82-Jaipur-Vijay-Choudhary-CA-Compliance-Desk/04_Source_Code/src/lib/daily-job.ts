import "server-only";
import { addDays, formatDate, todayInIndia } from "./dates";
import { queueReminders } from "./messaging/queue";
import { queuePaymentReminders } from "./messaging/queue-payments";
import { createAdminClient } from "./supabase/admin";
import { syncFilings } from "./sync-filings";

/** Safe to run more than once a day. */
export async function runDailyJob() {
  const db = createAdminClient();
  const today = todayInIndia();

  const record = async (status: "ok" | "failed", summary: object) => {
    const { error } = await db
      .from("job_runs")
      .upsert({ run_date: today, status, summary, ran_at: new Date().toISOString() });
    if (error) throw new Error(error.message);
  };

  try {
    const filings = await syncFilings();
    const reminders = await queueReminders(db, { today });
    const payments = await queuePaymentReminders(db, today, { automatic: true });

    const pending = () =>
      db
        .from("filings")
        .select("id, clients!inner(active)", { count: "exact", head: true })
        .eq("status", "pending")
        .eq("clients.active", true);
    const [overdue, dueToday, soon] = await Promise.all([
      pending().lt("due_date", today),
      pending().eq("due_date", today),
      pending().gt("due_date", today).lte("due_date", addDays(today, 2)),
    ]);
    const counts = { overdue: overdue.count ?? 0, dueToday: dueToday.count ?? 0, dueSoon: soon.count ?? 0 };

    const summary = { filings, reminders, payments, counts };
    const email = await emailSummary(today, counts, reminders.added + payments.added);
    await record("ok", { ...summary, email });
    return { date: today, ...summary, email };
  } catch (error) {
    await record("failed", { error: error instanceof Error ? error.message : String(error) });
    throw error;
  }
}

/** Optional. Sends counts only, so no client details leave the app. */
async function emailSummary(
  today: string,
  counts: { overdue: number; dueToday: number; dueSoon: number },
  queued: number,
): Promise<"sent" | "not configured" | "failed"> {
  const { RESEND_API_KEY, SUMMARY_EMAIL_TO, SUMMARY_EMAIL_FROM } = process.env;
  if (!RESEND_API_KEY || !SUMMARY_EMAIL_TO || !SUMMARY_EMAIL_FROM) return "not configured";
  try {
    const response = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: { Authorization: `Bearer ${RESEND_API_KEY}`, "Content-Type": "application/json" },
      body: JSON.stringify({
        from: SUMMARY_EMAIL_FROM,
        to: SUMMARY_EMAIL_TO,
        subject: `Compliance desk, ${formatDate(today)}: ${counts.overdue} overdue`,
        text: [
          `Overdue: ${counts.overdue}`,
          `Due today: ${counts.dueToday}`,
          `Due in the next 2 days: ${counts.dueSoon}`,
          `New reminders queued: ${queued}`,
        ].join("\n"),
      }),
      signal: AbortSignal.timeout(10_000),
    });
    return response.ok ? "sent" : "failed";
  } catch {
    // A mail problem must not fail the job.
    return "failed";
  }
}
