// Runs the business functions of the ORIGINAL HTML tool and prints their results,
// so the Python port can be compared against them.
// Usage: node parity.js <ca-office.html>   (cases as JSON on stdin)
const fs = require('fs');
const html = fs.readFileSync(process.argv[2], 'utf8');
const script = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)][1][1];
const between = (from, to) => script.slice(script.indexOf(from), script.indexOf(to));
const body =
  between('const $=', 'let db=null') +
  between('/* ---------- helpers', 'let tt;') +
  between('/* ---------- statutory', '/* ---------- forms') +
  between('/* ---------- invoice document', 'function viewInv') +
  'return {S, statutory, planFor, inr, words, fyOf, fmtD, tot, bal, ist, invDoc, today};';
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const RealDate = Date;
global.Date = class extends RealDate {
  constructor(...args) { args.length ? super(...args) : super(input.today + 'T12:00:00'); }
};
const api = new Function('window', body)({});
Object.assign(api.S, input.state);
const clientOf = id => id;
console.log(JSON.stringify({
  statutory: input.months.map(m => api.statutory(...m.split('-').map(Number))
    .map(s => [s.due, s.title, s.svc, s.period])),
  plan: input.months.map(m => api.planFor(m)
    .map(t => [clientOf(t.client), t.title, t.due, t.period, t.staff])),
  money: input.amounts.map(n => [api.inr(n), api.words(n)]),
  dates: input.dates.map(d => [api.fyOf(d), api.fmtD(d)]),
  invoices: input.state.invoices.map(i => [api.tot(i), api.bal(i), api.ist(i), api.invDoc(i)]),
}));
