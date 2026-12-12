export type ReportTable = { title: string; head: string[]; rows: (string | number)[][] };
export type ReportChart = { title: string; labels: string[]; series: { name: string; values: number[] }[] };
export type ReportSpec = {
  title: string;
  subtitle?: string;
  stats?: { label: string; value: string | number }[];
  charts?: ReportChart[];
  tables: ReportTable[];
};

const NAVY = "1F2A44";
const GOLD = "B8892F";
const stamp = () => new Date().toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
const fileBase = (t: string) => `ai-age-${t.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-${new Date().toISOString().slice(0, 10)}`;
const chartAsTable = (c: ReportChart): ReportTable => ({
  title: c.title,
  head: ["", ...c.series.map((s) => s.name)],
  rows: c.labels.map((l, i) => [l, ...c.series.map((s) => s.values[i] ?? 0)]),
});

export async function exportPdf(spec: ReportSpec) {
  const { jsPDF } = await import("jspdf");
  const { default: autoTable } = await import("jspdf-autotable");
  const doc = new jsPDF({ unit: "mm", format: "a4" });
  doc.setFillColor(`#${NAVY}`).rect(0, 0, 210, 28, "F");
  doc.setTextColor("#ffffff").setFont("helvetica", "bold").setFontSize(18).text(`AI Age — ${spec.title}`, 14, 14);
  doc.setFont("helvetica", "normal").setFontSize(9).text(`${spec.subtitle ?? "Financial close"} · Generated ${stamp()}`, 14, 22);
  let y = 36;
  if (spec.stats?.length) {
    const w = (182 - (spec.stats.length - 1) * 3) / spec.stats.length;
    spec.stats.forEach((s, i) => {
      const x = 14 + i * (w + 3);
      doc.setDrawColor("#dddddd").setFillColor("#faf8f3").roundedRect(x, y, w, 20, 2, 2, "FD");
      doc.setTextColor("#777777").setFontSize(8).text(s.label, x + 3, y + 6);
      doc.setTextColor(`#${NAVY}`).setFont("helvetica", "bold").setFontSize(15).text(String(s.value), x + 3, y + 15);
      doc.setFont("helvetica", "normal");
    });
    y += 28;
  }
  for (const t of [...(spec.charts ?? []).map(chartAsTable), ...spec.tables]) {
    if (y > 260) { doc.addPage(); y = 16; }
    doc.setTextColor(`#${NAVY}`).setFont("helvetica", "bold").setFontSize(12).text(t.title, 14, y);
    autoTable(doc, {
      startY: y + 3,
      head: [t.head],
      body: t.rows.length ? t.rows.map((r) => r.map(String)) : [[{ content: "No data yet", colSpan: t.head.length }]],
      styles: { fontSize: 8.5, cellPadding: 2 },
      headStyles: { fillColor: `#${NAVY}` },
      alternateRowStyles: { fillColor: "#f7f5ef" },
      margin: { left: 14, right: 14 },
    });
    y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 10;
  }
  doc.save(`${fileBase(spec.title)}.pdf`);
}

export async function exportPptx(spec: ReportSpec) {
  const { default: PptxGenJS } = await import("pptxgenjs");
  const pptx = new PptxGenJS();
  pptx.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
  const head = (s: ReturnType<typeof pptx.addSlide>, title: string) => {
    s.background = { color: "FAF8F3" };
    s.addShape("rect", { x: 0, y: 0, w: 13.33, h: 1, fill: { color: NAVY } });
    s.addText(title, { x: 0.5, y: 0.15, w: 12.3, h: 0.7, fontFace: "Georgia", fontSize: 26, bold: true, color: "FFFFFF" });
  };
  const cover = pptx.addSlide();
  cover.background = { color: NAVY };
  cover.addText("AI Age", { x: 0.7, y: 1.6, w: 12, h: 0.6, fontSize: 20, color: GOLD, bold: true });
  cover.addText(spec.title, { x: 0.7, y: 2.3, w: 12, h: 1.2, fontFace: "Georgia", fontSize: 48, bold: true, color: "FFFFFF" });
  cover.addText(`${spec.subtitle ?? "Financial close"}\nGenerated ${stamp()}`, { x: 0.7, y: 3.7, w: 12, h: 1, fontSize: 18, color: "CADCFC" });
  if (spec.stats?.length) {
    const s = pptx.addSlide();
    head(s, "Key figures");
    const n = spec.stats.length, w = (12.3 - (n - 1) * 0.3) / n;
    spec.stats.forEach((st, i) => {
      const x = 0.5 + i * (w + 0.3);
      s.addShape("rect", { x, y: 2.2, w, h: 2.4, fill: { color: "FFFFFF" }, line: { color: GOLD, width: 2 } });
      s.addText(String(st.value), { x, y: 2.4, w, h: 1.3, align: "center", fontFace: "Georgia", fontSize: 54, bold: true, color: NAVY });
      s.addText(st.label, { x, y: 3.7, w, h: 0.6, align: "center", fontSize: 16, color: "666666" });
    });
  }
  for (const c of spec.charts ?? []) {
    const s = pptx.addSlide();
    head(s, c.title);
    if (!c.labels.length) { s.addText("No data yet", { x: 0.5, y: 3, w: 12.3, h: 1, align: "center", fontSize: 24, color: "888888" }); continue; }
    s.addChart("bar", c.series.map((x) => ({ name: x.name, labels: c.labels, values: x.values })), {
      x: 0.5, y: 1.3, w: 12.3, h: 5.8, barDir: "bar", barGrouping: c.series.length > 1 ? "stacked" : "clustered",
      chartColors: ["D9A441", "6C8EBF", "4E9A6B", "B85042"], showLegend: c.series.length > 1, legendPos: "b",
      catAxisLabelFontSize: 12, valAxisLabelFontSize: 12,
    });
  }
  const PER = 12;
  for (const t of spec.tables) {
    const rows = t.rows.length ? t.rows : [["No data yet", ...t.head.slice(1).map(() => "")]];
    for (let i = 0; i < rows.length; i += PER) {
      const s = pptx.addSlide();
      head(s, rows.length > PER ? `${t.title} (${i / PER + 1}/${Math.ceil(rows.length / PER)})` : t.title);
      s.addTable(
        [t.head.map((h) => ({ text: h, options: { bold: true, color: "FFFFFF", fill: { color: NAVY } } })), ...rows.slice(i, i + PER).map((r) => r.map((c) => ({ text: String(c) })))],
        { x: 0.5, y: 1.3, w: 12.3, fontSize: 12, border: { type: "solid", color: "DDDDDD", pt: 0.5 }, fill: { color: "FFFFFF" }, autoPage: false },
      );
    }
  }
  await pptx.writeFile({ fileName: `${fileBase(spec.title)}.pptx` });
}
