export const TZ = "Asia/Kuwait";

/** YYYY-MM-DD in Kuwait time. */
export const kuwaitDate = (d: Date = new Date()) =>
  new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" }).format(d);

export const addDays = (ymd: string, n: number) => {
  const d = new Date(ymd + "T12:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
};

export const fmtTime = (iso: string, lang: "en" | "ar" = "en") =>
  new Date(iso).toLocaleTimeString(lang === "ar" ? "ar-KW" : "en-GB", { timeZone: TZ, hour: "2-digit", minute: "2-digit" });

export const fmtDateTime = (iso: string, lang: "en" | "ar" = "en") =>
  new Date(iso).toLocaleString(lang === "ar" ? "ar-KW" : "en-GB", {
    timeZone: TZ, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
  });

export const minutesBetween = (a: string, b: string | null) =>
  b ? Math.max(0, Math.round((new Date(b).getTime() - new Date(a).getTime()) / 60000)) : null;

export const WEEKDAY_KEYS = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"] as const;
/** 0 = Sunday, in Kuwait time. */
export const weekdayOf = (ymd: string) => new Date(ymd + "T12:00:00Z").getUTCDay();
export const daysBetween = (a: string, b: string) =>
  Math.round((new Date(b + "T12:00:00Z").getTime() - new Date(a + "T12:00:00Z").getTime()) / 86400000);
