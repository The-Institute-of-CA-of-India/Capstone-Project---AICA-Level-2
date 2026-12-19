import { createFileRoute } from "@tanstack/react-router";
import Feed from "@/views/Feed";

export const Route = createFileRoute("/_app/feed")({
  head: () => ({ meta: [
    { title: "Knowledge Feed — IndianExpert.com" },
    { name: "description", content: "Read educational posts from fictional experts on IndianExpert.com." },
    { property: "og:title", content: "Knowledge Feed — IndianExpert.com" },
    { property: "og:description", content: "Read educational posts from fictional experts on IndianExpert.com." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary" },
  ] }),
  component: Feed,
});
