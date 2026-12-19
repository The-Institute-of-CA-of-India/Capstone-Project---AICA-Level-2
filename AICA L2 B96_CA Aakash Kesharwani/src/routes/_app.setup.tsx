import { createFileRoute } from "@tanstack/react-router";
import Wizard from "@/views/Wizard";

export const Route = createFileRoute("/_app/setup")({
  head: () => ({ meta: [
    { title: "Set up your profile — IndianExpert.com" },
    { name: "description", content: "Complete your IndianExpert.com demo expert profile with languages, experience and specializations." },
    { property: "og:title", content: "Set up your profile — IndianExpert.com" },
    { property: "og:description", content: "Complete your IndianExpert.com demo expert profile with languages, experience and specializations." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary" },
  ] }),
  component: Wizard,
});
