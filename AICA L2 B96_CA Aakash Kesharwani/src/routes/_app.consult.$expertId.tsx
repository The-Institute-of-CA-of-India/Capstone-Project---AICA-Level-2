import { createFileRoute } from "@tanstack/react-router";
import Consult from "@/views/Consult";

export const Route = createFileRoute("/_app/consult/$expertId")({
  head: () => ({ meta: [
    { title: "Consultation — IndianExpert.com" },
    { name: "description", content: "Prepare a multilingual pre-call brief and start a demo consultation with a IndianExpert.com expert." },
    { property: "og:title", content: "Consultation — IndianExpert.com" },
    { property: "og:description", content: "Prepare a multilingual pre-call brief and start a demo consultation with a IndianExpert.com expert." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary" },
  ] }),
  component: Consult,
});
