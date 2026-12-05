/**
 * @fileoverview Inline SVG icons (createElementNS se; koi markup parse nahi hota).
 * Label text DOM mein rehta hai: screen reader aur tooltip ke liye.
 */

const PATHS = {
  bell: "M6 9a6 6 0 0112 0c0 5 2 6 2 6H4s2-1 2-6M10 19a2 2 0 004 0",
  people: "M9 11a4 4 0 100-8 4 4 0 000 8zM2 21c0-4 3-6 7-6s7 2 7 6M16 3.5a4 4 0 010 7M18 15c2.5.6 4 2.500 4 6",
  rules: "M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01",
  spark: "M12 3l1.800 5.200L19 10l-5.200 1.800L12 17l-1.800-5.200L5 10l5.200-1.800zM19 15l.8 2.200L22 18l-2.200.8L19 21l-.8-2.200L16 18l2.200-.8z",
  clock: "M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3 2",
  expand: "M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7",
  lock: "M6 11h12v10H6zM8 11V8a4 4 0 018 0v3",
  send: "M3 11l18-8-8 18-2-8z",
  flask: "M9 3h6M10 3v6L4 19a1.500 1.500 0 001.300 2h13.400a1.500 1.500 0 001.300-2L14 9V3M7 15h10",
  edit: "M4 20h4L19 9l-4-4L4 16zM13 7l4 4",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14M10 11v6M14 11v6",
  again: "M4 12a8 8 0 0114-5.300L20 9M20 4v5h-5M20 12a8 8 0 01-14 5.300L4 15M4 20v-5h5",
  choose: "M4 12l5 5L20 6",
  portal: "M3 21h18M5 21V10M19 21V10M9 21v-7M15 21v-7M2 10l10-7 10 7z",
  search: "M11 18a7 7 0 100-14 7 7 0 000 14zM20 20l-4-4",
  plus: "M12 5v14M5 12h14",
  group: "M8 11a3 3 0 100-6 3 3 0 000 6zM16 11a3 3 0 100-6 3 3 0 000 6zM2 20c0-3 3-5 6-5s6 2 6 5M14 15.500c3-.8 8 .8 8 4.500",
  save: "M5 3h11l3 3v15H5zM8 3v6h7V3M8 21v-7h8v7",
  list: "M12 3v12M7 10l5 5 5-5M4 21h16",
  copy: "M9 9h11v12H9zM5 15H4V3h11v2",
} as const;

export type IconName = keyof typeof PATHS;

export function icon(name: IconName, doc: Document = document): SVGSVGElement {
  const NS = "http://www.w3.org/2000/svg";
  const svg = doc.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", `icon icon-${name}`);
  svg.setAttribute("aria-hidden", "true");
  const path = doc.createElementNS(NS, "path");
  path.setAttribute("d", PATHS[name]);
  svg.append(path);
  return svg;
}

/** Icon aage lagata hai. `only` par label chhup jata hai, par title/aria mein rehta hai. */
export function withIcon<T extends HTMLElement>(el: T, name: IconName, only = false): T {
  const label = el.textContent?.trim() ?? "";
  if (only) {
    const hidden = el.ownerDocument.createElement("span");
    hidden.className = "sr-only";
    hidden.textContent = label;
    el.replaceChildren(icon(name, el.ownerDocument), hidden);
    el.classList.add("icon-only");
    if (!el.title) el.title = label;
  } else {
    el.prepend(icon(name, el.ownerDocument));
    el.classList.add("with-icon");
  }
  return el;
}

/** HTML mein `data-icon="name"` (aur `data-icon-only`) wale elements sajata hai. */
export function decorate(root: Document): void {
  for (const el of root.querySelectorAll<HTMLElement>("[data-icon]")) {
    withIcon(el, el.dataset.icon as IconName, el.dataset.iconOnly !== undefined);
  }
}
