"use client";
import { useI18n } from "@/lib/i18n";

export function LangToggle({ dark }: { dark?: boolean }) {
  const { lang, setLang } = useI18n();
  return (
    <button
      onClick={() => setLang(lang === "en" ? "ar" : "en")}
      className={`h-9 rounded-full px-3 text-sm font-bold ${dark ? "bg-white/15 text-white" : "bg-slate-100 text-slate-700"}`}
      aria-label="Switch language"
    >
      {lang === "en" ? "عربي" : "EN"}
    </button>
  );
}
