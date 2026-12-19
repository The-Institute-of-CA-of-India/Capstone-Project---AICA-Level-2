import { createFileRoute } from "@tanstack/react-router";
import Dashboard from "@/views/Dashboard";

export const Route = createFileRoute("/_app/dashboard")({
  head: () => ({ meta: [
    { title: "Dashboard — IndianExpert.com" },
    { name: "description", content: "Find experts and manage your demo consultations on IndianExpert.com." },
    { property: "og:title", content: "Dashboard — IndianExpert.com" },
    { property: "og:description", content: "Find experts and manage your demo consultations on IndianExpert.com." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary" },
  ] }),
  component: Dashboard,
});
