import { Bot, DatabaseZap, KeyRound } from "lucide-react";
import type { Metadata } from "next";

import { AssistantChat } from "@/components/assistant/chat";
import { EmptyState } from "@/components/empty-state";
import { resolveAsOf } from "@/lib/dashboard/data";
import { formatDate } from "@/lib/format";
import { serverEnv } from "@/lib/server-env";
import { isSupabaseConfigured } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Assistant" };
export const dynamic = "force-dynamic";

export default function AssistantPage() {
  const { asOf } = resolveAsOf(undefined);
  // Only whether the key is set is checked here; the key itself stays on the server.
  const hasKey = Boolean(serverEnv("ANTHROPIC_API_KEY"));

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-6">
      <div className="flex items-start gap-4">
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-teal/10 text-brand-teal ring-1 ring-brand-teal/30">
          <Bot className="h-6 w-6" />
        </span>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Assistant</h1>
          <p className="text-sm text-muted-foreground">
            Ask about policies, renewals, premium and claims in plain English. Claude looks the figures up with read-only tools.
          </p>
        </div>
      </div>

      {!isSupabaseConfigured() ? (
        <EmptyState
          icon={DatabaseZap}
          title="Supabase is not configured"
          description="Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the repo-root .env, then restart the dev server."
        />
      ) : !hasKey ? (
        <EmptyState
          icon={KeyRound}
          title="The Claude API key is not set"
          description="Add ANTHROPIC_API_KEY to the repo-root .env (it stays on the server), then restart the dev server."
        />
      ) : (
        <AssistantChat asOfLabel={formatDate(asOf)} />
      )}
    </div>
  );
}
