"use client";
import { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import clsx from "clsx";
import { BarChart3, CalendarDays, LayoutDashboard, ListChecks, LogOut, Map, MapPin, Package, Settings, Users } from "lucide-react";
import { DEMO } from "@/lib/supabase";
import { useAuth } from "@/lib/auth";
import { useI18n, type DictKey } from "@/lib/i18n";
import { FullScreenLoader } from "@/components/ui";
import { LangToggle } from "@/components/LangToggle";

const NAV: { href: string; key: DictKey; icon: typeof MapPin; directorOnly?: boolean }[] = [
  { href: "/admin", key: "dashboard", icon: LayoutDashboard },
  { href: "/admin/planner", key: "planner", icon: CalendarDays, directorOnly: true },
  { href: "/admin/map", key: "liveMap", icon: Map },
  { href: "/admin/status", key: "branchStatus", icon: ListChecks },
  { href: "/admin/reports", key: "reports", icon: BarChart3 },
  { href: "/admin/branches", key: "branches", icon: MapPin, directorOnly: true },
  { href: "/admin/products", key: "products", icon: Package, directorOnly: true },
  { href: "/admin/team", key: "team", icon: Users, directorOnly: true },
];

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const { session, profile, loading, signOut } = useAuth();
  const { t } = useI18n();
  const router = useRouter();
  const path = usePathname();

  useEffect(() => { if (!loading && !session) router.replace("/login"); }, [loading, session, router]);
  if (loading || !session || !profile) return <FullScreenLoader />;
  if (profile.role !== "director" && profile.role !== "viewer") return <FullScreenLoader label={t("notAllowed")} />;
  const nav = NAV.filter((n) => profile.role === "director" || !n.directorOnly);

  return (
    <div className="min-h-dvh">
      <header className="safe-top sticky top-0 z-30 bg-ink text-white">
        <div className="mx-auto flex max-w-7xl items-center gap-4 px-4 py-3">
          <div className="flex items-center gap-2 font-bold"><span className="grid h-8 w-8 place-items-center rounded-lg bg-brand-500"><MapPin className="h-4 w-4" /></span><span className="hidden sm:inline">{t("appName")}</span></div>
          <nav className="no-scrollbar flex flex-1 gap-1 overflow-x-auto">
            {nav.map(({ href, key, icon: Icon }) => (
              <Link key={href} href={href}
                className={clsx("flex h-9 shrink-0 items-center gap-2 rounded-lg px-3 text-sm font-semibold transition",
                  path === href ? "bg-white/15 text-white" : "text-white/60 hover:text-white")}>
                <Icon className="h-4 w-4" />{t(key)}
              </Link>
            ))}
          </nav>
          {DEMO && <span className="hidden rounded-full bg-amber-400 px-2 py-0.5 text-[11px] font-bold text-ink md:inline">DEMO</span>}
          <Link href="/settings" className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-white/10" aria-label={t("settings")}><Settings className="h-4 w-4" /></Link>
          <LangToggle dark />
          <button onClick={signOut} className="grid h-9 w-9 place-items-center rounded-full bg-white/10" aria-label={t("logout")}><LogOut className="h-4 w-4" /></button>
        </div>
      </header>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">{children}</main>
    </div>
  );
}
