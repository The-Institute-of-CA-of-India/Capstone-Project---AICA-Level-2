import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "@/lib/router-compat";
import { BookOpen, ChevronDown, History, Home, LayoutDashboard, LogOut, MessageCircle, PenSquare, Phone, Plus, Sparkles, UserCircle2, Wallet } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { formatINRShort, cn } from "@/lib/utils";
import { getUiLang, setUiLang } from "@/lib/storage";
import { t } from "@/lib/i18n";
import { CATEGORIES, ETHICS_DISCLAIMER } from "@/config";
import { Avatar, Logo } from "./ct/misc";
import { WalkthroughModal } from "./Walkthrough";
import { useStoreVersion } from "@/lib/useStore";

export default function Layout() {
  const { user, balance, logout } = useAuth();
  const nav = useNavigate();
  const [menu, setMenu] = useState(false);
  useStoreVersion();
  const lang = getUiLang();
  const locked = user?.role === "expert" && !user.wizardComplete;

  const links = !user ? [] : user.role === "client"
    ? [
        { to: "/experts", label: t("home"), icon: Home },
        { to: "/chat", label: t("chat"), icon: MessageCircle },
        { to: "/call", label: t("call"), icon: Phone },
        { to: "/dashboard", label: t("find"), icon: Sparkles },
        { to: "/history", label: t("history"), icon: History },
      ]
    : [
        { to: "/dashboard", label: t("dashboard"), icon: LayoutDashboard },
        { to: "/feed", label: t("feed"), icon: BookOpen },
        { to: "/studio", label: t("studio"), icon: PenSquare },
      ];
  const desktopLinks = user?.role === "client" ? [...links, { to: "/feed", label: t("feed"), icon: BookOpen }] : links;

  return (
    <div className="flex min-h-screen flex-col">
      <header className="no-print sticky top-0 z-40 border-b border-slate-200/70 bg-white/80 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-3 px-4">
          <Link to={!user ? "/auth" : user.role === "client" ? "/experts" : "/dashboard"} aria-label="IndianExpert.com home"><Logo /></Link>
          {!locked && (
            <nav className="ml-6 hidden items-center gap-0.5 lg:flex" aria-label="Main">
              {desktopLinks.map((l) => (
                <NavLink key={l.to} to={l.to} className={({ isActive }) => cn("flex items-center gap-1.5 rounded-xl px-3 py-2 text-sm font-semibold transition", isActive ? "bg-emerald-50 text-emerald-900" : "text-slate-600 hover:bg-slate-100 hover:text-emerald-900")}>
                  <l.icon size={16} />{l.label}
                </NavLink>
              ))}
            </nav>
          )}
          <div className="ml-auto flex items-center gap-2">
            {user?.role === "client" && (
              <Link to="/wallet" className="group flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 py-1 pl-3 pr-1 text-sm font-bold text-emerald-950 transition hover:border-amber-300" aria-label="Wallet balance (demo money) — add money">
                <Wallet size={15} className="text-amber-600" />{formatINRShort(balance)}
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-amber-400 text-emerald-950 transition group-hover:bg-amber-300"><Plus size={14} /></span>
              </Link>
            )}
            <div className="hidden overflow-hidden rounded-full border border-slate-200 bg-white text-xs font-semibold sm:flex" role="group" aria-label="UI language">
              {(["en", "hi"] as const).map((l) => (
                <button key={l} onClick={() => setUiLang(l)} aria-pressed={lang === l} className={cn("px-2.5 py-1.5", lang === l ? "bg-emerald-900 text-white" : "text-slate-600 hover:bg-slate-50")}>{l === "en" ? "EN" : "हिं"}</button>
              ))}
            </div>
            {user && (
              <div className="relative">
                <button onClick={() => setMenu((m) => !m)} aria-label="Profile menu" aria-expanded={menu} className="flex items-center gap-1 rounded-full p-0.5 pr-1.5 hover:bg-slate-100">
                  <Avatar name={user.name} size={34} /><ChevronDown size={14} className="text-slate-400" />
                </button>
                {menu && (
                  <>
                    <div className="fixed inset-0 z-40" onClick={() => setMenu(false)} aria-hidden />
                    <div className="absolute right-0 z-50 mt-2 w-64 overflow-hidden rounded-2xl border border-slate-200 bg-white text-sm text-slate-ink shadow-2xl shadow-emerald-950/15" onClick={() => setMenu(false)}>
                      <div className="hero-bg px-4 py-3 text-white"><p className="font-bold">{user.name}</p><p className="text-xs capitalize text-white/70">{user.role} account</p></div>
                      <div className="py-1">
                        {user.role === "client" && <MenuLink to="/profile" icon={<UserCircle2 size={16} />}>{t("myProfile")}</MenuLink>}
                        {user.role === "client" && <MenuLink to="/history" icon={<History size={16} />}>{t("history")}</MenuLink>}
                        {user.role === "client" && <MenuLink to="/wallet" icon={<Wallet size={16} />}>{t("wallet")} · {formatINRShort(balance)}</MenuLink>}
                        {user.role === "expert" && user.wizardComplete && <MenuLink to={`/expert/${user.id}`} icon={<UserCircle2 size={16} />}>{t("profile")}</MenuLink>}
                        <MenuLink to="/feed" icon={<BookOpen size={16} />}>{t("feed")}</MenuLink>
                        <div className="flex gap-1 px-4 py-2 sm:hidden">{(["en", "hi"] as const).map((l) => <button key={l} onClick={() => setUiLang(l)} className={cn("rounded-full px-3 py-1 text-xs font-semibold", lang === l ? "bg-emerald-900 text-white" : "bg-slate-100")}>{l === "en" ? "English" : "हिंदी"}</button>)}</div>
                        <button onClick={() => { logout(); nav("/auth"); }} className="flex w-full items-center gap-2.5 border-t border-slate-100 px-4 py-2.5 text-left text-brick-600 hover:bg-brick-50"><LogOut size={16} />{t("logout")}</button>
                      </div>
                    </div>
                  </>
                )}
              </div>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 pb-28 lg:pb-10"><Outlet /></main>

      <footer className="no-print border-t border-slate-200 bg-white px-4 pb-28 pt-8 lg:pb-8">
        <div className="mx-auto grid max-w-7xl gap-6 md:grid-cols-[1fr_2fr]">
          <div><Logo /><p className="mt-2 max-w-xs text-xs text-slate-500">Chat or call India's experts in your own language. Pay only for the minutes you use.</p></div>
          <div>
            <p className="eyebrow">Experts on IndianExpert.com</p>
            <p className="mt-2 text-xs leading-relaxed text-slate-500">{CATEGORIES.filter((c) => c.id !== "other").map((c) => c.name).join(" · ")}</p>
          </div>
        </div>
        <p className="mx-auto mt-6 max-w-7xl border-t border-slate-100 pt-4 text-[11px] leading-relaxed text-slate-400">{ETHICS_DISCLAIMER}</p>
      </footer>

      {user && !locked && (
        <nav className="no-print fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden" aria-label="Bottom tabs">
          <div className="grid" style={{ gridTemplateColumns: `repeat(${links.length}, 1fr)` }}>
            {links.map((l) => (
              <NavLink key={l.to} to={l.to} className={({ isActive }) => cn("flex flex-col items-center gap-0.5 py-2.5 text-[11px] font-semibold", isActive ? "text-emerald-900" : "text-slate-400")}>
                {({ isActive }: { isActive: boolean }) => (<>
                  <span className={cn("flex h-7 w-12 items-center justify-center rounded-full transition", isActive && "bg-amber-300 text-emerald-950")}><l.icon size={19} /></span>{l.label}
                </>)}
              </NavLink>
            ))}
          </div>
        </nav>
      )}
      <WalkthroughModal />
    </div>
  );
}

function MenuLink({ to, icon, children }: { to: string; icon: React.ReactNode; children: React.ReactNode }) {
  return <Link to={to} className="flex items-center gap-2.5 px-4 py-2.5 hover:bg-slate-50">{icon}{children}</Link>;
}
