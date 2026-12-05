import { NextResponse, type NextRequest } from "next/server";

import { CSV_BOM } from "@/lib/csv";
import { filterRecords, normaliseFilters, premiumOptions, toCsv } from "@/lib/premium/compute";
import { fetchPremiumRecords } from "@/lib/premium/data";
import { isSupabaseConfigured } from "@/lib/supabase/server";

export const dynamic = "force-dynamic";

/** GET /premium/export?class=…&fy=… → CSV of the filtered premium_history rows. */
export async function GET(request: NextRequest) {
  if (!isSupabaseConfigured()) {
    return NextResponse.json({ error: "Supabase is not configured" }, { status: 503 });
  }

  const records = await fetchPremiumRecords();
  const params = request.nextUrl.searchParams;
  const filters = normaliseFilters(
    { classes: params.getAll("class"), fys: params.getAll("fy") },
    premiumOptions(records),
  );
  const csv = toCsv(filterRecords(records, filters));

  const scope = filters.fys.length ? `${filters.fys[0]}_to_${filters.fys.at(-1)}` : "all-fys";
  const filename = `insureguard-premium-${scope}${filters.classes.length ? "-filtered" : ""}.csv`;

  return new NextResponse(CSV_BOM + csv, {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="${filename}"`,
      "Cache-Control": "no-store",
    },
  });
}
