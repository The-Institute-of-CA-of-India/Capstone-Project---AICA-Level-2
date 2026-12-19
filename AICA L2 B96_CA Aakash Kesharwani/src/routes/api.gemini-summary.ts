import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/api/gemini-summary")({
  server: {
    handlers: {
      POST: async ({ request }: { request: Request }) => {
        const { geminiSummary } = await import("@/server/ai.server");
        return geminiSummary(request);
      },
    },
  },
});
