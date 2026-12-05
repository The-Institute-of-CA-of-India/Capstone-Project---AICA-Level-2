import {
  Bot,
  CalendarClock,
  FileText,
  IndianRupee,
  LayoutDashboard,
  ScanSearch,
  ShieldAlert,
  type LucideIcon,
} from "lucide-react";

export type Accent = "teal" | "violet" | "amber" | "coral" | "sky";

export type NavItem = {
  href: string;
  label: string;
  icon: LucideIcon;
  accent: Accent;
  description: string;
  planned: string[];
};

export const NAV_ITEMS: NavItem[] = [
  {
    href: "/dashboard",
    label: "Dashboard",
    icon: LayoutDashboard,
    accent: "teal",
    description: "Programme health at a glance for the risk cell.",
    planned: [
      "Headline tiles: premium, sum insured, incurred and loss ratio for the current FY",
      "Loss ratio trend by financial year",
      "Open claims ageing and upcoming renewals",
    ],
  },
  {
    href: "/policies",
    label: "Policies",
    icon: FileText,
    accent: "violet",
    description: "Register of every policy in the insurance programme.",
    planned: [
      "Searchable policy register by class, broker and status",
      "Lead and follower insurer shares for each layer",
      "Policy detail with documents and AI analyses",
    ],
  },
  {
    href: "/premium",
    label: "Premium",
    icon: IndianRupee,
    accent: "amber",
    description: "Premium, sum insured and pricing over the years.",
    planned: [
      "Premium and sum insured by financial year",
      "Rate-on-line movement by class",
      "Deductible changes at each renewal",
    ],
  },
  {
    href: "/claims",
    label: "Claims",
    icon: ShieldAlert,
    accent: "coral",
    description: "Claims register, payments and outstanding reserves.",
    planned: [
      "Claims by financial year of loss: paid, outstanding and incurred",
      "Open claims bucketed by age",
      "Top claims by incurred and payment history",
    ],
  },
  {
    href: "/renewals",
    label: "Renewals",
    icon: CalendarClock,
    accent: "sky",
    description: "Upcoming expiries and renewal readiness.",
    planned: [
      "Policies expiring in the next 30, 60 and 90 days",
      "Renewal alerts and the channel they were sent on",
      "Year-on-year comparison of terms at renewal",
    ],
  },
  {
    href: "/analyser",
    label: "AI Analyser",
    icon: ScanSearch,
    accent: "violet",
    description: "Extract key terms from policy wordings with Claude.",
    planned: [
      "Upload a policy wording or schedule",
      "Extracted values, each with its source clause and page number",
      "Risk rating and a verify step before values are trusted",
    ],
  },
  {
    href: "/assistant",
    label: "Assistant",
    icon: Bot,
    accent: "teal",
    description: "Ask questions about the programme in plain English.",
    planned: [
      "Chat with Claude over InsureGuard data via the MCP server",
      "Answers that cite the policies and claims they come from",
      "Suggested questions for renewal and claims reviews",
    ],
  },
];

export function navItem(href: string): NavItem {
  const item = NAV_ITEMS.find((i) => i.href === href);
  if (!item) throw new Error(`No nav item for ${href}`);
  return item;
}

/** Static class names per accent so Tailwind keeps them in the build. */
export const ACCENT_CLASSES: Record<Accent, { text: string; bg: string; ring: string }> = {
  teal: { text: "text-brand-teal", bg: "bg-brand-teal/10", ring: "ring-brand-teal/30" },
  violet: { text: "text-brand-violet", bg: "bg-brand-violet/10", ring: "ring-brand-violet/30" },
  amber: { text: "text-brand-amber", bg: "bg-brand-amber/10", ring: "ring-brand-amber/30" },
  coral: { text: "text-brand-coral", bg: "bg-brand-coral/10", ring: "ring-brand-coral/30" },
  sky: { text: "text-brand-sky", bg: "bg-brand-sky/10", ring: "ring-brand-sky/30" },
};
