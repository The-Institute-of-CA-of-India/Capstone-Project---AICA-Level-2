"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { Role } from "@/lib/auth";
import { navItems } from "@/lib/nav";

const PATHS: Record<string, string> = {
  "/today": "M5 4h14a1 1 0 011 1v15H4V5a1 1 0 011-1zm-1 6h16M8 2v4m8-4v4",
  "/clients": "M9 11a4 4 0 100-8 4 4 0 000 8zm-7 10a7 7 0 0114 0m1-18a4 4 0 010 8m5 10a7 7 0 00-4-6",
  "/remind": "M6 9a6 6 0 0112 0v5l2 3H4l2-3V9zm4 11a2 2 0 004 0",
  "/payments": "M7 5h11M7 9h11M7 5c8 0 8 9 0 9h1l7 7",
  "/more": "M5 12h.01M12 12h.01M19 12h.01",
};

export function BottomNav({ role }: { role: Role }) {
  const pathname = usePathname();
  return (
    <nav
      aria-label="Main"
      // HOST_BADGE_GAP keeps the menu above a badge the host pins to the bottom (see netlify.toml).
      className="fixed inset-x-0 bottom-0 border-t border-slate-200 bg-white pb-[calc(env(safe-area-inset-bottom)+var(--host-badge-gap,0px))]"
    >
      <ul className="mx-auto flex max-w-xl">
        {navItems(role).map(({ href, label }) => {
          const current = pathname === href || pathname.startsWith(`${href}/`);
          return (
            <li key={href} className="flex-1">
              <Link
                href={href}
                aria-current={current ? "page" : undefined}
                className={`flex min-h-16 flex-col items-center justify-center gap-1 text-xs ${
                  current ? "font-bold text-teal-800" : "text-slate-600"
                }`}
              >
                <svg
                  aria-hidden="true"
                  viewBox="0 0 24 24"
                  className="h-6 w-6"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={current ? 2.5 : 1.8}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d={PATHS[href]} />
                </svg>
                {label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
