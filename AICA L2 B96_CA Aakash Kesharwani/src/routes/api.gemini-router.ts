import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/api/gemini-router")({
  server: {
    handlers: {
      POST: async ({ request }: { request: Request }) => {
        const { geminiRouter } = await import("@/server/ai.server");
        return geminiRouter(request);
      },
    },
  },
});
