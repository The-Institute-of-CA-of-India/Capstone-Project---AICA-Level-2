/* Page extractor: runs inside web pages (via scripting.executeScript or as a content script). */
function pageExtractor(mode) {
  const clean = (s) => String(s || "").replace(/\s+/g, " ").trim();
  const norm = (s) => clean(s).toLowerCase().replace(/[^a-z0-9]/g, "");
  const visible = (el) => !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);

  if (mode === "tables") {
    return [...document.querySelectorAll("table")]
      .filter(visible)
      .map((t) => {
        const rows = [...t.rows]
          .map((r) => [...r.cells].map((c) => clean(c.innerText)))
          .filter((r) => r.some((c) => c));
        let title = clean(t.caption && t.caption.innerText);
        if (!title) {
          // nearest heading-like text above the table
          let p = t;
          for (let i = 0; i < 6 && p && !title; i++) {
            let s = p.previousElementSibling;
            while (s && !title) {
              const txt = clean(s.innerText);
              if (txt && txt.length < 90) title = txt;
              s = s.previousElementSibling;
            }
            p = p.parentElement;
          }
        }
        return { title, rows };
      })
      .filter((t) => t.rows.length >= 2 && Math.max(...t.rows.map((r) => r.length)) >= 2);
  }

  if (mode === "gstins") {
    const re = /\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z][A-Z0-9][0-9A-Z]\b/g;
    return [...new Set((document.body.innerText.toUpperCase().match(re) || []))];
  }

  // mode === "details": label / value pairs as shown on GST portal pages
  const LABELS = [
    "GSTIN/UIN", "Legal Name of Business", "Trade Name", "Effective Date of registration",
    "Effective Date of Cancellation", "Date of Cancellation", "Constitution of Business",
    "GSTIN / UIN Status", "Taxpayer Type", "Administrative Office", "Other Office",
    "Principal Place of Business", "Whether Aadhaar Authenticated?", "Whether e-KYC Verified?",
    "Nature Of Core Business Activity", "Nature of Business Activities", "Field Visit Conducted?",
    "Date of Registration", "State Jurisdiction", "Centre Jurisdiction", "Return Filing Frequency",
    "Additional Place of Business"
  ].sort((a, b) => b.length - a.length);
  const labelSet = new Set(LABELS.map(norm));
  const found = {};

  const nextText = (el) => {
    if (el.tagName === "TH" || el.tagName === "TD") {
      const cell = el.nextElementSibling;
      if (cell) return clean(cell.innerText);
    }
    let node = el;
    for (let lvl = 0; lvl < 4 && node; lvl++) {
      let s = node.nextElementSibling;
      while (s) {
        const t = clean(s.innerText);
        if (t) return labelSet.has(norm(t)) ? "" : t;
        s = s.nextElementSibling;
      }
      node = node.parentElement;
      if (node && clean(node.innerText).length > 400) break;
    }
    return "";
  };

  for (const el of document.body.querySelectorAll("*")) {
    if (!visible(el) || el.children.length > 3) continue;
    const t = clean(el.innerText);
    if (!t || t.length > 160) continue;
    const n = norm(t);
    for (const label of LABELS) {
      if (found[label]) continue;
      const nl = norm(label);
      let value = "";
      if (n === nl || n === nl + "s") value = nextText(el);
      else if (n.startsWith(nl) && t.includes(":")) value = clean(t.slice(t.indexOf(":") + 1));
      else continue;
      if (value && value.length < 400) found[label] = value;
      break;
    }
  }
  return found;
}

