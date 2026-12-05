import { NextResponse, type NextRequest } from "next/server";

import { buildClaimsView, claimsCsv, claimsOptions, normaliseClaimsFilters } from "@/lib/claims/compute";
import { fetchClaimsData } from "@/lib/claims/data";
import { CSV_BOM } from "@/lib/csv";
import { resolveAsOf } from "@/lib/dashboard/data";
import { isSupabaseConfigured } from "@/lib/supabase/server";

export const dynamic = "force-dynamic";

/** GET /claims/export?class=…&from=…&to=…&status=…&asOf=… → CSV of the filtered claims register. */
export async function GET(request: NextRequest) {
  if (!isSupabaseConfigured()) {
    return NextResponse.json({ error: "Supabase is not configured" }, { status: 503 });
  }

  const params = request.nextUrl.searchParams;
  const { asOf } = resolveAsOf(params.get("asOf") ?? undefined);
  const { claims, premiums } = await fetchClaimsData();
  const filters = normaliseClaimsFilters(
    { classes: params.getAll("class"), from: params.get("from") ?? undefined, to: params.get("to") ?? undefined, statuses: params.getAll("status") },
    claimsOptions(claims, asOf, premiums),
  );
  const view = buildClaimsView(claims, premiums, filters, asOf);

  const filename = `insureguard-claims-${view.fys[0] ?? "none"}_to_${view.fys.at(-1) ?? "none"}${
    filters.classes.length || filters.statuses.length ? "-filtered" : ""
  }.csv`;

  return new NextResponse(CSV_BOM + claimsCsv(view.register), {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="${filename}"`,
      "Cache-Control": "no-store",
    },
  });
}
