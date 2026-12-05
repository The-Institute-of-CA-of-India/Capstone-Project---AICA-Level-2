import { button, make } from "./dom";

/**
 * @fileoverview Confirmation bottom sheet. Har action pehle yahan batata hai ki kya hoga;
 * confirm dabane tak kuch nahi chalta.
 */

export interface ConfirmSpec {
  title: string;
  /** Confirm karne par kya-kya hoga */
  effects: string[];
  /** Jo message bheja/save hoga, bubble mein */
  preview?: string;
  /** Jin chats/naamon par asar padega */
  recipients?: string[];
  confirmLabel: string;
  tone: "go" | "danger";
  /** Diya ho toh tick kiye bina confirm band rehta hai */
  acknowledge?: string;
}

export function openSheet(doc: Document, spec: ConfirmSpec, onConfirm: () => void): void {
  if (doc.querySelector("dialog.sheet")) return;

  const dialog = make("dialog", "sheet", undefined, doc);
  const close = () => {
    dialog.close?.();
    dialog.remove();
  };

  const title = make("h2", "", spec.title, doc);
  title.id = "sheet-title";
  dialog.setAttribute("aria-labelledby", title.id);
  const body = make("div", "sheet-body", undefined, doc);

  if (spec.recipients?.length) {
    const chips = make("ul", "chips", undefined, doc);
    for (const name of spec.recipients) chips.append(make("li", "chip", name, doc));
    body.append(chips);
  }
  if (spec.preview) {
    const wall = make("div", "wall", undefined, doc);
    wall.append(make("p", "bubble", spec.preview, doc));
    body.append(wall);
  }
  const effects = make("ul", "effects", undefined, doc);
  for (const line of spec.effects) effects.append(make("li", "", line, doc));
  body.append(effects);

  let tick: HTMLInputElement | null = null;
  const footer = make("div", "sheet-actions", undefined, doc);
  const confirm = button(
    spec.confirmLabel,
    spec.tone === "danger" ? "btn danger" : "btn go",
    () => {
      if (!dialog.isConnected || confirm.disabled) return;
      close();
      // Isi click ke andar, bina await: browser permission prompt ko user gesture chahiye
      onConfirm();
    },
    doc
  );
  const cancel = button("Cancel", "btn quiet", close, doc);
  footer.append(cancel, confirm);

  dialog.append(title, body);
  if (spec.acknowledge) {
    const label = make("label", "check ack", undefined, doc);
    tick = make("input", "", undefined, doc);
    tick.type = "checkbox";
    confirm.disabled = true;
    tick.addEventListener("change", () => (confirm.disabled = !tick?.checked));
    label.append(tick, make("span", "", spec.acknowledge, doc));
    dialog.append(label);
  }
  dialog.append(footer);
  dialog.addEventListener("cancel", (e) => {
    e.preventDefault();
    close();
  });

  doc.body.append(dialog);
  // jsdom mein showModal nahi hota
  if (dialog.showModal) dialog.showModal();
  else dialog.setAttribute("open", "");
  // Galti se Enter dabne par kuch na ho
  cancel.focus();
}

export interface Choice {
  label: string;
  hint?: string;
  tone?: "go" | "danger" | "quiet";
  /** true = checkbox tick kiye bina band */
  needsTick?: boolean;
  onPick(): void;
}

/** Jab ek se zyada raaste hon: har raasta ek button, saath mein ek line ki wajah. */
export function openChoices(
  doc: Document,
  spec: { title: string; body?: HTMLElement[]; choices: Choice[]; acknowledge?: string; closeLabel?: string }
): void {
  doc.querySelector("dialog.sheet")?.remove();
  const dialog = make("dialog", "sheet", undefined, doc);
  const close = () => {
    dialog.close?.();
    dialog.remove();
  };
  const body = make("div", "sheet-body", undefined, doc);
  body.append(...(spec.body ?? []));

  const gated: HTMLButtonElement[] = [];
  const list = make("div", "choices", undefined, doc);
  for (const choice of spec.choices) {
    const tone = choice.tone ?? "quiet";
    const pick = button(choice.label, `btn ${tone === "quiet" ? "quiet" : tone} wide`, () => {
      if (!dialog.isConnected || pick.disabled) return;
      close();
      choice.onPick();
    }, doc);
    list.append(pick);
    if (choice.hint) list.append(make("p", "muted hint", choice.hint, doc));
    if (choice.needsTick && spec.acknowledge) {
      pick.disabled = true;
      gated.push(pick);
    }
  }
  if (spec.acknowledge) {
    const label = make("label", "check ack", undefined, doc);
    const tick = make("input", "", undefined, doc);
    tick.type = "checkbox";
    tick.addEventListener("change", () => gated.forEach((b) => (b.disabled = !tick.checked)));
    label.append(tick, make("span", "", spec.acknowledge, doc));
    body.append(label);
  }
  body.append(list);

  const footer = make("div", "sheet-actions", undefined, doc);
  const cancel = button(spec.closeLabel ?? "Close", "btn quiet", close, doc);
  footer.append(cancel);
  dialog.append(make("h2", "", spec.title, doc), body, footer);
  dialog.addEventListener("cancel", (e) => {
    e.preventDefault();
    close();
  });
  doc.body.append(dialog);
  if (dialog.showModal) dialog.showModal();
  else dialog.setAttribute("open", "");
  cancel.focus();
}
