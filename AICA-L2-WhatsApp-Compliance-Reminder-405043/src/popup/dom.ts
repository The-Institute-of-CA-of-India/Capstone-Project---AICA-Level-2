/** @fileoverview Chhote DOM helpers. Saara text textContent se jaata hai, markup kabhi parse nahi hota. */

export function byId<T extends HTMLElement>(id: string): T {
  const el = document.getElementById(id);
  if (!el) throw new Error(`Missing element #${id}`);
  return el as T;
}

export function make<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className = "",
  text?: string,
  doc: Document = document
): HTMLElementTagNameMap[K] {
  const el = doc.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
}

export function button(label: string, className: string, onClick: () => void, doc: Document = document): HTMLButtonElement {
  const el = make("button", className, label, doc);
  el.type = "button";
  el.addEventListener("click", onClick);
  return el;
}
