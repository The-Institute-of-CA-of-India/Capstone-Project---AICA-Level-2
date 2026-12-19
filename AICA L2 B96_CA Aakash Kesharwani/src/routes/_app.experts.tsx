import { createFileRoute } from "@tanstack/react-router";
import ExpertsPage from "@/views/ExpertsPage";

export const Route = createFileRoute("/_app/experts")({
  head: () => ({ meta: [
    { title: "Find an Expert — IndianExpert.com" },
    { name: "description", content: "Chat or call CAs, lawyers, architects, engineers, SEBI advisers, doctors and more in your language, billed per minute." },
    { property: "og:title", content: "Find an Expert — IndianExpert.com" },
    { property: "og:description", content: "Chat or call CAs, lawyers, architects, engineers, SEBI advisers, doctors and more in your language, billed per minute." },
    { property: "og:type", content: "website" },
  ] }),
  component: ExpertsPage,
});

