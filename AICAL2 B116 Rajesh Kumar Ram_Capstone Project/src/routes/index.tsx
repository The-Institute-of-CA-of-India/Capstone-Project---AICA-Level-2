import { createFileRoute, redirect } from "@tanstack/react-router";

export const Route = createFileRoute("/")({
  beforeLoad: () => {
    throw redirect({ to: "/dashboard" });
  },
  head: () => ({
    meta: [
      { title: "AI Age — Financial Close" },
      { name: "description", content: "Financial close task management for AI Age" },
      { property: "og:title", content: "AI Age — Financial Close" },
      { property: "og:description", content: "Financial close task management for AI Age" },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
});
