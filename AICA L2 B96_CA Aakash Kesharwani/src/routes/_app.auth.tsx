import { createFileRoute } from "@tanstack/react-router";
import AuthPage from "@/views/AuthPage";

export const Route = createFileRoute("/_app/auth")({
  head: () => ({ meta: [
    { title: "Log in — IndianExpert.com" },
    { name: "description", content: "Log in or try a demo client or expert account on IndianExpert.com." },
    { property: "og:title", content: "Log in — IndianExpert.com" },
    { property: "og:description", content: "Log in or try a demo client or expert account on IndianExpert.com." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary" },
  ] }),
  component: AuthPage,
});
