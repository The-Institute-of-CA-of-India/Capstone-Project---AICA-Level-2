import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/api/sarvam-triage")({
  server: {
    handlers: {
      POST: async ({ request }: { request: Request }) => {
        const { sarvamTriage } = await import("@/server/ai.server");
        return sarvamTriage(request);
      },
    },
  },
});
