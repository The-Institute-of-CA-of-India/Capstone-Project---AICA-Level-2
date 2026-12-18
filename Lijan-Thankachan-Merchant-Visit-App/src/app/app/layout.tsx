"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { FullScreenLoader } from "@/components/ui";

export default function SalesLayout({ children }: { children: React.ReactNode }) {
  const { session, loading } = useAuth();
  const router = useRouter();
  useEffect(() => { if (!loading && !session) router.replace("/login"); }, [loading, session, router]);
  if (loading || !session) return <FullScreenLoader />;
  return <div className="mx-auto min-h-dvh max-w-md bg-[#f4f6f8]">{children}</div>;
}
