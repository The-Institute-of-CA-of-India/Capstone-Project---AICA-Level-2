import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/api/expert-chat")({
  server: {
    handlers: {
      POST: async ({ request }: { request: Request }) => {
        const { expertChat } = await import("@/server/ai.server");
        return expertChat(request);
      },
    },
  },
});
