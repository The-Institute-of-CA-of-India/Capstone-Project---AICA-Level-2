"use server";

import { revalidatePath } from "next/cache";

import { checkIntimation, type IntimateInput } from "@/lib/claims/drafts";
import { getSupabaseServerClient } from "@/lib/supabase/server";

export type IntimateResult =
  | { ok: true; claimNo: string }
  | { ok: false; field?: "claimNo" | "intimationDate" | "reserveCrore" | "claimId"; error: string };

/** Today's calendar date in India. */
function todayIst(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
}

/**
 * Marks a draft claim as intimated, after the user has sent the intimation to
 * the insurer themselves (InsureGuard never sends it). Sets status
 * 'intimated', the intimation date, the final claim number and the opening
 * reserve. Runs on the server with the service-role client; the update only
 * applies while the claim is still a draft, so a double click or a second tab
 * cannot change it twice.
 */
export async function markDraftIntimated(input: IntimateInput): Promise<IntimateResult> {
  try {
    const db = getSupabaseServerClient();
    const id = typeof input?.claimId === "string" ? input.claimId : "";
    const draft = /^[0-9a-f-]{36}$/i.test(id)
      ? await db.from("claims").select("id, status, date_of_loss").eq("id", id).maybeSingle()
      : null;
    if (!draft || draft.error) return { ok: false, field: "claimId", error: "Could not find this draft. Reload the page." };
    if (!draft.data) return { ok: false, field: "claimId", error: "This draft no longer exists. Reload the page." };
    if (draft.data.status !== "draft") return { ok: false, field: "claimId", error: "This claim has already been intimated. Reload the page." };

    const checked = checkIntimation(input, draft.data.date_of_loss, todayIst());
    if (!checked.ok) return checked;

    const res = await db
      .from("claims")
      .update({
        status: "intimated",
        intimation_date: checked.intimationDate,
        claim_no: checked.claimNo,
        reserve: checked.reserveRupees,
      })
      .eq("id", id)
      .eq("status", "draft")
      .select("claim_no");
    if (res.error) {
      if (res.error.code === "23505") {
        return { ok: false, field: "claimNo", error: `Claim number ${checked.claimNo} is already used. Choose another.` };
      }
      return { ok: false, error: "Could not save. Try again." };
    }
    if (!res.data?.length) return { ok: false, field: "claimId", error: "This claim has already been intimated. Reload the page." };

    revalidatePath("/claims");
    revalidatePath("/dashboard");
    revalidatePath("/policies/[id]", "page");
    return { ok: true, claimNo: checked.claimNo };
  } catch {
    return { ok: false, error: "Could not save. Try again." };
  }
}
