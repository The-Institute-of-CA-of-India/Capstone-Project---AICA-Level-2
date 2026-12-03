/* DEMO MODE — loads made-up test data into a SEPARATE browser store (never the real database).
   Used only by app/demo.html. Figures are fictitious and exist for training and testing. */
window.__WOMIS_KEY = 'womis-demo-v1';
window.WOMIS_DEMO = {
  async seed() {
    const NAMES = ['Ramesh Kumar', 'Suresh Yadav', 'Anil Verma', 'Vijay Singh', 'Manoj Gupta', 'Rakesh Sharma', 'Deepak Patel', 'Sunil Rao'];
    const DES = ['Operator', 'Operator', 'Drivers', 'Drivers', 'Helper', 'Helper', 'Supervisor', 'Manager'];
    const CAT = ['Skilled', 'Skilled', 'Semi Skilled', 'Semi Skilled', 'Unskilled', 'Unskilled', 'High Skilled', 'High Skilled'];
    const crew = (i, t) => NAMES.map((n, k) => ({ emp: 'Demo ' + n, pass: 'DEMO-SP-' + t + (101 + k), cat: CAT[k], desig: DES[k], att: (i + k) % 9 === 3 ? 'Absent' : (i + k) % 11 === 5 ? 'Half day' : 'Present', ot: (i + k) % 6 === 0 && (i + k) % 9 !== 3 ? 'Yes' : 'No', otCat: (i + k) % 6 === 0 && (i + k) % 9 !== 3 ? 'P+' + (1 + (i + k) % 4) : '', remarks: '' }));
    const M = window.M, today = M.today(), start = M.addMonths(M.ym(today), -4) + '-01';
    const W = [
      { woNo: 'DEMO-101', name: 'Overburden removal Block A', desc: 'Excavation and transport of overburden', start, end: M.addDays(today, 120), client: 'Demo Client 1', location: 'Site North', inchargeName: 'Demo In-charge A', inchargePhone: '9000000001', uom: 'Cum', rate: 85, qty: 600000, mgmtTarget: 80000, minTarget: 65000, status: 'Active', penaltyClause: 'Demo: 0.5% of shortfall value below minimum', penaltyRule: { type: 'pctval', pct: 0.5, approved: true, approvedBy: 'local', approvedAt: Date.now() } },
      { woNo: 'DEMO-102', name: 'Coal handling services', desc: 'Loading and transport', start: M.addDays(start, 30), end: M.addDays(today, 20), client: 'Demo Client 2', location: 'Site South', inchargeName: 'Demo In-charge B', inchargePhone: '9000000002', uom: 'MT', rate: 120, qty: 150000, mgmtTarget: 40000, minTarget: 30000, status: 'Active', allowShifts: true, penaltyClause: 'Demo: Rs 20 per MT shortfall', penaltyRule: { type: 'unit', rate: 20, approved: true, approvedBy: 'local', approvedAt: Date.now() } },
      { woNo: 'DEMO-103', name: 'Haul road maintenance', start: M.addDays(today, 5), end: M.addDays(today, 180), uom: 'Rmt', rate: 300, qty: 12000, mgmtTarget: 2500, minTarget: 2000, status: 'Not Started', location: 'Site North', inchargeName: 'Demo In-charge A' }
    ];
    for (const w of W) await M.DB.saveWO(w, null);
    const wos = Object.values(M.S.wo).length ? Object.values(M.S.wo) : W;
    const a = W[0], b = W[1];
    let d = a.start, i = 0;
    while (d < today) {
      if (i % 11 !== 6) {
        const q = 2200 + (i * 37) % 900;
        await M.DB.saveDay(a.id, d, { prod: [{ shift: 'General', qty: q, cert: M.diffDays(d, today) < 20 ? Math.round(q * 0.6) : q, remarks: '', manual: '' }], diesel: [{ name: 'Excavator', number: 'EX-01', status: i % 13 === 0 ? 'Breakdown' : 'Running', litres: i % 13 === 0 ? 0 : 380 + (i % 7) * 20, remarks: i % 13 === 0 ? 'Hydraulic leak (demo)' : '' }, { name: 'Excavator', number: 'EX-02', status: 'Running', litres: 360 }, { name: 'Dumper', number: 'DP-01', status: 'Running', litres: 140 }, { name: 'Dumper', number: 'DP-02', status: 'Idle', litres: 0 }], manpower: crew(i, 'A'), notes: i % 10 === 0 ? 'Demo note: blasting delayed 2 hrs' : '', custom: {} });
      }
      d = M.addDays(d, 1); i++;
    }
    d = b.start; i = 0;
    while (d < M.addDays(today, -2)) {
      const q = 450 + (i * 53) % 200;
      await M.DB.saveDay(b.id, d, { prod: [{ shift: 'A Shift', qty: q, cert: q }, { shift: 'B Shift', qty: q - 40, cert: q - 40 }], manpower: crew(i, 'B').slice(0, 5), diesel: [{ name: 'Pay loader', number: 'PL-1', status: 'Running', litres: i > 60 ? 260 : 140 }, { name: 'Pay loader', number: 'PL-2', status: 'Running', litres: 120 }] });
      d = M.addDays(d, 1); i++;
    }
    return wos.length;
  },
  async reset() { try { localStorage.removeItem('womis-demo-v1'); } catch (e) { } location.reload(); }
};
document.addEventListener('DOMContentLoaded', () => {
  const bar = document.createElement('div');
  bar.style.cssText = 'background:#9a6a00;color:#fff;padding:6px 16px;font:600 13px system-ui;display:flex;gap:12px;align-items:center;position:sticky;top:0;z-index:40';
  bar.innerHTML = 'DEMO / TEST DATA — fictitious figures kept only in this browser, separate from real data. Demo sign-in: User ID <b>demo</b>, password <b>Demo1234</b>. <button type="button" id="demoReset" style="margin-left:auto;font:inherit;padding:2px 10px;border-radius:6px;border:0;cursor:pointer;background:#fff;color:#5a3d00">Reset demo data</button>';
  document.querySelector('.main-wrap').prepend(bar);
  bar.querySelector('#demoReset').onclick = () => window.WOMIS_DEMO.reset();
  const wait = setInterval(async () => {
    const M = window.M;
    if (!M || !M.DB.be || !M.auth || !M.S.loginsLoaded) return;
    clearInterval(wait);
    // demo sign-in: User ID "demo", password "Demo1234" (Super Admin of the demo store only)
    if (!M.auth.hasAny()) { const sa = await M.auth.makeAccount('demo', 'Demo Super Admin', 'admin', 'Demo1234', { super: true }); await M.auth.save(sa, 'Created'); await new Promise(r => setTimeout(r, 200)); }
    if (!M.auth.current()) { await M.auth.login('demo', 'Demo1234'); M.refresh(); }
    if (Object.keys(M.S.wo).length) return;
    M.toast('Loading demo data…', 'info');
    await window.WOMIS_DEMO.seed();
    M.toast('Demo data loaded', 'ok');
  }, 300);
});
