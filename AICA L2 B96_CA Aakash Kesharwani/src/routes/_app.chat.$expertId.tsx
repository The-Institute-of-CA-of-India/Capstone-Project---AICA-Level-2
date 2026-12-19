import { createFileRoute } from "@tanstack/react-router";
import Consult from "@/views/Consult";

export const Route = createFileRoute("/_app/chat/$expertId")({
  head: () => ({ meta: [
    { title: "Chat consultation — IndianExpert.com" },
    { name: "description", content: "Chat with an expert, billed per started minute." },
    { property: "og:title", content: "Chat consultation — IndianExpert.com" },
    { property: "og:description", content: "Chat with an expert, billed per started minute." },
    { property: "og:type", content: "website" },
  ] }),
  component: ChatSession,
});
function ChatSession() { return <Consult mode="chat" />; }
