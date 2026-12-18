"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import clsx from "clsx";
import "leaflet/dist/leaflet.css";
import type { Map as LMap, LayerGroup } from "leaflet";
import { Radio } from "lucide-react";
import { supabase } from "@/lib/supabase";
import { useI18n, pickName } from "@/lib/i18n";
import { useMasterData } from "@/lib/data";
import { loadPlans, loadVisits, type DashVisit } from "@/lib/dashboard";
import { fmtTime, kuwaitDate, minutesBetween } from "@/lib/dates";
import { colorFor } from "@/lib/colors";
import type { Plan } from "@/lib/types";
import { Card } from "@/components/ui";

const KUWAIT: [number, number] = [29.3117, 47.9774];

export default function LiveMap() {
  const { t, lang } = useI18n();
  const { data: md } = useMasterData(true);
  const [date, setDate] = useState(kuwaitDate());
  const [visits, setVisits] = useState<DashVisit[]>([]);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [focus, setFocus] = useState<string>("all");
  const mapEl = useRef<HTMLDivElement>(null);
  const mapRef = useRef<LMap | null>(null);
  const layerRef = useRef<LayerGroup | null>(null);
  const LRef = useRef<typeof import("leaflet") | null>(null);

  const reload = useCallback(async () => {
    const [v, p] = await Promise.all([loadVisits(date, date), loadPlans(date, date)]);
    setVisits([...v].sort((a, b) => a.checkin_at.localeCompare(b.checkin_at)));
    setPlans(p);
  }, [date]);
  useEffect(() => { reload(); }, [reload]);
  useEffect(() => {
    const ch = supabase.channel("live-map").on("postgres_changes", { event: "*", schema: "public", table: "visits" }, () => setTimeout(reload, 1500)).subscribe();
    return () => { supabase.removeChannel(ch); };
  }, [reload]);

  // init map once
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const L = (await import("leaflet")).default;
      if (cancelled || !mapEl.current || mapRef.current) return;
      LRef.current = L;
      const map = L.map(mapEl.current, { zoomControl: true }).setView(KUWAIT, 10);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "© OpenStreetMap" }).addTo(map);
      mapRef.current = map;
      layerRef.current = L.layerGroup().addTo(map);
      setTimeout(() => map.invalidateSize(), 200);
    })();
    return () => { cancelled = true; mapRef.current?.remove(); mapRef.current = null; };
  }, []);

  const salesmanIds = useMemo(() => [...new Set([...visits.map((v) => v.salesman_id), ...plans.map((p) => p.salesman_id)])].sort(), [visits, plans]);
  const names = useMemo(() => new Map(visits.map((v) => [v.salesman_id, v.profiles?.full_name ?? "—"])), [visits]);
  const branchById = useMemo(() => new Map(md?.branches.map((b) => [b.id, b]) ?? []), [md]);
  const chainById = useMemo(() => new Map(md?.chains.map((c) => [c.id, c]) ?? []), [md]);

  // draw
  useEffect(() => {
    const L = LRef.current, layer = layerRef.current, map = mapRef.current;
    if (!L || !layer || !map || !md) return;
    layer.clearLayers();
    const pts: [number, number][] = [];
    const shown = focus === "all" ? salesmanIds : [focus];
    const doneKey = new Set(visits.map((v) => `${v.salesman_id}|${v.branch_id}`));

    // planned but not yet visited: hollow markers
    plans.filter((p) => shown.includes(p.salesman_id) && !doneKey.has(`${p.salesman_id}|${p.branch_id}`)).forEach((p) => {
      const b = branchById.get(p.branch_id);
      if (!b || b.lat == null || b.lng == null) return;
      L.circleMarker([b.lat, b.lng], { radius: 8, color: colorFor(salesmanIds, p.salesman_id), weight: 2, dashArray: "3 3", fillOpacity: 0.05 })
        .bindPopup(`<b>${pickName(lang, b)}</b><br>${t("planned")} · ${names.get(p.salesman_id) ?? ""}`).addTo(layer);
      pts.push([b.lat, b.lng]);
    });

    for (const sid of shown) {
      const vs = visits.filter((v) => v.salesman_id === sid && v.checkin_lat != null && v.checkin_lng != null);
      const color = colorFor(salesmanIds, sid);
      const line = vs.map((v) => [v.checkin_lat!, v.checkin_lng!] as [number, number]);
      if (line.length > 1) L.polyline(line, { color, weight: 3, opacity: 0.6, dashArray: "6 6" }).addTo(layer);
      vs.forEach((v, i) => {
        const b = branchById.get(v.branch_id);
        const c = b && chainById.get(b.chain_id);
        const stock = v.stock_checks.map((s) => {
          const p = md.products.find((x) => x.id === s.product_id);
          const col = s.status === "available" ? "#059669" : s.status === "low" ? "#d97706" : "#dc2626";
          return `<span style="color:${col};font-weight:700">${p ? pickName(lang, p) : ""}: ${t(s.status === "available" ? "available" : s.status === "low" ? "low" : "outOfStock")}${s.shelf_packs != null ? ` (${s.shelf_packs} ${t("packs")})` : ""}</span>`;
        }).join("<br>");
        const icon = L.divIcon({
          className: "",
          html: `<div style="background:${color};color:#fff;width:28px;height:28px;border-radius:50%;display:grid;place-items:center;font:700 12px system-ui;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,.3)">${i + 1}</div>`,
          iconSize: [28, 28], iconAnchor: [14, 14],
        });
        L.marker([v.checkin_lat!, v.checkin_lng!], { icon })
          .bindPopup(`<b>${b ? pickName(lang, b) : ""}</b><br><span style="color:#64748b">${c ? pickName(lang, c) : ""}</span><br>${v.profiles?.full_name ?? ""} · ${fmtTime(v.checkin_at, lang)}–${v.checkout_at ? fmtTime(v.checkout_at, lang) : ""} (${minutesBetween(v.checkin_at, v.checkout_at)} ${t("min")})<br>${stock}<br>📷 ${v.visit_photos.length}`)
          .addTo(layer);
        pts.push([v.checkin_lat!, v.checkin_lng!]);
      });
    }
    if (pts.length) map.fitBounds(L.latLngBounds(pts).pad(0.2), { maxZoom: 14 });
  }, [visits, plans, focus, md, salesmanIds, names, branchById, chainById, lang, t]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="me-auto text-2xl font-bold">{t("liveMap")}</h1>
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-600"><Radio className="h-4 w-4 animate-pulse" />{t("live")}</span>
        <input type="date" value={date} onChange={(e) => setDate(e.target.value)} className="h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm" />
      </div>
      <div className="grid gap-4 lg:grid-cols-4">
        <Card className="overflow-hidden lg:col-span-3">
          <div ref={mapEl} className="h-[65vh] min-h-[420px] w-full" />
        </Card>
        <Card className="max-h-[65vh] overflow-y-auto p-4">
          <h2 className="mb-3 font-bold">{t("timeline")}</h2>
          <button onClick={() => setFocus("all")} className={clsx("mb-2 h-8 rounded-lg px-3 text-xs font-bold", focus === "all" ? "bg-ink text-white" : "bg-slate-100")}>{t("allSalesmen")}</button>
          <div className="space-y-4">
            {salesmanIds.map((sid) => {
              const vs = visits.filter((v) => v.salesman_id === sid);
              const planned = plans.filter((p) => p.salesman_id === sid).length;
              return (
                <div key={sid}>
                  <button onClick={() => setFocus(sid)} className={clsx("mb-1.5 flex w-full items-center gap-2 rounded-lg p-1.5 text-start", focus === sid && "bg-slate-100")}>
                    <span className="h-3 w-3 rounded-full" style={{ background: colorFor(salesmanIds, sid) }} />
                    <span className="flex-1 text-sm font-bold">{names.get(sid) ?? "—"}</span>
                    <span className="tabular text-xs text-slate-500">{vs.length}{planned ? `/${planned}` : ""}</span>
                  </button>
                  <ol className="ms-3 space-y-1 border-s-2 border-slate-100 ps-3">
                    {vs.map((v) => {
                      const b = branchById.get(v.branch_id);
                      const oos = v.stock_checks.some((s) => s.status === "out_of_stock");
                      return (
                        <li key={v.id} className="text-xs">
                          <span className="tabular font-bold">{fmtTime(v.checkin_at, lang)}</span> · {b ? pickName(lang, b) : ""}
                          {oos && <span className="ms-1 font-bold text-red-600">●</span>}
                          <span className="text-slate-400"> ({minutesBetween(v.checkin_at, v.checkout_at)} {t("min")})</span>
                        </li>
                      );
                    })}
                  </ol>
                </div>
              );
            })}
            {!salesmanIds.length && <p className="text-sm text-slate-400">{t("noVisits")}</p>}
          </div>
        </Card>
      </div>
    </div>
  );
}
