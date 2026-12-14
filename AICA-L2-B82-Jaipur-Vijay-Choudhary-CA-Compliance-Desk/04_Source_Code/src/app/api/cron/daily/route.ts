import { cronAuthorised } from "@/lib/cron-auth";
import { runDailyJob } from "@/lib/daily-job";

export const maxDuration = 60;

export async function POST(request: Request) {
  if (!cronAuthorised(request.headers.get("authorization"), process.env.CRON_SECRET)) {
    return Response.json({ error: "Not authorised" }, { status: 401 });
  }
  try {
    return Response.json(await runDailyJob());
  } catch (error) {
    console.error("Daily job failed", error instanceof Error ? error.message : error);
    return Response.json({ error: "Daily job failed" }, { status: 500 });
  }
}
