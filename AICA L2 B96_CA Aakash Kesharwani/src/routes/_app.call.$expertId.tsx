import { createFileRoute } from "@tanstack/react-router";
import Consult from "@/views/Consult";

export const Route = createFileRoute("/_app/call/$expertId")({
  head: () => ({ meta: [
    { title: "Call consultation — IndianExpert.com" },
    { name: "description", content: "Call an expert, billed per started minute." },
    { property: "og:title", content: "Call consultation — IndianExpert.com" },
    { property: "og:description", content: "Call an expert, billed per started minute." },
    { property: "og:type", content: "website" },
  ] }),
  component: CallSession,
});
function CallSession() { return <Consult mode="call" />; }
