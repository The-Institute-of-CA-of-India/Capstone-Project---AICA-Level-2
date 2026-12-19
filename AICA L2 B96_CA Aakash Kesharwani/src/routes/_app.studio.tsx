import { createFileRoute } from "@tanstack/react-router";
import Studio from "@/views/Studio";

export const Route = createFileRoute("/_app/studio")({
  head: () => ({ meta: [
    { title: "Post Studio — IndianExpert.com" },
    { name: "description", content: "Prepare educational expert posts for the IndianExpert.com knowledge feed." },
    { property: "og:title", content: "Post Studio — IndianExpert.com" },
    { property: "og:description", content: "Prepare educational expert posts for the IndianExpert.com knowledge feed." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary" },
  ] }),
  component: Studio,
});
