import React, { useMemo, useState } from 'react';
import { Calculator, Download, FileText, Sparkles, Loader2 } from 'lucide-react';
import { Project, Costing } from '../types';
import { BoqLine, buildBoq, formatINR, getCosting, round2, summarize, toCsv } from '../utils/costing';

interface Props {
  project: Project;
  setProject: React.Dispatch<React.SetStateAction<Project>>;
}

const num = (v: string): number => {
  const n = parseFloat(v);
  return Number.isFinite(n) && n >= 0 ? n : 0;
};

const inputCls = 'w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white';
const labelCls = 'block text-xs font-semibold text-slate-700 mb-1';

export const CostEstimateTab: React.FC<Props> = ({ project, setProject }) => {
  const costing = getCosting(project);
  const lines = useMemo(() => buildBoq(project, costing), [project]);
  const s = useMemo(() => summarize(lines, costing), [lines, project.costing]);

  const [review, setReview] = useState<string>('');
  const [reviewing, setReviewing] = useState(false);
  const [reviewError, setReviewError] = useState('');

  const update = (patch: Partial<Costing>) =>
    setProject(prev => ({ ...prev, updatedAt: new Date().toISOString(), costing: { ...getCosting(prev), ...patch } }));

  const setRate = (line: BoqLine, rate: number) => {
    setProject(prev => {
      const c = getCosting(prev);
      let next: Costing = c;
      if (line.kind === 'furn' && line.refId) next = { ...c, furnitureRates: { ...c.furnitureRates, [line.refId]: rate } };
      else if (line.kind === 'door' || line.kind === 'window' || line.kind === 'opening') next = { ...c, rates: { ...c.rates, [line.kind]: rate } };
      else if (line.refId) {
        const k = line.kind as 'floor' | 'wall' | 'ceiling';
        next = { ...c, roomRates: { ...c.roomRates, [line.refId]: { ...(c.roomRates[line.refId] || {}), [k]: rate } } };
      }
      return { ...prev, updatedAt: new Date().toISOString(), costing: next };
    });
  };

  const exportCsv = () => {
    const blob = new Blob([toCsv(project, costing, lines, s)], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${(costing.quotationNo || 'estimate').replace(/[^\w-]+/g, '-')}-cost-estimate.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const askAI = async () => {
    setReviewing(true);
    setReviewError('');
    try {
      const res = await fetch('/api/ai-cost-review', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          costSummary: {
            project: project.settings.name,
            rooms: project.rooms.length,
            totalAreaM2: round2(project.rooms.reduce((a, r) => a + r.length * r.width, 0)),
            gstRatePct: costing.gstRate,
            contingencyPct: costing.contingencyPct,
            interState: costing.interState,
            milestonesPct: [costing.advancePct, costing.progressPct, round2(100 - costing.advancePct - costing.progressPct)],
            summary: s,
            lines: lines.map(l => ({ item: l.item, qty: l.qty, unit: l.unit, rate: l.rate, amount: l.amount })),
          },
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Review failed');
      setReview(data.review);
    } catch (e: any) {
      setReviewError(e.message || 'Review failed');
    } finally {
      setReviewing(false);
    }
  };

  const sections = ['Civil and finishes', 'Doors and windows', 'Furniture and fittings'] as const;
  const over = s.variance < 0;
  const handoverPct = round2(100 - costing.advancePct - costing.progressPct);

  return (
    <div className="max-w-7xl mx-auto p-6 space-y-6">
      <div className="bg-gradient-to-r from-slate-900 via-indigo-950 to-blue-950 p-6 rounded-2xl text-white shadow-xl flex flex-wrap justify-between items-center gap-4 border border-slate-800">
        <div>
          <h2 className="text-xl font-bold flex items-center space-x-2">
            <Calculator className="w-6 h-6 text-blue-400" />
            <span>Cost Estimate and Quotation</span>
          </h2>
          <p className="text-sm text-slate-300 mt-1">
            Quantities come from your rooms, doors and windows, and furniture. Rates are indicative and editable. GST, budget check and payment schedule are calculated for you.
          </p>
        </div>
        <div className="flex flex-wrap gap-2 print:hidden">
          <button onClick={askAI} disabled={reviewing} className="flex items-center space-x-1.5 px-4 py-2 rounded-xl bg-gradient-to-r from-purple-600 to-indigo-600 text-white text-xs font-medium shadow disabled:opacity-60">
            {reviewing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4 text-yellow-300" />}
            <span>AI Cost Review</span>
          </button>
          <button onClick={exportCsv} className="flex items-center space-x-1.5 px-4 py-2 rounded-xl bg-slate-700 hover:bg-slate-600 text-white text-xs font-medium shadow">
            <Download className="w-4 h-4" />
            <span>Export to Excel (CSV)</span>
          </button>
          <button onClick={() => window.print()} className="flex items-center space-x-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium shadow">
            <FileText className="w-4 h-4" />
            <span>Print Quotation</span>
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white p-6 rounded-2xl shadow-sm border border-slate-200 space-y-4">
          <h3 className="font-bold text-slate-900 text-sm">Quotation details</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div><label className={labelCls}>Client name</label><input className={inputCls} value={costing.clientName} onChange={e => update({ clientName: e.target.value })} placeholder="Client or firm name" /></div>
            <div><label className={labelCls}>Quotation no</label><input className={inputCls} value={costing.quotationNo} onChange={e => update({ quotationNo: e.target.value })} /></div>
            <div><label className={labelCls}>Client budget (Rs)</label><input type="number" min={0} className={inputCls} value={costing.budget} onChange={e => update({ budget: num(e.target.value) })} /></div>
            <div><label className={labelCls}>Contingency (%)</label><input type="number" min={0} className={inputCls} value={costing.contingencyPct} onChange={e => update({ contingencyPct: num(e.target.value) })} /></div>
            <div><label className={labelCls}>GST rate (%)</label><input type="number" min={0} className={inputCls} value={costing.gstRate} onChange={e => update({ gstRate: num(e.target.value) })} /></div>
            <div>
              <label className={labelCls}>Place of supply</label>
              <select className={inputCls} value={costing.interState ? 'inter' : 'intra'} onChange={e => update({ interState: e.target.value === 'inter' })}>
                <option value="intra">Same state (CGST + SGST)</option>
                <option value="inter">Other state (IGST)</option>
              </select>
            </div>
            <div><label className={labelCls}>Advance on order (%)</label><input type="number" min={0} max={100} className={inputCls} value={costing.advancePct} onChange={e => update({ advancePct: Math.min(100, num(e.target.value)) })} /></div>
            <div><label className={labelCls}>On progress (%)</label><input type="number" min={0} max={100} className={inputCls} value={costing.progressPct} onChange={e => update({ progressPct: Math.min(100, num(e.target.value)) })} /></div>
          </div>
          {handoverPct < 0 && <p className="text-xs text-red-600 font-medium">Advance and progress add up to more than 100%.</p>}
          <div className="grid grid-cols-3 gap-4 pt-2 border-t border-slate-100">
            {(['door', 'window', 'opening'] as const).map(k => (
              <div key={k}>
                <label className={labelCls}>{k === 'door' ? 'Door rate' : k === 'window' ? 'Window rate' : 'Opening rate'} (Rs per m2)</label>
                <input type="number" min={0} className={inputCls} value={costing.rates[k]} onChange={e => update({ rates: { ...costing.rates, [k]: num(e.target.value) } })} />
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 space-y-3">
          <h3 className="font-bold text-slate-900 text-sm">Summary</h3>
          <Row label="Subtotal" value={s.subtotal} />
          <Row label={`Contingency ${costing.contingencyPct}%`} value={s.contingency} />
          <Row label="Taxable value" value={s.taxable} bold />
          {costing.interState ? (
            <Row label={`IGST ${costing.gstRate}%`} value={s.igst} />
          ) : (
            <>
              <Row label={`CGST ${costing.gstRate / 2}%`} value={s.cgst} />
              <Row label={`SGST ${costing.gstRate / 2}%`} value={s.sgst} />
            </>
          )}
          <div className="border-t border-slate-200 pt-3"><Row label="Grand total" value={s.total} bold big /></div>

          <div className="pt-2">
            <div className="flex justify-between text-xs text-slate-600 mb-1">
              <span>Budget {formatINR(s.budget)}</span>
              <span className={over ? 'text-red-600 font-semibold' : 'text-emerald-700 font-semibold'}>{s.usedPct}% used</span>
            </div>
            <div className="h-2.5 rounded-full bg-slate-200 overflow-hidden">
              <div className={`h-full ${over ? 'bg-red-500' : s.usedPct > 90 ? 'bg-amber-500' : 'bg-emerald-500'}`} style={{ width: `${Math.min(100, s.usedPct)}%` }} />
            </div>
            <p className={`text-xs mt-2 font-medium ${over ? 'text-red-600' : 'text-emerald-700'}`}>
              {over ? `Over budget by ${formatINR(-s.variance)}` : `Under budget by ${formatINR(s.variance)}`}
            </p>
          </div>

          <div className="border-t border-slate-200 pt-3 space-y-1.5">
            <span className="text-xs font-bold text-slate-700 uppercase tracking-wider">Payment schedule</span>
            <Row label={`On order (${costing.advancePct}%)`} value={s.advance} />
            <Row label={`On progress (${costing.progressPct}%)`} value={s.progress} />
            <Row label={`On handover (${handoverPct}%)`} value={s.balance} />
          </div>
        </div>
      </div>

      <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
        <h3 className="font-bold text-slate-900 text-sm mb-1">Bill of quantities</h3>
        <p className="text-xs text-slate-500 mb-4">Edit any rate in the Rate column. Quantities update when you change rooms, openings or furniture.</p>
        {lines.length === 0 ? (
          <p className="text-sm text-slate-500">Add rooms and furniture to build the estimate.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 border-b border-slate-200">
                  <th className="py-2 pr-3">Item</th><th className="py-2 px-3 text-right">Qty</th><th className="py-2 px-3">Unit</th>
                  <th className="py-2 px-3 text-right">Rate (Rs)</th><th className="py-2 pl-3 text-right">Amount (Rs)</th>
                </tr>
              </thead>
              <tbody>
                {sections.map(sec => {
                  const rows = lines.filter(l => l.section === sec);
                  if (rows.length === 0) return null;
                  return (
                    <React.Fragment key={sec}>
                      <tr className="bg-slate-50"><td colSpan={4} className="py-2 pr-3 font-bold text-slate-700">{sec}</td><td className="py-2 pl-3 text-right font-bold text-slate-700">{formatINR(s.bySection[sec])}</td></tr>
                      {rows.map(l => (
                        <tr key={l.key} className="border-b border-slate-100">
                          <td className="py-1.5 pr-3 text-slate-800">{l.item}</td>
                          <td className="py-1.5 px-3 text-right tabular-nums">{l.qty}</td>
                          <td className="py-1.5 px-3 text-slate-500">{l.unit}</td>
                          <td className="py-1.5 px-3 text-right">
                            {l.kind === 'door' || l.kind === 'window' || l.kind === 'opening' ? (
                              <span className="tabular-nums">{l.rate.toLocaleString('en-IN')}</span>
                            ) : (
                              <input type="number" min={0} value={l.rate} onChange={e => setRate(l, num(e.target.value))} className="w-24 px-2 py-1 rounded-lg border border-slate-300 text-right tabular-nums print:border-0" />
                            )}
                          </td>
                          <td className="py-1.5 pl-3 text-right tabular-nums">{formatINR(l.amount)}</td>
                        </tr>
                      ))}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <p className="text-[11px] text-slate-500 mt-4">
          Rates are indicative placeholders for demonstration and must be replaced with actual vendor rates. GST is applied at a single rate on the taxable value; check the correct rate and HSN for your supply before issuing an invoice.
        </p>
      </div>

      {(review || reviewError) && (
        <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 print:hidden">
          <h3 className="font-bold text-slate-900 text-sm mb-3 flex items-center space-x-2"><Sparkles className="w-4 h-4 text-purple-600" /><span>AI Cost Review</span></h3>
          {reviewError ? <p className="text-sm text-red-600">{reviewError}</p> : <div className="text-sm text-slate-700 whitespace-pre-wrap leading-relaxed">{review}</div>}
        </div>
      )}
    </div>
  );
};

const Row: React.FC<{ label: string; value: number; bold?: boolean; big?: boolean }> = ({ label, value, bold, big }) => (
  <div className={`flex justify-between ${big ? 'text-base' : 'text-xs'} ${bold ? 'font-bold text-slate-900' : 'text-slate-700'}`}>
    <span>{label}</span>
    <span className="tabular-nums">{formatINR(value)}</span>
  </div>
);
