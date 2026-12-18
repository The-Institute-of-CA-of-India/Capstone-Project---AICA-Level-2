import { Costing, Project } from '../types';

export type BoqKind = 'floor' | 'wall' | 'ceiling' | 'door' | 'window' | 'opening' | 'furn';
export type BoqSection = 'Civil and finishes' | 'Doors and windows' | 'Furniture and fittings';

export interface BoqLine {
  key: string;
  section: BoqSection;
  item: string;
  qty: number;
  unit: string;
  rate: number;
  amount: number;
  kind: BoqKind;
  refId?: string;
  isDefaultRate: boolean;
}

export interface CostSummary {
  subtotal: number;
  contingency: number;
  taxable: number;
  gst: number;
  cgst: number;
  sgst: number;
  igst: number;
  total: number;
  budget: number;
  variance: number; // budget - total (negative means over budget)
  usedPct: number;
  advance: number;
  progress: number;
  balance: number;
  bySection: Record<BoqSection, number>;
}

export const round2 = (n: number): number => Math.round((n + Number.EPSILON) * 100) / 100;

export function defaultCosting(): Costing {
  return {
    clientName: '',
    quotationNo: 'Q-001',
    budget: 500000,
    gstRate: 18,
    contingencyPct: 5,
    interState: false,
    advancePct: 30,
    progressPct: 40,
    rates: { door: 9000, window: 6500, opening: 3500 },
    roomRates: {},
    furnitureRates: {},
  };
}

export function getCosting(project: Project): Costing {
  const d = defaultCosting();
  const c = project.costing;
  if (!c) return d;
  return { ...d, ...c, rates: { ...d.rates, ...c.rates }, roomRates: c.roomRates || {}, furnitureRates: c.furnitureRates || {} };
}

// Indicative market rates in Rs per m2, chosen by keyword in the finish name. All are editable in the app.
export function defaultFloorRate(finish: string): number {
  const f = finish.toLowerCase();
  if (f.includes('marble')) return 2800;
  if (f.includes('wood') || f.includes('timber') || f.includes('oak')) return 2200;
  if (f.includes('tile')) return 1500;
  if (f.includes('carpet')) return 1100;
  if (f.includes('concrete')) return 900;
  return 1400;
}
export function defaultWallRate(finish: string): number {
  const f = finish.toLowerCase();
  if (f.includes('tile')) return 900;
  if (f.includes('panel') || f.includes('wood')) return 1600;
  if (f.includes('paint') || f.includes('emulsion') || f.includes('white') || f.includes('off-white') || f.includes('greige')) return 260;
  return 320;
}
export function defaultCeilingRate(finish: string): number {
  const f = finish.toLowerCase();
  if (f.includes('cove') || f.includes('spotlight') || f.includes('recessed')) return 520;
  if (f.includes('plaster')) return 380;
  return 320;
}
export function defaultFurnitureRate(category: string): number {
  const map: Record<string, number> = {
    Kitchen: 45000, Living: 38000, Bedroom: 42000, Bathroom: 18000,
    Dining: 30000, Office: 22000, Outdoor: 15000, Custom: 20000,
  };
  return map[category] ?? 20000;
}

export function buildBoq(project: Project, costing: Costing): BoqLine[] {
  const lines: BoqLine[] = [];
  const mk = (l: Omit<BoqLine, 'amount'>): void => {
    lines.push({ ...l, qty: round2(l.qty), amount: round2(round2(l.qty) * l.rate) });
  };

  for (const r of project.rooms) {
    const ov = costing.roomRates[r.id] || {};
    const openingArea = project.openings
      .filter(o => o.roomId === r.id)
      .reduce((a, o) => a + o.width * o.height, 0);
    const floorArea = r.length * r.width;
    const wallArea = Math.max(0, 2 * (r.length + r.width) * r.height - openingArea);

    const fr = ov.floor ?? defaultFloorRate(r.floorFinish);
    const wr = ov.wall ?? defaultWallRate(r.wallFinish);
    const cr = ov.ceiling ?? defaultCeilingRate(r.ceilingFinish);
    mk({ key: `room:${r.id}:floor`, section: 'Civil and finishes', item: `${r.name} - floor (${r.floorFinish})`, qty: floorArea, unit: 'm2', rate: fr, kind: 'floor', refId: r.id, isDefaultRate: ov.floor === undefined });
    mk({ key: `room:${r.id}:wall`, section: 'Civil and finishes', item: `${r.name} - walls (${r.wallFinish})`, qty: wallArea, unit: 'm2', rate: wr, kind: 'wall', refId: r.id, isDefaultRate: ov.wall === undefined });
    mk({ key: `room:${r.id}:ceiling`, section: 'Civil and finishes', item: `${r.name} - ceiling (${r.ceilingFinish})`, qty: floorArea, unit: 'm2', rate: cr, kind: 'ceiling', refId: r.id, isDefaultRate: ov.ceiling === undefined });
  }

  for (const kind of ['door', 'window', 'opening'] as const) {
    const items = project.openings.filter(o => o.type === kind);
    if (items.length === 0) continue;
    const area = items.reduce((a, o) => a + o.width * o.height, 0);
    const label = kind === 'door' ? 'Doors' : kind === 'window' ? 'Windows' : 'Openings and grills';
    mk({ key: `open:${kind}`, section: 'Doors and windows', item: `${label} (${items.length} nos)`, qty: area, unit: 'm2', rate: costing.rates[kind], kind, isDefaultRate: false });
  }

  for (const f of project.furniture) {
    const ov = costing.furnitureRates[f.id];
    mk({ key: `furn:${f.id}`, section: 'Furniture and fittings', item: f.name, qty: 1, unit: 'nos', rate: ov ?? defaultFurnitureRate(f.category), kind: 'furn', refId: f.id, isDefaultRate: ov === undefined });
  }
  return lines;
}

export function summarize(lines: BoqLine[], costing: Costing): CostSummary {
  const bySection: Record<BoqSection, number> = { 'Civil and finishes': 0, 'Doors and windows': 0, 'Furniture and fittings': 0 };
  for (const l of lines) bySection[l.section] = round2(bySection[l.section] + l.amount);
  const subtotal = round2(lines.reduce((a, l) => a + l.amount, 0));
  const contingency = round2((subtotal * costing.contingencyPct) / 100);
  const taxable = round2(subtotal + contingency);
  const gst = round2((taxable * costing.gstRate) / 100);
  const cgst = costing.interState ? 0 : round2(gst / 2);
  const sgst = costing.interState ? 0 : round2(gst - cgst); // CGST + SGST always equals total GST
  const igst = costing.interState ? gst : 0;
  const total = round2(taxable + gst);
  const advance = round2((total * costing.advancePct) / 100);
  const progress = round2((total * costing.progressPct) / 100);
  const balance = round2(total - advance - progress);
  return {
    subtotal, contingency, taxable, gst, cgst, sgst, igst, total,
    budget: costing.budget,
    variance: round2(costing.budget - total),
    usedPct: costing.budget > 0 ? round2((total / costing.budget) * 100) : 0,
    advance, progress, balance, bySection,
  };
}

export function formatINR(n: number): string {
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format(n);
}

function csvCell(v: string | number): string {
  const s = String(v);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function toCsv(project: Project, costing: Costing, lines: BoqLine[], s: CostSummary): string {
  const rows: (string | number)[][] = [
    ['EVOLO by Homecraft - Cost Estimate'],
    ['Project', project.settings.name],
    ['Client', costing.clientName],
    ['Quotation no', costing.quotationNo],
    [],
    ['Section', 'Item', 'Qty', 'Unit', 'Rate (INR)', 'Amount (INR)'],
    ...lines.map(l => [l.section, l.item, l.qty, l.unit, l.rate, l.amount]),
    [],
    ['', '', '', '', 'Subtotal', s.subtotal],
    ['', '', '', '', `Contingency ${costing.contingencyPct}%`, s.contingency],
    ['', '', '', '', 'Taxable value', s.taxable],
  ];
  if (costing.interState) rows.push(['', '', '', '', `IGST ${costing.gstRate}%`, s.igst]);
  else rows.push(['', '', '', '', `CGST ${costing.gstRate / 2}%`, s.cgst], ['', '', '', '', `SGST ${costing.gstRate / 2}%`, s.sgst]);
  rows.push(
    ['', '', '', '', 'Grand total', s.total],
    ['', '', '', '', 'Client budget', s.budget],
    ['', '', '', '', s.variance >= 0 ? 'Under budget by' : 'Over budget by', Math.abs(s.variance)],
    [],
    ['Payment schedule'],
    [`On order (${costing.advancePct}%)`, s.advance],
    [`On progress (${costing.progressPct}%)`, s.progress],
    [`On handover (${round2(100 - costing.advancePct - costing.progressPct)}%)`, s.balance],
  );
  return '﻿' + rows.map(r => r.map(csvCell).join(',')).join('\r\n');
}
