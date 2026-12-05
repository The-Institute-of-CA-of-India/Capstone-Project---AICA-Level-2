import { ScanSearch } from "lucide-react";
import type { Metadata } from "next";

import { AiCheckBanner } from "@/components/analyser/bits";
import { AnalyserWorkbench } from "@/components/analyser/workbench";
import { fetchAnalyserData } from "@/lib/analyser/data";
import { isSupabaseConfigured } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "AI Analyser" };
export const dynamic = "force-dynamic";

export default async function AnalyserPage() {
  const configured = isSupabaseConfigured();
  const { policies, reviewerColumnsMissing } = configured
    ? await fetchAnalyserData()
    : { policies: [], reviewerColumnsMissing: false };

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <div className="flex items-start gap-4">
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-violet/10 text-brand-violet ring-1 ring-brand-violet/30">
          <ScanSearch className="h-6 w-6" />
        </span>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">AI Analyser</h1>
          <p className="text-sm text-muted-foreground">
            Extract key terms from a policy wording, or compare two years&apos; wordings, with the source clause and page for every value.
          </p>
        </div>
      </div>

      <AiCheckBanner />

      {!configured ? (
        <p className="rounded-lg border border-dashed px-4 py-3 text-xs text-muted-foreground">
          Supabase is not configured for the web app, so analyses can&apos;t be linked to policies or signed off. Analysis still works.
        </p>
      ) : null}

      <AnalyserWorkbench policies={policies} reviewerColumnsMissing={reviewerColumnsMissing} supabaseConfigured={configured} />
    </div>
  );
}
