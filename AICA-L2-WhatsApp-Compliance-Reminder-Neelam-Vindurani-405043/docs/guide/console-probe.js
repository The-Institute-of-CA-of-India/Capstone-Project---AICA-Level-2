// WhatsApp Web DevTools console mein paste karein. Pehle: test group ka Group info kholein, search box mein koi naam likhein. Sirf page ka DHANCHA nikalta hai:
// har letter "x" aur har digit "0" ban jata hai, links/photos ke address nahi liye jaate.
(() => {
  const mask = (t) => String(t || "").replace(/\p{L}/gu, "x").replace(/\p{N}/gu, "0").replace(/\p{Extended_Pictographic}/gu, "e").slice(0, 40);
  const SAFE = ["data-testid", "role", "data-tab", "contenteditable", "type", "data-icon", "aria-selected"];
  const line = (el, depth) => {
    const attrs = SAFE.filter((a) => el.hasAttribute(a)).map((a) => `${a}=${el.getAttribute(a).replace(/\d{4,}/g, "0")}`);
    for (const a of ["aria-label", "title", "placeholder"]) if (el.hasAttribute(a)) attrs.push(`${a}=${mask(el.getAttribute(a))}`);
    const own = [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent.trim()).join(" ");
    return `${"  ".repeat(depth)}${el.tagName.toLowerCase()} ${attrs.join(" ")}${own ? ` "${mask(own)}"` : ""}`;
  };
  const walk = (el, depth, out, max) => {
    if (!el || depth > max || out.length > 400) return out;
    if (el.tagName !== "svg" && el.tagName !== "path") out.push(line(el, depth));
    [...el.children].slice(0, 8).forEach((c) => walk(c, depth + 1, out, max));
    return out;
  };
  const part = (name, el, max) => [`### ${name}${el ? "" : " (not found)"}`, ...(el ? walk(el, 0, [], max) : [])];
  const panel = document.querySelector('[data-testid="chat-info-drawer"]');
  const members = panel ? [...panel.querySelectorAll('[data-testid="cell-frame-container"], [role="listitem"]')] : [];
  const results = [...document.querySelectorAll('#side [data-testid="cell-frame-container"]')];
  const box = document.querySelector('#side input[data-tab="3"]');
  const report = [
    `member rows in panel: ${members.length}`,
    ...part("member row 1", members[0], 9),
    ...part("member row 2", members[1], 9),
    `### sidebar: search box has text: ${Boolean(box && box.value)}, rows: ${results.length}`,
    ...part("first sidebar row or search result", results[0], 9),
    ...part("list around the first row", results[0] && results[0].parentElement.parentElement, 3),
  ].join("\n");
  console.log(report);
  copy(report);
  return "Copied. Paste it in the chat.";
})();
