import { createFileRoute } from "@tanstack/react-router";
import ExpertProfile from "@/views/ExpertProfile";

export const Route = createFileRoute("/_app/expert/$id")({
  head: () => ({ meta: [
    { title: "Expert profile — IndianExpert.com" },
    { name: "description", content: "View a fictional IndianExpert.com expert profile, languages, specializations and demo consultation rate." },
    { property: "og:title", content: "Expert profile — IndianExpert.com" },
    { property: "og:description", content: "View a fictional IndianExpert.com expert profile, languages, specializations and demo consultation rate." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary" },
  ] }),
  component: ExpertProfile,
});
