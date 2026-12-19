import { createFileRoute, useLocation } from "@tanstack/react-router";
import Layout from "@/components/Layout";
import { useAuth } from "@/lib/auth";
import { Navigate } from "@/lib/router-compat";

export const Route = createFileRoute("/_app")({
  component: AppGate,
});

// Route guard: all pages sit under this layout (client-only; auth lives in localStorage for the demo).
function AppGate() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const first = "/" + (pathname.split("/")[1] ?? "");

  let redirect: string | null = null;
  if (!user) {
    if (first !== "/auth") redirect = "/auth";
  } else {
    const needsWizard = user.role === "expert" && !user.wizardComplete;
    if (first === "/auth") redirect = needsWizard ? "/setup" : user.role === "client" ? "/experts" : "/dashboard";
    else if (needsWizard && first !== "/setup") redirect = "/setup";
    else if (first === "/setup" && user.role !== "expert") redirect = "/experts";
    else if (first === "/studio" && user.role !== "expert") redirect = "/experts";
    else if (first === "/profile" && user.role !== "client") redirect = "/dashboard";
    else if (["/wallet", "/consult", "/receipt", "/chat", "/call", "/history"].includes(first) && user.role !== "client") redirect = "/dashboard";
  }
  if (redirect) return <Navigate to={redirect} replace />;
  return <Layout />;
}
