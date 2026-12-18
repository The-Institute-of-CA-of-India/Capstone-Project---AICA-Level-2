"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { FullScreenLoader } from "@/components/ui";

export default function Home() {
  const { session, profile, loading } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (loading) return;
    if (!session) router.replace("/login");
    else if (profile?.role === "director" || profile?.role === "viewer") router.replace("/admin");
    else if (profile) router.replace("/app");
  }, [loading, session, profile, router]);
  return <FullScreenLoader />;
}
