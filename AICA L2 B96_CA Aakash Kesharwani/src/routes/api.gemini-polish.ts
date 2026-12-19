import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/api/gemini-polish")({
  server: {
    handlers: {
      POST: async ({ request }: { request: Request }) => {
        const { geminiPolish } = await import("@/server/ai.server");
        return geminiPolish(request);
      },
    },
  },
});
