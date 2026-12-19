import { createFileRoute } from "@tanstack/react-router";
import ExpertsPage from "@/views/ExpertsPage";

export const Route = createFileRoute("/_app/call/")({
  head: () => ({ meta: [
    { title: "Talk to an Expert — IndianExpert.com" },
    { name: "description", content: "Call verified experts in your language. Pay per minute from your wallet." },
    { property: "og:title", content: "Talk to an Expert — IndianExpert.com" },
    { property: "og:description", content: "Call verified experts in your language. Pay per minute from your wallet." },
    { property: "og:type", content: "website" },
  ] }),
  component: CallList,
});
function CallList() { return <ExpertsPage mode="call" />; }
