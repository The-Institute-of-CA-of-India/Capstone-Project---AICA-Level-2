import { BottomNav } from "@/components/bottom-nav";
import { requireMember } from "@/lib/auth";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const profile = await requireMember();
  return (
    <>
      <main className="mx-auto max-w-xl p-4 pb-[calc(7rem+var(--host-badge-gap,0px))]">{children}</main>
      <BottomNav role={profile.role} />
    </>
  );
}
