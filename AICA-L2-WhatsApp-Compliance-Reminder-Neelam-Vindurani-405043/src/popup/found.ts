import { PORTAL_SOURCES } from "../shared/portals";
import type { FoundDeadline, RecipientSet, ScanWindow } from "../shared/types";
import { button, byId, make } from "./dom";
import { withIcon } from "./icons";
import type { ChoiceContext } from "./resolve";
import { openSheet } from "./sheet";

/**
 * @fileoverview "Deadlines" tab: duration chuno, portals chuno, results mein se jo chahiye
 * tick karo. Kuch bhi apne aap queue mein nahi jaata.
 */

const KIND_LABEL: Record<FoundDeadline["kind"], string> = { extended: "Extended", due: "Due", effective: "Starts from" };
let results: FoundDeadline[] = [];
let kind: "all" | FoundDeadline["kind"] = "all";
const ticked = new Set<string>();

const select = (id: string) => byId<HTMLSelectElement>(id);
const dmy = (iso: string) => iso.split("-").reverse().join("/");

function shown(): FoundDeadline[] {
  const words = byId<HTMLInputElement>("found-search").value.trim().toLowerCase();
  return results.filter((f) => (kind === "all" || f.kind === kind) && (!words || `${f.category} ${f.context}`.toLowerCase().includes(words)));
}

function renderResults(): void {
  const list = shown();
  byId("found-add").textContent = ticked.size ? `Add selected (${ticked.size})` : "Add selected";
  byId<HTMLButtonElement>("found-add").disabled = ticked.size === 0;
  withIcon(byId("found-add"), "plus");
  if (list.length === 0) {
    byId("found-list").replaceChildren(make("p", "empty", results.length ? "Nothing matches this filter." : "No dates in this window. Widen the duration and search again."));
    return;
  }
  byId("found-list").replaceChildren(
    ...list.slice(0, 200).map((f) => {
      const row = make("label", "found");
      const box = make("input");
      box.type = "checkbox";
      box.checked = ticked.has(f.id);
      box.addEventListener("change", () => {
        if (box.checked) ticked.add(f.id);
        else ticked.delete(f.id);
        renderResults();
      });
      const text = make("span", "found-text");
      const head = make("span", "found-head");
      head.append(make("strong", "", dmy(f.iso)), make("span", `state kind-${f.kind}`, KIND_LABEL[f.kind]), make("span", "state", f.category));
      const source = PORTAL_SOURCES.find((s) => s.id === f.sourceId)?.label ?? f.sourceId;
      const from = f.previousIso ? ` Earlier date: ${dmy(f.previousIso)}.` : "";
      const published = f.published ? ` Published ${dmy(f.published)}.` : "";
      text.append(head, make("span", "found-context", f.context), make("span", "muted", `${source}.${published}${from}`));
      row.append(box, text);
      return row;
    })
  );
}

export function renderScanSetup(origins: string[], sets: RecipientSet[], onAllow: (pattern: string, host: string) => void): void {
  const unticked = new Set([...document.querySelectorAll<HTMLInputElement>("#scan-sources input:not(:checked)")].map((i) => i.value));
  byId("scan-sources").replaceChildren(
    ...PORTAL_SOURCES.map((s) => {
      const row = make("div", "portal");
      const label = make("label", "check");
      const box = make("input");
      box.type = "checkbox";
      box.value = s.id;
      const allowed = origins.includes(s.pattern);
      box.disabled = !allowed;
      box.checked = allowed && !unticked.has(s.id);
      const name = make("span", "chat-name");
      name.append(make("strong", "", s.label), make("span", "muted", s.what));
      label.append(box, name);
      row.append(label, allowed ? make("span", "state sent", "Allowed") : button("Allow", "btn quiet small", () => onAllow(s.pattern, s.host)));
      return row;
    })
  );
  const chosen = select("found-target").value;
  const rules = make("option", "", "Whoever my rules say");
  rules.value = "";
  select("found-target").replaceChildren(
    rules,
    ...sets.map((s) => {
      const opt = make("option", "", s.name);
      opt.value = s.id;
      return opt;
    })
  );
  select("found-target").value = sets.some((s) => s.id === chosen) ? chosen : "";
}

export function wireFound(ctx: ChoiceContext): void {
  const search = () =>
    ctx.attempt(async () => {
      const sourceIds = [...document.querySelectorAll<HTMLInputElement>("#scan-sources input:checked")].map((i) => i.value);
      if (sourceIds.length === 0) return ctx.notify("Allow and tick at least one source first.", "bad");
      const window: ScanWindow = {
        aheadDays: Number(select("scan-ahead").value),
        pastDays: Number(select("scan-past").value),
        publishedDays: Number(select("scan-published").value),
      };
      ctx.notify("Reading the sources…", "busy");
      const res = await ctx.send<{ ok: boolean; found?: FoundDeadline[]; failures?: string[]; error?: string }>("SCAN_PORTALS", { sourceIds, window });
      if (!res.ok || !res.found) return ctx.notify(res.error ?? "The search did not work.", "bad");
      results = res.found;
      ticked.clear();
      byId("found-panel").classList.remove("hidden");
      const failed = res.failures?.length ? ` Could not read: ${res.failures.join(", ")}.` : "";
      ctx.notify(`${results.length} dates found. Tick the ones you want.${failed}`, failed ? "bad" : "good");
      renderResults();
    });

  byId("scan-btn").addEventListener("click", search);
  byId("found-search").addEventListener("input", renderResults);
  for (const chip of document.querySelectorAll<HTMLButtonElement>(".kind")) {
    chip.addEventListener("click", () => {
      kind = (chip.dataset.kind ?? "all") as typeof kind;
      document.querySelectorAll(".kind").forEach((c) => c.setAttribute("aria-pressed", String(c === chip)));
      renderResults();
    });
  }
  byId("found-all").addEventListener("click", () => {
    const list = shown().slice(0, 100);
    const every = list.every((f) => ticked.has(f.id));
    for (const f of list) {
      if (every) ticked.delete(f.id);
      else ticked.add(f.id);
    }
    renderResults();
  });
  byId("found-add").addEventListener("click", () => {
    const items = results.filter((f) => ticked.has(f.id));
    const target = select("found-target");
    openSheet(
      document,
      {
        title: `Add ${items.length} reminder${items.length === 1 ? "" : "s"}?`,
        recipients: [target.selectedOptions[0]?.textContent ?? ""],
        effects: [
          ...items.slice(0, 6).map((f) => `${dmy(f.iso)} ${f.category}${f.kind === "effective" ? " (a start date, not a due date)" : ""}`),
          ...(items.length > 6 ? [`and ${items.length - 6} more`] : []),
          "They wait for your approval. Nothing is sent.",
        ],
        confirmLabel: "Add reminders",
        tone: "go",
      },
      () =>
        ctx.attempt(async () => {
          const res = await ctx.send<{ ok: boolean; added: number; duplicates: number; noRule: number; error?: string }>("ADD_FOUND", {
            items,
            setId: target.value,
          });
          if (!res.ok) return ctx.notify(res.error ?? "Could not add.", "bad");
          const extra = `${res.duplicates ? ` ${res.duplicates} were already there.` : ""}${res.noRule ? ` ${res.noRule} had no matching rule; choose a set instead.` : ""}`;
          ctx.notify(`${res.added} added to Reminders.${extra}`, res.added ? "good" : "bad");
          ticked.clear();
          renderResults();
          await ctx.refresh();
        })
    );
  });
}
