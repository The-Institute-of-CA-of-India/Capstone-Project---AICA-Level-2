import { createFileRoute } from "@tanstack/react-router";
import ExpertsPage from "@/views/ExpertsPage";

export const Route = createFileRoute("/_app/chat/")({
  head: () => ({ meta: [
    { title: "Chat with an Expert — IndianExpert.com" },
    { name: "description", content: "Chat with verified experts in your language. Pay per minute from your wallet." },
    { property: "og:title", content: "Chat with an Expert — IndianExpert.com" },
    { property: "og:description", content: "Chat with verified experts in your language. Pay per minute from your wallet." },
    { property: "og:type", content: "website" },
  ] }),
  component: ChatList,
});
function ChatList() { return <ExpertsPage mode="chat" />; }
