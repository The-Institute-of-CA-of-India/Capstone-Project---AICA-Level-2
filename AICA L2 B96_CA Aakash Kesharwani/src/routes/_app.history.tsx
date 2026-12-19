import { createFileRoute } from "@tanstack/react-router";
import HistoryPage from "@/views/HistoryPage";

export const Route = createFileRoute("/_app/history")({
  head: () => ({ meta: [
    { title: "My consultations — IndianExpert.com" },
    { name: "description", content: "Your chat and call history, receipts and AI summaries." },
    { property: "og:title", content: "My consultations — IndianExpert.com" },
    { property: "og:description", content: "Your chat and call history, receipts and AI summaries." },
    { property: "og:type", content: "website" },
  ] }),
  component: HistoryPage,
});

