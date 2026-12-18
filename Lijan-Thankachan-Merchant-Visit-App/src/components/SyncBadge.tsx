"use client";
import { useEffect, useState } from "react";
import { CloudOff, CloudUpload, CheckCircle2 } from "lucide-react";
import { getQueue, onQueueChange, syncQueue } from "@/lib/offline";
import { useI18n } from "@/lib/i18n";

/** Shows offline / pending uploads and retries automatically. */
export function SyncBadge() {
  const { t } = useI18n();
  const [online, setOnline] = useState(true);
  const [pending, setPending] = useState(0);

  useEffect(() => {
    const refresh = async () => setPending((await getQueue()).length);
    const tryNow = async () => { await syncQueue(); refresh(); };
    setOnline(navigator.onLine);
    refresh(); tryNow();
    const on = () => { setOnline(true); tryNow(); };
    const off = () => setOnline(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    const unsub = onQueueChange(refresh);
    const timer = setInterval(tryNow, 30000);
    return () => { window.removeEventListener("online", on); window.removeEventListener("offline", off); unsub(); clearInterval(timer); };
  }, []);

  if (!online) return <span className="inline-flex items-center gap-1 rounded-full bg-amber-400/20 px-2.5 py-1 text-xs font-semibold text-amber-100"><CloudOff className="h-3.5 w-3.5" />{t("offline")}{pending ? ` · ${pending}` : ""}</span>;
  if (pending) return <span className="inline-flex items-center gap-1 rounded-full bg-white/15 px-2.5 py-1 text-xs font-semibold text-white"><CloudUpload className="h-3.5 w-3.5 animate-pulse" />{pending} {t("pending")}</span>;
  return <span className="inline-flex items-center gap-1 rounded-full bg-white/10 px-2.5 py-1 text-xs font-medium text-white/80"><CheckCircle2 className="h-3.5 w-3.5" />{t("synced")}</span>;
}
