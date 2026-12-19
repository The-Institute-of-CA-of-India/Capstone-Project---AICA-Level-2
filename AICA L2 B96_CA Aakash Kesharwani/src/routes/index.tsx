import { createFileRoute } from "@tanstack/react-router";
import { useAuth } from "@/lib/auth";
import { Navigate } from "@/lib/router-compat";

export const Route = createFileRoute("/")({
  head: () => ({ meta: [
    { title: "IndianExpert.com — Chat or call India's experts in your language (Demo)" },
    { name: "description", content: "IndianExpert.com connects you with CAs, lawyers, architects, engineers, SEBI advisers, doctors and more by chat or call, billed per minute (prototype)." },
    { property: "og:title", content: "IndianExpert.com — Chat or call India's experts in your language (Demo)" },
    { property: "og:description", content: "IndianExpert.com connects you with CAs, lawyers, architects, engineers, SEBI advisers, doctors and more by chat or call, billed per minute (prototype)." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary" },
  ] }),
  component: Index,
});

function Index() {
  const { user } = useAuth();
  return <Navigate to={!user ? "/auth" : user.role === "client" ? "/experts" : "/dashboard"} replace />;
}
