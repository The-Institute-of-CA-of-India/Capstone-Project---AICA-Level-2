import { createFileRoute } from "@tanstack/react-router";
import ReceiptPage from "@/views/ReceiptPage";

export const Route = createFileRoute("/_app/receipt/$no")({
  head: () => ({ meta: [
    { title: "Consultation receipt — IndianExpert.com" },
    { name: "description", content: "Review your demo consultation receipt, notes and AI-generated action plan on IndianExpert.com." },
    { property: "og:title", content: "Consultation receipt — IndianExpert.com" },
    { property: "og:description", content: "Review your demo consultation receipt, notes and AI-generated action plan on IndianExpert.com." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary" },
  ] }),
  component: ReceiptPage,
});
