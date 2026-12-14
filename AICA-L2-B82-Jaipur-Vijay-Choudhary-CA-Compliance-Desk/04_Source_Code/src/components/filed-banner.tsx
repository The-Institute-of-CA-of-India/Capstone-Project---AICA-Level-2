import { setFilingStatus } from "@/app/(app)/filing-actions";
import { id } from "@/lib/schemas";
import { createClient } from "@/lib/supabase/server";

/** Shown after marking filed, and only while the filing is still filed. */
export async function FiledBanner({ filingId }: { filingId?: string }) {
  if (!filingId || !id.safeParse(filingId).success) return null;
  const db = await createClient();
  const { data } = await db.from("filings").select("status").eq("id", filingId).maybeSingle();
  if (data?.status !== "filed") return null;
  return (
    <div role="status" className="flex items-center justify-between gap-3 rounded-lg border border-green-700 bg-green-50 p-3">
      <span className="font-medium text-green-900">✓ Marked filed</span>
      <form action={setFilingStatus}>
        <input type="hidden" name="id" value={filingId} />
        <input type="hidden" name="status" value="pending" />
        <button className="btn btn-secondary">Undo</button>
      </form>
    </div>
  );
}
