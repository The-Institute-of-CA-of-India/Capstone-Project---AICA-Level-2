"""Daily / weekly / monthly reports in DOCX, PDF, XLSX and CSV built from stored data."""
from __future__ import annotations

import csv
import tempfile
from datetime import date, datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .analytics import Analytics, Period, fmt_duration  # noqa: E402
from .config import APP_NAME, APP_TAGLINE, APP_VERSION  # noqa: E402
from .database import Database  # noqa: E402
from .logger import get_logger  # noqa: E402

log = get_logger("reports")

BRAND = "#6D28D9"
BRAND2 = "#0891B2"
KIND_COLORS = {"productive": "#10B981", "neutral": "#3B82F6", "entertainment": "#EC4899", "idle": "#94A3B8"}
SECTION_TITLES = [
    "Executive Summary", "Total Active Computer Usage", "Application-wise Usage", "Average Session Duration",
    "Most Frequently Used Application", "Longest Application Session", "Idle Time Analysis",
    "Application Switching Analysis", "Productivity Classification", "Hourly Activity Analysis",
    "Reminder Statistics", "Observations and Recommendations",
]


def hm(sec: float) -> str:
    return fmt_duration(sec, short=True)


def pct(x: float | None) -> str:
    return "—" if x is None else f"{x:+.0f}%"


class ReportGenerator:
    def __init__(self, db: Database, analytics: Analytics, settings, paths, gamification=None, person=None):
        self.db = db
        self.analytics = analytics
        self.settings = settings
        self.paths = paths
        self.gamification = gamification
        self.person = person  # callable returning person details dict

    # data
    def period_for(self, kind: str, anchor: date) -> Period:
        return {"daily": Period.day, "weekly": Period.week_of, "monthly": Period.month_of}[kind](anchor)

    def collect(self, kind: str, anchor: date, include_titles: bool = True, include_person: bool = True) -> dict:
        a = self.analytics
        p = self.period_for(kind, anchor)
        prev = p.previous()
        s = a.summary(p)
        data = {
            "kind": kind, "period": p, "previous": prev, "summary": s, "prev_summary": a.summary(prev),
            "apps": a.app_usage(p, limit=25), "sites": a.site_usage(p, limit=15),
            "categories": a.category_breakdown(p), "hourly": a.hourly(p),
            "daily": a.daily_series(p if kind != "daily" else Period.last_n(7, anchor)),
            "reminders": a.reminder_stats(p), "focus": a.focus_stats(p), "score": a.productivity_score(p),
            "compare": a.compare(p, prev), "long_sessions": a.long_sessions(p, 45),
            "chatgpt": a.chatgpt(p), "browser_time": a.browser_time(p),
            "activity": a.activity_summary(p) if include_titles and self.settings.get("collect_titles") else [],
            "insights": a.insights(anchor) if kind == "daily" else [],
            "narrative": a.narrative(p), "idle_reasons": a.idle_reasons(p),
            "generated": datetime.now(),
            "device_id": self.settings.device_id,
        }
        data["switch_hours"] = self._switches_by_hour(p)
        data["person"] = None
        profile = self.settings.get("profile") or {}
        if include_person and profile.get("show_in_reports", True) and self.person:
            try:
                det = self.person()
                data["person"] = {
                    "Name": profile.get("nickname") or det.get("full_name") or det.get("username"),
                    "Role": profile.get("role") or "—", "WorkPulse account": det.get("wp_user") or "—",
                    "Windows user": det.get("username"),
                    "Computer": det.get("computer"), "Operating system": f"{det.get('os')} {det.get('os_version')}".strip(),
                }
            except Exception:
                log.exception("person details unavailable for report")
        if kind != "daily":
            data["monthly_top"] = a.monthly_top_apps(3) if kind == "monthly" else []
        data["recommendations"] = self._recommendations(data)
        return data

    def _switches_by_hour(self, p: Period) -> list[int]:
        counts = [0] * 24
        for r in self.db.query("SELECT end_ts FROM activity_sessions WHERE end_reason='switch' AND day BETWEEN ? AND ?",
                               p.args):
            counts[datetime.fromtimestamp(r["end_ts"]).hour] += 1
        return counts

    def _recommendations(self, d: dict) -> list[str]:
        s, rec = d["summary"], []
        if not s["active"]:
            return ["No activity was recorded in this period. Confirm monitoring was running and not paused."]
        tracked = s["active"] + s["idle"]
        hours = max(s["active"] / 3600, 0.1)
        if s["productivity_ratio"] < 50:
            rec.append("Less than half of application time was in productive categories. Review category "
                       "assignments and consider scheduling focus blocks for core tasks.")
        else:
            rec.append(f"{s['productivity_ratio']:.0f}% of application time was in productive categories — keep "
                       "protecting the hours where this happens.")
        if s["switches"] / hours > 40:
            rec.append(f"Application switching averaged {s['switches'] / hours:.0f} per active hour. Batching email "
                       "and chat checks into fixed slots can reduce context switching.")
        if tracked and s["idle"] / tracked > 0.25:
            rec.append(f"Idle time made up {s['idle'] / tracked * 100:.0f}% of tracked time. If this reflects meetings "
                       "or offline work, consider pausing monitoring during those periods for cleaner data.")
        if d["focus"]["sessions"] == 0:
            rec.append("No focus sessions were run. Try at least one 25-minute focus session per day.")
        elif d["focus"]["completion_rate"] < 60:
            rec.append(f"Only {d['focus']['completion_rate']:.0f}% of focus sessions were completed; shorter sessions "
                       "may be easier to finish.")
        if s["entertainment"] > 3600 * d["period"].days:
            rec.append("Entertainment usage averaged more than one hour per day; consider setting a daily limit in Goals.")
        if d["long_sessions"]:
            ls = d["long_sessions"][0]
            rec.append(f"Longest stretch was {ls['app_name']} for {hm(ls['duration'])}. Regular short breaks "
                       "(e.g. every 50 minutes) help sustain concentration.")
        rec.append("Note: these figures describe time spent in applications. They do not measure work output or quality.")
        return rec

    # charts
    def _charts(self, d: dict, folder: Path) -> dict[str, Path]:
        plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                             "axes.edgecolor": "#CBD5E1", "axes.labelcolor": "#334155",
                             "xtick.color": "#475569", "ytick.color": "#475569"})
        out: dict[str, Path] = {}
        apps = d["apps"][:10]
        if apps:
            fig, ax = plt.subplots(figsize=(7.2, 3.4), dpi=150)
            names = [a["app_name"][:26] for a in apps][::-1]
            vals = [a["total"] / 3600 for a in apps][::-1]
            bars = ax.barh(names, vals, color=BRAND, height=0.6)
            for b, a in zip(bars, apps[::-1]):
                ax.text(b.get_width(), b.get_y() + b.get_height() / 2, "  " + hm(a["total"]), va="center", fontsize=8)
            ax.set_xlabel("Hours")
            ax.set_title("Top applications by active time", loc="left", fontweight="bold")
            fig.tight_layout()
            out["apps"] = folder / "apps.png"
            fig.savefig(out["apps"])
            plt.close(fig)
        kinds = {k: d["summary"][k] for k in ("productive", "neutral", "entertainment")}
        kinds["idle"] = d["summary"]["idle"]
        if sum(kinds.values()) > 0:
            fig, ax = plt.subplots(figsize=(4.2, 3.2), dpi=150)
            items = [(k, v) for k, v in kinds.items() if v > 0]
            ax.pie([v for _, v in items], labels=[f"{k.title()}\n{hm(v)}" for k, v in items],
                   colors=[KIND_COLORS[k] for k, _ in items], startangle=90,
                   wedgeprops={"width": 0.38, "edgecolor": "white"}, textprops={"fontsize": 8})
            ax.set_title("Time distribution", fontweight="bold")
            fig.tight_layout()
            out["kinds"] = folder / "kinds.png"
            fig.savefig(out["kinds"])
            plt.close(fig)
        hours = d["hourly"]
        if any(h["active"] or h["idle"] for h in hours):
            fig, ax = plt.subplots(figsize=(7.2, 2.8), dpi=150)
            x = list(range(24))
            bottom = [0.0] * 24
            for k in ("productive", "neutral", "entertainment", "idle"):
                vals = [h[k] / 60 for h in hours]
                ax.bar(x, vals, bottom=bottom, color=KIND_COLORS[k], label=k.title(), width=0.75)
                bottom = [b + v for b, v in zip(bottom, vals)]
            ax.set_xticks(x)
            ax.set_xticklabels([f"{h:02d}" for h in x], fontsize=7)
            ax.set_ylabel("Minutes")
            ax.set_title("Hourly activity", loc="left", fontweight="bold")
            ax.legend(ncol=4, fontsize=7, frameon=False, loc="upper left")
            fig.tight_layout()
            out["hourly"] = folder / "hourly.png"
            fig.savefig(out["hourly"])
            plt.close(fig)
        daily = d["daily"]
        if any(x["active"] for x in daily):
            fig, ax = plt.subplots(figsize=(7.2, 2.8), dpi=150)
            labels = [datetime.strptime(x["day"], "%Y-%m-%d").strftime("%d %b") for x in daily]
            bottom = [0.0] * len(daily)
            for k in ("productive", "neutral", "entertainment"):
                vals = [x[k] / 3600 for x in daily]
                ax.bar(labels, vals, bottom=bottom, color=KIND_COLORS[k], label=k.title(), width=0.7)
                bottom = [b + v for b, v in zip(bottom, vals)]
            ax.set_ylabel("Hours")
            ax.set_title("Daily trend", loc="left", fontweight="bold")
            ax.legend(ncol=3, fontsize=7, frameon=False)
            if len(labels) > 10:
                ax.set_xticks(range(0, len(labels), max(1, len(labels) // 10)))
            plt.setp(ax.get_xticklabels(), fontsize=7, rotation=0)
            fig.tight_layout()
            out["daily"] = folder / "daily.png"
            fig.savefig(out["daily"])
            plt.close(fig)
        return out

    # sections as neutral data
    def _sections(self, d: dict) -> list[dict]:
        """Every report section as paragraphs + tables (+ chart key) shared by DOCX and PDF."""
        s, p, prev = d["summary"], d["period"], d["prev_summary"]
        tracked = s["active"] + s["idle"]
        days = max(1, s["active_days"])
        top = s["top_app"]
        sec: list[dict] = []
        exec_lines = [
            f"During {p.label}, WorkPulse recorded {hm(s['active'])} of active computer usage across "
            f"{s['apps']} application(s) and {s['sessions']} foreground session(s).",
            f"{s['productivity_ratio']:.0f}% of application time was spent in productive categories. "
            f"The daily productivity score was {d['score']['score']:.0f}/100 (grade {d['score']['grade']}).",
        ]
        if top:
            exec_lines.append(f"The most-used application was {top['app_name']} ({hm(top['secs'])}).")
        if prev["active"]:
            ch = (s["active"] - prev["active"]) / prev["active"] * 100
            exec_lines.append(f"Active time changed {ch:+.0f}% compared with the previous period ({hm(prev['active'])}).")
        kpi = [["Metric", "Value"],
               ["Active usage", hm(s["active"])], ["Productive", hm(s["productive"])],
               ["Neutral", hm(s["neutral"])], ["Entertainment", hm(s["entertainment"])],
               ["Idle", hm(s["idle"])], ["Locked", hm(s["locked"])],
               ["Productivity ratio", f"{s['productivity_ratio']:.1f}%"],
               ["Productivity score", f"{d['score']['score']:.0f}/100"],
               ["Focus sessions (completed)", f"{d['focus']['sessions']} ({d['focus']['completed']})"]]
        if d["kind"] != "daily":
            exec_lines += ["Automatic summary:"] + ["• " + x for x in d.get("narrative", [])]
        sec.append({"title": SECTION_TITLES[0], "paras": exec_lines, "tables": [kpi], "chart": "kinds"})

        first = datetime.fromtimestamp(s["first_ts"]).strftime("%d %b %H:%M") if s["first_ts"] else "—"
        last = datetime.fromtimestamp(s["last_ts"]).strftime("%d %b %H:%M") if s["last_ts"] else "—"
        usage = [["Measure", "Value"], ["Total active usage", fmt_duration(s["active"])],
                 ["Days with activity", str(s["active_days"])],
                 ["Average per active day", hm(s["active"] / days)],
                 ["First activity", first], ["Last activity", last],
                 ["Browser foreground time", hm(d["browser_time"])],
                 ["ChatGPT (browser + app foreground)", f"{hm(d['chatgpt']['total'])} over {d['chatgpt']['visits']} visit(s)"]]
        sec.append({"title": SECTION_TITLES[1], "tables": [usage], "chart": "daily" if d["kind"] != "daily" else None,
                    "paras": ["Active usage counts only time an application was in the foreground while the user was "
                              "interacting with the computer. Idle, locked and paused time are excluded. ChatGPT time "
                              "is browser/app foreground time, not conversation time."]})

        apps_tbl = [["Application", "Category", "Total", "Sessions", "Avg session", "Share"]]
        for r in d["apps"]:
            apps_tbl.append([r["app_name"], r["category"], hm(r["total"]), str(r["sessions"]), hm(r["avg"]),
                             f"{r['share']:.1f}%"])
        paras = [] if d["apps"] else ["No application usage recorded."]
        tables = [apps_tbl]
        if d["sites"]:
            site_tbl = [["Website (domain)", "Total", "Visits", "Avg visit", "Category"]]
            for r in d["sites"]:
                site_tbl.append([r["site"], hm(r["total"]), str(r["visits"]), hm(r["avg"]), r["category"]])
            tables.append(site_tbl)
            paras.append("Websites are identified from browser window metadata or the optional browser extension "
                         "(domain only).")
        if d["activity"]:
            paras.append("High-level activity (from window titles):")
            paras.extend("• " + line for line in d["activity"])
        sec.append({"title": SECTION_TITLES[2], "tables": tables, "paras": paras, "chart": "apps"})

        avg_tbl = [["Application", "Sessions", "Average", "Longest"]]
        for r in sorted(d["apps"], key=lambda r: -(r["avg"] or 0))[:12]:
            avg_tbl.append([r["app_name"], str(r["sessions"]), hm(r["avg"]), hm(r["longest"])])
        sec.append({"title": SECTION_TITLES[3],
                    "paras": [f"Average foreground session across all applications: {fmt_duration(s['avg_session'])}."],
                    "tables": [avg_tbl]})

        mo = s["most_opened"]
        sec.append({"title": SECTION_TITLES[4], "paras": [
            f"By total time: {top['app_name']} ({hm(top['secs'])}, {top['n']} sessions)." if top else "No data.",
            f"By number of sessions: {mo['app_name']} ({mo['n']} sessions)." if mo else ""], "tables": []})

        lg = s["longest"]
        long_tbl = [["Application", "Start", "Duration"]]
        for r in d["long_sessions"][:8]:
            long_tbl.append([r["app_name"], datetime.fromtimestamp(r["start_ts"]).strftime("%d %b %H:%M"),
                             hm(r["duration"])])
        sec.append({"title": SECTION_TITLES[5], "paras": [
            f"The longest continuous session was {lg['app_name']} for {fmt_duration(lg['duration'])}, starting "
            f"{datetime.fromtimestamp(lg['start_ts']).strftime('%d %b at %H:%M')}." if lg else "No sessions recorded."],
            "tables": [long_tbl] if len(long_tbl) > 1 else []})

        idle_share = s["idle"] / tracked * 100 if tracked else 0
        sec.append({"title": SECTION_TITLES[6], "paras": [
            f"Idle time (no keyboard/mouse input beyond the {int(self.settings.get('idle_threshold'))}-second threshold): "
            f"{fmt_duration(s['idle'])}, {idle_share:.0f}% of tracked time. Locked time: {fmt_duration(s['locked'])}. "
            f"Paused monitoring: {fmt_duration(s['paused'])}."],
            "tables": [[["What the user was doing while away", "Times", "Duration"]] +
                       [[r["reason"], str(r["n"]), hm(r["secs"])] for r in d.get("idle_reasons", [])]]
            if d.get("idle_reasons") else []})

        hours = max(s["active"] / 3600, 0.01)
        sh = d["switch_hours"]
        peak = max(range(24), key=lambda h: sh[h]) if any(sh) else None
        sec.append({"title": SECTION_TITLES[7], "paras": [
            f"{s['switches']} application switches ({s['switches'] / hours:.1f} per active hour). "
            f"{s['launches']} distinct application launches were observed.",
            f"Peak switching hour: {peak:02d}:00–{peak:02d}:59 ({sh[peak]} switches)." if peak is not None else ""],
            "tables": []})

        cat_tbl = [["Category", "Type", "Time", "Share"]]
        tot = sum(c["secs"] or 0 for c in d["categories"]) or 1
        for c in d["categories"]:
            cat_tbl.append([c["name"], c["kind"].title(), hm(c["secs"]), f"{(c['secs'] or 0) / tot * 100:.1f}%"])
        sec.append({"title": SECTION_TITLES[8], "tables": [cat_tbl], "paras": [
            "Productivity Ratio = Productive usage ÷ Total active usage × 100 = "
            f"{s['productivity_ratio']:.1f}%.", *d["score"]["explanation"]]})

        hour_tbl = [["Hour", "Productive", "Neutral", "Entertainment", "Idle"]]
        for h in d["hourly"]:
            if h["active"] or h["idle"]:
                hour_tbl.append([f"{h['hour']:02d}:00", hm(h["productive"]), hm(h["neutral"]),
                                 hm(h["entertainment"]), hm(h["idle"])])
        sec.append({"title": SECTION_TITLES[9], "tables": [hour_tbl] if len(hour_tbl) > 1 else [],
                    "chart": "hourly", "paras": [] if len(hour_tbl) > 1 else ["No hourly data."]})

        r = d["reminders"]
        rem_tbl = [["Measure", "Value"], ["Reminders triggered", str(r["total"])], ["Shown", str(r["shown"])],
                   ["Acknowledged", f"{r['acknowledged']} ({r['ack_rate']:.0f}%)"],
                   ["Suppressed (one already on screen)", str(r["suppressed"])]]
        for k, n in r["by_kind"].items():
            rem_tbl.append([f"Type: {k}", str(n)])
        for a in r["by_app"][:5]:
            rem_tbl.append([f"App: {a['app_name']}", str(a["n"])])
        sec.append({"title": SECTION_TITLES[10], "tables": [rem_tbl], "paras": []})

        obs = [f"{e} {t}" for e, t, _lvl in d["insights"]]
        sec.append({"title": SECTION_TITLES[11], "paras": obs + ["Recommendations:"] +
                    ["• " + x for x in d["recommendations"]], "tables": []})

        if d["kind"] != "daily":
            c = d["compare"]
            cmp_tbl = [["Measure", "This period", "Previous", "Change"]]
            for key, label in (("active", "Active"), ("productive", "Productive"), ("entertainment", "Entertainment"),
                               ("idle", "Idle")):
                cmp_tbl.append([label, hm(c[key]["current"]), hm(c[key]["previous"]), pct(c[key]["pct"])])
            cmp_tbl.append(["Sessions", str(c["sessions"]["current"]), str(c["sessions"]["previous"]),
                            pct(c["sessions"]["pct"])])
            cmp_tbl.append(["Productivity ratio", f"{c['productivity_ratio']['current']:.0f}%",
                            f"{c['productivity_ratio']['previous']:.0f}%",
                            f"{c['productivity_ratio']['change']:+.0f} pts"])
            day_tbl = [["Day", "Active", "Productive", "Entertainment", "Idle"]]
            for x in d["daily"]:
                day_tbl.append([datetime.strptime(x["day"], "%Y-%m-%d").strftime("%a %d %b"), hm(x["active"]),
                                hm(x["productive"]), hm(x["entertainment"]), hm(x["idle"])])
            tables = [cmp_tbl, day_tbl]
            if d.get("monthly_top"):
                mt = [["Month", "Most-used app", "App time", "Total active"]]
                for m in d["monthly_top"]:
                    mt.append([m["month"], m["app"], hm(m["app_seconds"]), hm(m["total"])])
                tables.append(mt)
            sec.append({"title": "Comparative Analysis and Trends", "tables": tables, "chart": "daily",
                        "paras": [f"Compared with {d['previous'].label}."]})
        return sec

    # renderers
    def generate(self, kind: str, anchor: date, formats: list[str], out_dir: Path | None = None,
                 include_titles: bool = True, include_person: bool = True, sample_label: str = "") -> list[Path]:
        out_dir = Path(out_dir or self.paths.reports_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        d = self.collect(kind, anchor, include_titles, include_person)
        d["sample_label"] = sample_label
        stem = f"WorkPulse_{kind.title()}_{d['period'].start.strftime('%Y%m%d')}"
        if d["period"].days > 1:
            stem += f"-{d['period'].end.strftime('%Y%m%d')}"
        stem += f"_{datetime.now().strftime('%H%M%S')}"
        results: list[Path] = []
        with tempfile.TemporaryDirectory() as tmp:
            charts = self._charts(d, Path(tmp)) if {"docx", "pdf"} & set(formats) else {}
            sections = self._sections(d)
            if "docx" in formats:
                results.append(self._docx(d, sections, charts, out_dir / f"{stem}.docx"))
            if "pdf" in formats:
                results.append(self._pdf(d, sections, charts, out_dir / f"{stem}.pdf"))
        if "xlsx" in formats:
            results.append(self._xlsx(d, out_dir / f"{stem}.xlsx"))
        if "csv" in formats:
            results.extend(self._csv(d, out_dir, stem))
        self.db.audit("report_generated", f"{kind} {d['period'].label}: {', '.join(p.name for p in results)}")
        log.info("Generated %s", [p.name for p in results])
        return results

    def _title(self, d: dict) -> str:
        return f"{APP_NAME} {d['kind'].title()} Activity Report"

    def _docx(self, d, sections, charts, path: Path) -> Path:
        from docx import Document
        from docx.enum.table import WD_TABLE_ALIGNMENT
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Cm, Pt, RGBColor

        doc = Document()
        sect = doc.sections[0]
        sect.left_margin = sect.right_margin = Cm(2)
        sect.top_margin = sect.bottom_margin = Cm(2)
        style = doc.styles["Normal"]
        style.font.name = "Calibri"
        style.font.size = Pt(10.5)
        for lvl, size in ((1, 15), (2, 12)):
            hs = doc.styles[f"Heading {lvl}"]
            hs.font.color.rgb = RGBColor(0x6D, 0x28, 0xD9) if lvl == 1 else RGBColor(0x08, 0x91, 0xB2)
            hs.font.size = Pt(size)

        def add_field(par, instr):
            run = par.add_run()
            for tag, text in (("begin", None), (None, instr), ("separate", None), ("end", None)):
                if tag:
                    el = OxmlElement("w:fldChar")
                    el.set(qn("w:fldCharType"), tag)
                else:
                    el = OxmlElement("w:instrText")
                    el.set(qn("xml:space"), "preserve")
                    el.text = text
                run._r.append(el)

        hp = sect.header.paragraphs[0]
        hp.text = f"{APP_NAME} · {APP_TAGLINE}    |    {d['period'].label}"
        hp.runs[0].font.size = Pt(8)
        hp.runs[0].font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
        fp = sect.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = fp.add_run(f"Generated {d['generated'].strftime('%d %b %Y %H:%M')}  ·  Page ")
        r.font.size = Pt(8)
        add_field(fp, "PAGE")
        fp.add_run(" of ").font.size = Pt(8)
        add_field(fp, "NUMPAGES")

        t = doc.add_paragraph()
        run = t.add_run(self._title(d))
        run.bold = True
        run.font.size = Pt(22)
        run.font.color.rgb = RGBColor(0x6D, 0x28, 0xD9)
        sub = doc.add_paragraph()
        sr = sub.add_run(f"{d['period'].label}   ·   Report generated {d['generated'].strftime('%d %B %Y, %H:%M')}")
        sr.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
        if d.get("sample_label"):
            w = doc.add_paragraph().add_run(d["sample_label"])
            w.bold = True
            w.font.color.rgb = RGBColor(0xDC, 0x26, 0x26)

        def shade(cell, hex_color):
            tcPr = cell._tc.get_or_add_tcPr()
            shd = OxmlElement("w:shd")
            shd.set(qn("w:val"), "clear")
            shd.set(qn("w:color"), "auto")
            shd.set(qn("w:fill"), hex_color)
            tcPr.append(shd)

        def table(rows):
            tb = doc.add_table(rows=len(rows), cols=len(rows[0]))
            tb.style = "Table Grid"
            tb.alignment = WD_TABLE_ALIGNMENT.CENTER
            for i, row in enumerate(rows):
                for j, val in enumerate(row):
                    cell = tb.cell(i, j)
                    cell.text = str(val)
                    para = cell.paragraphs[0]
                    for rr in para.runs:
                        rr.font.size = Pt(9)
                        if i == 0:
                            rr.bold = True
                            rr.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                    if i == 0:
                        shade(cell, "6D28D9")
                    elif i % 2 == 0:
                        shade(cell, "F3F0FF")
            doc.add_paragraph()

        if d.get("person"):
            doc.add_heading("Prepared for", level=2)
            table([["Field", "Detail"]] + [[k, str(v)] for k, v in d["person"].items()])

        for i, s in enumerate(sections, 1):
            doc.add_heading(f"{i}. {s['title']}", level=1)
            for ptxt in s.get("paras", []):
                if ptxt:
                    doc.add_paragraph(ptxt)
            for tb in s.get("tables", []):
                if len(tb) > 1:
                    table(tb)
            ck = s.get("chart")
            if ck and ck in charts:
                doc.add_picture(str(charts[ck]), width=Cm(16 if ck != "kinds" else 10))
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER

        note = doc.add_paragraph()
        nr = note.add_run(f"{APP_NAME} {APP_VERSION} · Device {d['device_id'][:8]} · Privacy: no keystrokes, clipboard, "
                          "screenshots or document contents are collected.")
        nr.italic = True
        nr.font.size = Pt(8)
        doc.save(path)
        return path

    def _pdf(self, d, sections, charts, path: Path) -> Path:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.pdfgen import canvas as rl_canvas
        from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
        from xml.sax.saxutils import escape as _esc
        import re as _re
        _emoji = _re.compile("[\U00010000-\U0010FFFF\u2600-\u27BF\uFE0F\u2139\u200d]")

        def escape(text):  # base PDF fonts have no emoji glyphs
            return _esc(_emoji.sub("", str(text)).strip())

        styles = getSampleStyleSheet()
        h1 = ParagraphStyle("h1", parent=styles["Heading1"], textColor=colors.HexColor(BRAND), fontSize=14,
                            spaceBefore=12, spaceAfter=6)
        body = ParagraphStyle("b", parent=styles["BodyText"], fontSize=9.5, leading=13)
        title = ParagraphStyle("t", parent=styles["Title"], textColor=colors.HexColor(BRAND), fontSize=22,
                               alignment=0)
        gen = d["generated"].strftime("%d %b %Y %H:%M")
        label = d["period"].label

        class NumberedCanvas(rl_canvas.Canvas):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                self._saved = []

            def showPage(self):
                self._saved.append(dict(self.__dict__))
                self._startPage()

            def save(self):
                total = len(self._saved)
                for state in self._saved:
                    self.__dict__.update(state)
                    self._decorate(total)
                    super().showPage()
                super().save()

            def _decorate(self, total):
                w, h = A4
                self.setFillColor(colors.HexColor(BRAND))
                self.rect(0, h - 0.5 * cm, w, 0.5 * cm, stroke=0, fill=1)
                self.setFillColor(colors.HexColor("#64748B"))
                self.setFont("Helvetica", 7.5)
                self.drawString(2 * cm, h - 1.1 * cm, f"{APP_NAME} · {APP_TAGLINE}")
                self.drawRightString(w - 2 * cm, h - 1.1 * cm, label)
                self.drawString(2 * cm, 1.1 * cm, f"Generated {gen}")
                self.drawRightString(w - 2 * cm, 1.1 * cm, f"Page {self._pageNumber} of {total}")

        def tbl(rows):
            data = [[Paragraph(escape(str(c)), ParagraphStyle("c", fontSize=8, leading=10,
                                                              textColor=colors.white if i == 0 else colors.black))
                     for c in row] for i, row in enumerate(rows)]
            t = Table(data, repeatRows=1, hAlign="LEFT", colWidths=[17 * cm / len(rows[0])] * len(rows[0]))
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(BRAND)),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F0FF")]),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
            return t

        story = [Paragraph(escape(self._title(d)), title),
                 Paragraph(escape(f"{label}  ·  Generated {gen}"), body), Spacer(1, 8)]
        if d.get("sample_label"):
            story.append(Paragraph(f"<font color='#DC2626'><b>{escape(d['sample_label'])}</b></font>", body))
        if d.get("person"):
            story += [Paragraph("Prepared for", h1), tbl([["Field", "Detail"]] +
                                                       [[k, str(v)] for k, v in d["person"].items()])]
        for i, s in enumerate(sections, 1):
            block = [Paragraph(escape(f"{i}. {s['title']}"), h1)]
            for ptxt in s.get("paras", []):
                if ptxt:
                    block.append(Paragraph(escape(ptxt), body))
            tables = [tb for tb in s.get("tables", []) if len(tb) > 1]
            if len(block) == 1 and tables:   # keep a heading with its first table
                block += [Spacer(1, 4), tbl(tables.pop(0)), Spacer(1, 6)]
                story.append(KeepTogether(block))
            else:
                story.append(KeepTogether(block[:3]))
                story.extend(block[3:])
            for tb in tables:
                story += [Spacer(1, 4), tbl(tb), Spacer(1, 6)]
            ck = s.get("chart")
            if ck and ck in charts:
                wcm = 16 if ck != "kinds" else 10
                img = Image(str(charts[ck]))
                ratio = img.imageHeight / img.imageWidth
                img.drawWidth, img.drawHeight = wcm * cm, wcm * cm * ratio
                story += [img, Spacer(1, 6)]
        story.append(Spacer(1, 10))
        story.append(Paragraph(escape(f"{APP_NAME} {APP_VERSION} · Privacy: no keystrokes, clipboard, screenshots or "
                                      "document contents are collected."), body))
        doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                                topMargin=1.8 * cm, bottomMargin=1.8 * cm, title=self._title(d), author=APP_NAME)
        doc.build(story, canvasmaker=NumberedCanvas)
        return path

    def _xlsx(self, d, path: Path) -> Path:
        from openpyxl import Workbook
        from openpyxl.chart import BarChart, Reference
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter

        wb = Workbook()
        head_fill = PatternFill("solid", fgColor="6D28D9")
        head_font = Font(bold=True, color="FFFFFF")

        def sheet(ws, headers, rows, widths=None):
            ws.append(headers)
            for c in ws[1]:
                c.fill, c.font = head_fill, head_font
                c.alignment = Alignment(horizontal="center")
            for r in rows:
                ws.append(r)
            ws.freeze_panes = "A2"
            for i, h in enumerate(headers, 1):
                ws.column_dimensions[get_column_letter(i)].width = (widths or {}).get(i, max(12, len(h) + 4))

        s = d["summary"]
        ws = wb.active
        ws.title = "Summary"
        ws["A1"] = self._title(d)
        ws["A1"].font = Font(bold=True, size=14, color="6D28D9")
        ws["A2"] = f"{d['period'].label} · generated {d['generated'].strftime('%d %b %Y %H:%M')}"
        rows = [("Active (h)", s["active"] / 3600), ("Productive (h)", s["productive"] / 3600),
                ("Neutral (h)", s["neutral"] / 3600), ("Entertainment (h)", s["entertainment"] / 3600),
                ("Idle (h)", s["idle"] / 3600), ("Locked (h)", s["locked"] / 3600),
                ("Sessions", s["sessions"]), ("Switches", s["switches"]), ("Applications", s["apps"]),
                ("Avg session (min)", s["avg_session"] / 60), ("Productivity ratio (%)", s["productivity_ratio"]),
                ("Productivity score", d["score"]["score"]), ("Focus sessions", d["focus"]["sessions"]),
                ("Reminders shown", d["reminders"]["shown"])]
        ws.append([])
        ws.append(["Metric", "Value"])
        for c in ws[4]:
            c.fill, c.font = head_fill, head_font
        for k, v in rows:
            ws.append([k, round(v, 2) if isinstance(v, float) else v])
        ws.column_dimensions["A"].width = 28
        ws.column_dimensions["B"].width = 16

        wa = wb.create_sheet("Applications")
        sheet(wa, ["Application", "Executable", "Category", "Total (min)", "Sessions", "Avg (min)", "Longest (min)",
                   "Share %"],
              [[r["app_name"], r["exe"], r["category"], round(r["total"] / 60, 2), r["sessions"],
                round(r["avg"] / 60, 2), round(r["longest"] / 60, 2), round(r["share"], 2)] for r in d["apps"]],
              {1: 30, 2: 22})
        if d["apps"]:
            ch = BarChart()
            ch.type = "bar"
            ch.title = "Minutes by application"
            ch.add_data(Reference(wa, min_col=4, min_row=1, max_row=min(len(d["apps"]), 15) + 1), titles_from_data=True)
            ch.set_categories(Reference(wa, min_col=1, min_row=2, max_row=min(len(d["apps"]), 15) + 1))
            ch.height, ch.width = 9, 18
            wa.add_chart(ch, "J2")
        sheet(wb.create_sheet("Websites"), ["Domain", "Total (min)", "Visits", "Avg visit (min)", "Category"],
              [[r["site"], round(r["total"] / 60, 2), r["visits"], round(r["avg"] / 60, 2), r["category"]]
               for r in d["sites"]], {1: 30})
        sheet(wb.create_sheet("Hourly"), ["Hour", "Productive (min)", "Neutral (min)", "Entertainment (min)",
                                          "Idle (min)"],
              [[f"{h['hour']:02d}:00", round(h["productive"] / 60, 2), round(h["neutral"] / 60, 2),
                round(h["entertainment"] / 60, 2), round(h["idle"] / 60, 2)] for h in d["hourly"]])
        sheet(wb.create_sheet("Daily"), ["Day", "Active (h)", "Productive (h)", "Neutral (h)", "Entertainment (h)",
                                         "Idle (h)", "Sessions"],
              [[x["day"], round(x["active"] / 3600, 2), round(x["productive"] / 3600, 2),
                round(x["neutral"] / 3600, 2), round(x["entertainment"] / 3600, 2), round(x["idle"] / 3600, 2),
                x["sessions"]] for x in d["daily"]])
        raw = self.analytics.raw_sessions(d["period"])
        if raw:
            sheet(wb.create_sheet("Raw activity"), list(raw[0].keys()), [list(r.values()) for r in raw], {6: 40})
        wb.save(path)
        return path

    def _csv(self, d, out_dir: Path, stem: str) -> list[Path]:
        apps_path = out_dir / f"{stem}_applications.csv"
        with open(apps_path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["application", "executable", "category", "total_seconds", "sessions", "avg_seconds",
                        "longest_seconds", "share_percent"])
            for r in d["apps"]:
                w.writerow([r["app_name"], r["exe"], r["category"], round(r["total"], 1), r["sessions"],
                            round(r["avg"], 1), round(r["longest"], 1), round(r["share"], 2)])
        raw_path = out_dir / f"{stem}_raw.csv"
        raw = self.analytics.raw_sessions(d["period"])
        with open(raw_path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if raw:
                w.writerow(raw[0].keys())
                for r in raw:
                    w.writerow(r.values())
            else:
                w.writerow(["no activity recorded for this period"])
        return [apps_path, raw_path]
