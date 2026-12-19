import { useAuth } from "@/lib/auth";
import ClientDashboard from "./ClientDashboard";
import ExpertDashboard from "./ExpertDashboard";

export default function Dashboard() {
  const { user } = useAuth();
  if (!user) return null;
  return user.role === "client" ? <ClientDashboard /> : <ExpertDashboard />;
}
