import type { Role } from "./auth";

const ITEMS: { href: string; label: string; ownerOnly?: boolean }[] = [
  { href: "/today", label: "Today" },
  { href: "/clients", label: "Clients" },
  { href: "/remind", label: "Remind" },
  { href: "/payments", label: "Payments", ownerOnly: true },
  { href: "/more", label: "More" },
];

export const navItems = (role: Role) => ITEMS.filter((i) => role === "owner" || !i.ownerOnly);
