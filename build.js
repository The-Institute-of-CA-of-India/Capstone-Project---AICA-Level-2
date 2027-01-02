// Combines the source files into one offline PayClock.html.  Run:  node build.js <path to exceljs.min.js>
const fs = require("fs"), path = require("path");
const lib = process.argv[2] || require.resolve("exceljs/dist/exceljs.min.js");
const read = f => fs.readFileSync(path.resolve(__dirname, f), "utf8");
const js = [lib, "src/engine.js", "src/data.js", "src/export.js", "src/app.js"]
  .map(f => "<script>\n" + read(f).replace(/<\/script/gi, "<\\/script") + "\n</script>").join("\n");
const tabs = [["overview","Overview"],["bills","Bill register"],["planner","Pay planner"],["vendors","Vendors & letters"],["health","Data health"],["rules","Rules"]];
fs.writeFileSync(path.join(__dirname, "PayClock.html"), `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:">
<title>PayClock - MSME payment intelligence</title><style>${read("src/style.css")}</style></head><body>
<div class="app"><aside><div class="logo">Pay<span>Clock</span></div><div class="tag">MSME payment intelligence for CAs</div>
<nav>${tabs.map(t => `<button data-tab="${t[0]}">${t[1]}</button>`).join("")}</nav>
<div class="priv">🔒 Works offline. Your data stays in this browser tab and is cleared when you close it.</div></aside>
<main><header><div><h1 id="title"></h1><div class="sub" id="sub"></div></div>
<div class="tools"><label class="f">As of<input type="date" id="asof"></label><label class="f">Tax rate %<input type="number" id="rate" step="0.001" style="width:90px"></label>
<button class="btn p" id="import">Import Excel / CSV</button><button class="btn" id="tmpl">Template</button><button class="btn" id="demo">Demo data</button>
<button class="btn p" id="export">Audit working paper</button><button class="btn" id="print">Print</button></div></header>
<div id="view"></div><input type="file" id="file" accept=".xlsx,.csv" hidden></main></div><dialog id="dlg"></dialog>
${js}
</body></html>`);
console.log("built PayClock.html");
