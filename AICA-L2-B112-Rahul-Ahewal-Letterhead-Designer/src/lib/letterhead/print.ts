import type { BoxElement, LetterheadTemplate, RegionBackground, RegionScope, TextBox } from "./types";
import { FONT_FAMILIES, PAGE_DIMENSIONS, formatPageNumber } from "./defaults";
import { buildDecorationSvg } from "./defaults.helpers";

const GOOGLE_FONTS_HREF =
  "https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=Lato:wght@400;700&family=Merriweather:wght@400;700&family=Montserrat:wght@400;600;700&family=Noto+Sans:wght@400;600;700&family=Noto+Serif:wght@400;700&family=Nunito:wght@400;600;700&family=Open+Sans:wght@400;600;700&family=Oswald:wght@400;600;700&family=PT+Sans:wght@400;700&family=PT+Serif:wght@400;700&family=Playfair+Display:wght@400;600;700&family=Poppins:wght@400;600;700&family=Raleway:wght@400;600;700&family=Roboto:wght@400;500;700&family=Source+Sans+3:wght@400;600;700&display=swap";

function bgCss(bg: RegionBackground): string {
  if (!bg || bg.kind === "none") return "";
  const opacity = Math.max(0, Math.min(1, bg.opacity ?? 1));
  const parts: string[] = [`opacity:${opacity}`];
  if (bg.kind === "solid") parts.push(`background:${bg.color}`);
  else if (bg.kind === "gradient")
    parts.push(`background:linear-gradient(${bg.gradientAngle}deg, ${bg.color}, ${bg.gradientTo})`);
  else if (bg.kind === "image" && bg.imageSrc)
    parts.push(`background:url('${bg.imageSrc}') center/cover no-repeat`);
  else if (bg.kind === "pattern") {
    const c = bg.color;
    switch (bg.pattern) {
      case "dots":
        parts.push(`background-color:${bg.gradientTo}`);
        parts.push(`background-image:radial-gradient(${c} 1px, transparent 1.5px)`);
        parts.push(`background-size:10px 10px`);
        break;
      case "grid":
        parts.push(`background-color:${bg.gradientTo}`);
        parts.push(
          `background-image:linear-gradient(${c} 1px, transparent 1px), linear-gradient(90deg, ${c} 1px, transparent 1px)`,
        );
        parts.push(`background-size:16px 16px`);
        break;
      case "stripes":
        parts.push(`background:repeating-linear-gradient(0deg, ${c} 0 2px, ${bg.gradientTo} 2px 10px)`);
        break;
      case "diag":
        parts.push(`background:repeating-linear-gradient(45deg, ${c} 0 2px, ${bg.gradientTo} 2px 10px)`);
        break;
    }
  }
  return parts.join(";");
}

function renderBoxes(boxes: readonly BoxElement[]): string {
  return boxes
    .filter((b) => !b.hidden)
    .map((b) => {
      const base = `position:absolute;left:${b.x}mm;top:${b.y}mm;width:${b.width}mm;height:${b.height}mm;overflow:hidden;`;
      if (b.kind === "image") {
        return `<div style="${base}"><img src="${b.src}" style="width:100%;height:100%;object-fit:contain" /></div>`;
      }
      if (b.kind === "decoration") {
        return `<div style="${base}">${buildDecorationSvg(b)}</div>`;
      }
      const t = b as TextBox;
      const font = FONT_FAMILIES[t.fontFamily] ?? FONT_FAMILIES.sans;
      const style =
        `${base}font-size:${t.fontSize}pt;font-family:${font};color:${t.color};` +
        `font-weight:${t.bold ? 700 : 400};font-style:${t.italic ? "italic" : "normal"};` +
        `text-align:${t.align};white-space:pre-wrap;word-break:break-word;line-height:1.25;`;
      return `<div style="${style}">${t.html}</div>`;
    })
    .join("");
}

function scopeShows(scope: RegionScope | undefined, page: number, total: number): boolean {
  const s = scope ?? "all";
  if (s === "all") return true;
  if (s === "firstOnly") return page === 1;
  if (s === "exceptFirst") return page > 1 || total === 1 ? page > 1 : false;
  return true;
}

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) =>
    c === "&" ? "&amp;" : c === "<" ? "&lt;" : c === ">" ? "&gt;" : c === '"' ? "&quot;" : "&#39;",
  );
}

/**
 * Builds a paginated HTML document (used by both on-screen preview and print).
 * Each page is a fixed-size <section class="sheet"> so the footer always sits
 * at the bottom regardless of body content — blank documents still render a
 * full page with the footer anchored.
 *
 * Header/footer visibility honors `pageSetup.headerScope` / `footerScope`
 * (`all` | `firstOnly` | `exceptFirst`) per page.
 */
function buildPaginatedHtml(
  template: LetterheadTemplate,
  bodyHtml: string,
  opts: { forPrint: boolean },
): string {
  const { pageSetup, headerBackground, footerBackground } = template;
  const dims = PAGE_DIMENSIONS[pageSetup.size];
  const portrait = pageSetup.orientation === "portrait";
  const pageW = portrait ? dims.w : dims.h;
  const pageH = portrait ? dims.h : dims.w;
  const contentW = pageW - pageSetup.margins.left - pageSetup.margins.right;

  const showPn = template.pageNumber.enabled;
  const pn = template.pageNumber;
  const pnStripMm = showPn && pn.location === "footer" ? 5 : 0;

  const headerBlockMm = pageSetup.margins.top + pageSetup.headerHeight;
  const footerBlockMm = pageSetup.margins.bottom + pageSetup.footerHeight + pnStripMm;
  const bodyPadMm = 8; // top+bottom padding inside body cell (each 8mm)
  const bodyH_mm = Math.max(20, pageH - headerBlockMm - footerBlockMm - bodyPadMm * 2);

  const headerBoxes = renderBoxes(template.header);
  const footerBoxes = renderBoxes(template.footer);

  const headerHtml = `
    <div class="sheet-header" data-header style="position:relative;padding-top:${pageSetup.margins.top}mm;height:${headerBlockMm}mm;box-sizing:border-box">
      <div style="position:absolute;inset:0;${bgCss(headerBackground)}"></div>
      <div style="position:relative;padding:0 ${pageSetup.margins.right}mm 0 ${pageSetup.margins.left}mm">
        <div style="position:relative;width:${contentW}mm;height:${pageSetup.headerHeight}mm">
          ${headerBoxes}
        </div>
      </div>
    </div>`;

  const emptyHeaderHtml = `<div style="height:${headerBlockMm}mm"></div>`;

  const pageNumStripTmpl = showPn && pn.location === "footer"
    ? `<div class="pn-strip" style="height:${pnStripMm}mm;padding:0 ${pageSetup.margins.right}mm 0 ${pageSetup.margins.left}mm;font-size:10pt;color:#64748b;display:flex;align-items:center;justify-content:${
        pn.position === "left" ? "flex-start" : pn.position === "right" ? "flex-end" : "center"
      }"><span data-pagenum></span></div>`
    : "";

  const footerHtml = `
    ${pageNumStripTmpl}
    <div class="sheet-footer" data-footer style="position:relative;padding-bottom:${pageSetup.margins.bottom}mm;height:${pageSetup.margins.bottom + pageSetup.footerHeight}mm;box-sizing:border-box">
      <div style="position:absolute;inset:0;${bgCss(footerBackground)}"></div>
      <div style="position:relative;padding:0 ${pageSetup.margins.right}mm 0 ${pageSetup.margins.left}mm">
        <div style="position:relative;width:${contentW}mm;height:${pageSetup.footerHeight}mm">
          ${footerBoxes}
        </div>
      </div>
    </div>`;

  const emptyFooterHtml = `<div style="height:${pageSetup.margins.bottom + pageSetup.footerHeight + pnStripMm}mm"></div>`;

  const bodyCellStyle = `padding:${bodyPadMm}mm ${pageSetup.margins.right}mm ${bodyPadMm}mm ${pageSetup.margins.left}mm;height:${bodyH_mm + bodyPadMm * 2}mm;box-sizing:border-box;overflow:hidden;background:#fff;`;

  // Page template with placeholders so JS can swap header/footer based on scope.
  const pageTemplate = `
    <section class="sheet">
      <div data-slot="header">${headerHtml}</div>
      <div class="body-cell" style="${bodyCellStyle}">
        <div class="body-content"></div>
      </div>
      <div data-slot="footer">${footerHtml}</div>
    </section>`;

  const pnFormat = pn.format;
  const pnFormatFn = `function fmt(p, t){switch(${JSON.stringify(pnFormat)}){case 'n':return String(p);case 'page-n':return 'Page '+p;default:return 'Page '+p+' of '+t;}}`;

  const headerScope = pageSetup.headerScope ?? "all";
  const footerScope = pageSetup.footerScope ?? "all";
  const scopeFn = `function shows(scope,p,total){if(scope==='all')return true;if(scope==='firstOnly')return p===1;if(scope==='exceptFirst')return p>1;return true;}`;

  const HEADER_HTML_JSON = JSON.stringify(headerHtml);
  const EMPTY_HEADER_JSON = JSON.stringify(emptyHeaderHtml);
  const FOOTER_HTML_JSON = JSON.stringify(footerHtml);
  const EMPTY_FOOTER_JSON = JSON.stringify(emptyFooterHtml);

  const printOnLoad = opts.forPrint
    ? `setTimeout(function(){ try { window.focus(); window.print(); } catch(e){} }, 250);`
    : "";

  const rootStyles = opts.forPrint
    ? `
    @page { size: ${pageSetup.size} ${pageSetup.orientation}; margin: 0; }
    html, body { margin: 0; padding: 0; background: #fff; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    .workspace { display: flex; flex-direction: column; align-items: center; }
    .sheet {
      width: ${pageW}mm;
      height: ${pageH}mm;
      background: #fff;
      display: flex;
      flex-direction: column;
      overflow: hidden;
      position: relative;
      page-break-after: always;
      break-after: page;
    }
    .sheet:last-child { page-break-after: auto; break-after: auto; }
    `
    : `
    html, body { margin: 0; padding: 0; background: #2a2a2a; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    body { padding: 24px 0 32px; min-height: 100vh; }
    .workspace { display: flex; flex-direction: column; align-items: center; gap: 20px; }
    .sheet {
      width: ${pageW}mm;
      height: ${pageH}mm;
      background: #fff;
      box-shadow: 0 10px 30px rgba(0,0,0,0.45), 0 2px 6px rgba(0,0,0,0.35);
      display: flex;
      flex-direction: column;
      overflow: hidden;
      position: relative;
    }
    `;

  return `<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<title>${escapeHtml(template.name)}${opts.forPrint ? "" : " — Preview"}</title>
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="${GOOGLE_FONTS_HREF}" rel="stylesheet" />
<style>
  * { box-sizing: border-box; }
  ${rootStyles}
  .sheet .body-cell { flex: 0 0 auto; }
  .body-content { font-family: ${FONT_FAMILIES.sans}; font-size: 11pt; line-height: 1.5; color: #0f172a; text-align: left; height: 100%; overflow: hidden; hyphens: auto; word-wrap: break-word; overflow-wrap: break-word; }
  .body-content p { margin: 0 0 8pt; }
  .body-content h1,.body-content h2,.body-content h3,.body-content h4 { margin: 12pt 0 6pt; page-break-after: avoid; break-after: avoid; }
  .body-content ul, .body-content ol { margin: 0 0 8pt; padding-left: 24pt; }
  .body-content li { margin: 0 0 2pt; }
  .body-content blockquote { margin: 0 0 8pt 16pt; padding-left: 8pt; border-left: 2pt solid #cbd5e1; color: #475569; }
  .body-content img { max-width: 100%; height: auto; }
  .body-content table { border-collapse: collapse; width: 100%; }
  .body-content td, .body-content th { border: 1px solid #cbd5e1; padding: 4pt 6pt; vertical-align: top; }
  #__source, #__measure { position: absolute; left: -99999px; top: 0; visibility: hidden; }
  #__measure { width: ${contentW}mm; font-family: ${FONT_FAMILIES.sans}; font-size: 11pt; line-height: 1.5; }
</style>
</head>
<body>
<div class="workspace" id="__pages"></div>
<div id="__source"><div class="body-content">${bodyHtml || "<p></p>"}</div></div>
<div id="__measure"></div>
<template id="__page-template">${pageTemplate}</template>
<script>
(function(){
  ${pnFormatFn}
  ${scopeFn}
  var HEADER_HTML = ${HEADER_HTML_JSON};
  var EMPTY_HEADER = ${EMPTY_HEADER_JSON};
  var FOOTER_HTML = ${FOOTER_HTML_JSON};
  var EMPTY_FOOTER = ${EMPTY_FOOTER_JSON};
  var HEADER_SCOPE = ${JSON.stringify(headerScope)};
  var FOOTER_SCOPE = ${JSON.stringify(footerScope)};

  function paginate(){
    var source = document.querySelector('#__source .body-content');
    var measure = document.getElementById('__measure');
    var container = document.getElementById('__pages');
    var tmpl = document.getElementById('__page-template');
    var bodyHmm = ${bodyH_mm};
    var probe = document.createElement('div');
    probe.style.cssText = 'position:absolute;visibility:hidden;height:100mm;width:0';
    document.body.appendChild(probe);
    var pxPerMm = probe.getBoundingClientRect().height / 100;
    probe.remove();
    var bodyH = bodyHmm * pxPerMm;

    var kids = Array.from(source.children);
    var pages = [[]];
    var used = 0;
    for (var i=0;i<kids.length;i++){
      var child = kids[i];
      measure.innerHTML = '';
      var clone = child.cloneNode(true);
      measure.appendChild(clone);
      var h = clone.getBoundingClientRect().height;
      if (used + h > bodyH && used > 0){
        pages.push([]);
        used = 0;
      }
      pages[pages.length-1].push(child);
      used += h;
    }
    measure.remove();
    var total = pages.length;
    for (var p=0; p<pages.length; p++){
      var node = tmpl.content.firstElementChild.cloneNode(true);
      var mount = node.querySelector('.body-content');
      for (var j=0; j<pages[p].length; j++) mount.appendChild(pages[p][j]);
      var pageNum = p+1;
      // Apply header/footer scope
      var hSlot = node.querySelector('[data-slot="header"]');
      hSlot.innerHTML = shows(HEADER_SCOPE, pageNum, total) ? HEADER_HTML : EMPTY_HEADER;
      var fSlot = node.querySelector('[data-slot="footer"]');
      fSlot.innerHTML = shows(FOOTER_SCOPE, pageNum, total) ? FOOTER_HTML : EMPTY_FOOTER;
      var pnEl = node.querySelector('[data-pagenum]');
      if (pnEl) pnEl.textContent = fmt(pageNum, total);
      container.appendChild(node);
    }
    document.getElementById('__source').remove();
    ${printOnLoad}
  }
  if (document.fonts && document.fonts.ready){
    document.fonts.ready.then(paginate);
  } else {
    window.addEventListener('load', paginate);
  }
})();
</script>
</body>
</html>`;
}

export function buildPrintHtml(template: LetterheadTemplate, bodyHtml: string): string {
  return buildPaginatedHtml(template, bodyHtml, { forPrint: true });
}

export function buildPreviewHtml(template: LetterheadTemplate, bodyHtml: string): string {
  return buildPaginatedHtml(template, bodyHtml, { forPrint: false });
}

export function printTemplate(template: LetterheadTemplate, bodyHtml: string) {
  const html = buildPrintHtml(template, bodyHtml);
  const w = window.open("", "_blank", "width=900,height=1200");
  if (!w) {
    alert("Please allow pop-ups to print.");
    return;
  }
  w.document.open();
  w.document.write(html);
  w.document.close();
  // Pagination script triggers window.print() itself once fonts are ready.
}

// Re-export helpers referenced elsewhere.
export { formatPageNumber };
