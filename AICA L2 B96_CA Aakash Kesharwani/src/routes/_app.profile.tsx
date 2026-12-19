import { createFileRoute } from "@tanstack/react-router";
import ClientProfile from "@/views/ClientProfile";

export const Route = createFileRoute("/_app/profile")({
  head: () => ({ meta: [
    { title: "My profile — IndianExpert.com" },
    { name: "description", content: "Edit your IndianExpert.com client profile: name, city, language, contact details and password." },
    { property: "og:title", content: "My profile — IndianExpert.com" },
    { property: "og:type", content: "website" },
  ] }),
  component: ClientProfile,
});
