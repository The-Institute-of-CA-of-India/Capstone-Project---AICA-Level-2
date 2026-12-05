import { groupChanges } from "../shared/members";
import { parseRuleText, ruleGuide } from "../shared/ruleText";
import type { FilingCategory } from "../shared/types";
import type { AuditEntry, DispatchQueueItem, RecipientMember, RecipientSet, TrashEntry, WhatsAppState } from "../shared/types";
import { button, byId, make } from "./dom";
import { chooseTab, type ChoiceContext, type TabInfo } from "./resolve";
import { openChoices, openSheet } from "./sheet";
import { aiConnected, aiProblem, offerRewrite, renderAiChip, wireAiHelpers, type AiState } from "./aiAssist";

/** @fileoverview Seedha message, WhatsApp status banner, history, group compare, rule guide aur shortcuts. */

const input = (id: string) => byId<HTMLInputElement>(id);
const area = (id: string) => byId<HTMLTextAreaElement>(id);
const WA_URL = "https://web.whatsapp.com/";

export const RULE_GUIDE = ruleGuide();

let askedForTab = false;

/** Login aur tab ki haalat; sirf screen se pata karte hain, koi session data nahi padhte. */
export async function checkWhatsApp(ctx: ChoiceContext): Promise<void> {
  const bar = byId("wa-banner");
  const show = (text: string, label: string, action: () => void) => {
    byId("wa-banner-text").textContent = text;
    const btn = byId<HTMLButtonElement>("wa-banner-btn");
    btn.textContent = label;
    btn.onclick = action;
    bar.classList.remove("hidden");
  };
  const res = await ctx.send<{ tabs?: TabInfo[]; chosen?: number | null }>("WA_TABS");
  const tabs = res.tabs ?? [];
  const pick = () => ctx.attempt(() => chooseTab(ctx, () => ctx.attempt(ctx.refresh)));
  if (tabs.length === 0) return show("WhatsApp Web is not open.", "Open WhatsApp", () => ctx.openUrl(WA_URL));
  if (!res.chosen) {
    show(`${tabs.length} WhatsApp tabs are open.`, "Choose tab", pick);
    if (!askedForTab && !document.querySelector("dialog.sheet")) {
      askedForTab = true;
      pick();
    }
    return;
  }
  const { state } = await ctx.send<{ state?: WhatsAppState }>("WA_STATE");
  const goThere = () => ctx.attempt(async () => void (await ctx.send("WA_USE_TAB", { id: res.chosen })));
  if (state === "ready") return void bar.classList.add("hidden");
  if (state === "logged_out") return show("Please log in to WhatsApp Web first (scan the code).", "Show tab", goThere);
  if (state === "other_window") return show("WhatsApp is open in another window. Click Use here there.", "Show tab", goThere);
  if (state === "loading") return show("WhatsApp Web is still loading.", "Check again", () => ctx.attempt(ctx.refresh));
  show("The WhatsApp tab is not answering. Reload it (F5).", "Show tab", goThere);
}

export function editMessage(ctx: ChoiceContext, item: DispatchQueueItem, draft = item.messageText): void {
  const box = make("textarea", "guide");
  box.rows = 6;
  box.maxLength = 2000;
  box.value = draft;
  box.setAttribute("aria-label", "Message");
  openChoices(document, {
    title: "Edit this message",
    body: [box],
    closeLabel: "Cancel",
    choices: [
      {
        label: "Improve with AI",
        onPick: () => offerRewrite(ctx, box.value, (text) => editMessage(ctx, item, text), () => byId<HTMLButtonElement>("ai-chip").click()),
      },
      {
        label: "Save message",
        tone: "go",
        onPick: () =>
          ctx.attempt(async () => {
            const res = await ctx.send<{ ok: boolean; error?: string }>("EDIT_MESSAGE", { id: item.id, messageText: box.value });
            ctx.notify(res.ok ? "Message saved. Nothing was sent." : (res.error ?? "It did not work."), res.ok ? "good" : "bad");
            await ctx.refresh();
          }),
      },
    ],
  });
}

export function renderHistory(ctx: ChoiceContext, audit: AuditEntry[], trash: TrashEntry[]): void {
  const label = (t: TrashEntry) =>
    t.kind === "set" ? `Set "${t.value.name}"` : t.kind === "rule" ? `Rule ${t.value.categories.join(", ")}` : `Reminder for "${t.value.targetSetName}"`;
  const restore = (t: TrashEntry) =>
    openSheet(
      document,
      { title: `Restore ${label(t)}?`, effects: ["It comes back as it was. Nothing is sent."], confirmLabel: "Restore", tone: "go" },
      () =>
        ctx.attempt(async () => {
          const res = await ctx.send<{ ok: boolean; error?: string }>("RESTORE", { id: t.id });
          ctx.notify(res.ok ? "Restored." : (res.error ?? "It did not work."), res.ok ? "good" : "bad");
          await ctx.refresh();
        })
    );
  byId("trash-list").replaceChildren(
    ...[...trash].reverse().map((t) => {
      const row = make("div", "chat chat-head");
      const text = make("div", "chat-name");
      text.append(make("strong", "", label(t)), make("span", "muted", `Removed ${new Date(t.at).toLocaleString("en-IN")}`));
      row.append(text, button("Restore", "btn quiet small", () => restore(t)));
      return row;
    })
  );
  const log = byId("audit-list");
  log.replaceChildren(make("h2", "", "What happened"));
  if (audit.length === 0) log.append(make("p", "muted", "Nothing yet."));
  for (const entry of [...audit].reverse().slice(0, 60)) {
    const row = make("div", "history");
    const time = make("time", "", new Date(entry.timestamp).toLocaleString("en-IN", { dateStyle: "short", timeStyle: "short" }));
    row.append(time, make("span", "", `${entry.action.replace(/_/g, " ").toLowerCase()}: ${entry.detail}`));
    log.append(row);
  }
}

/** Group se dobara padhkar batata hai ki aapne kya badla aur group mein kya badla. */
export function compareWithGroup(ctx: ChoiceContext, set: RecipientSet): void {
  ctx.attempt(async () => {
    const res = await ctx.send<{ ok: boolean; groupName?: string; members?: RecipientMember[]; total?: number; error?: string }>(
      "CAPTURE_OPEN_GROUP"
    );
    if (!res.ok || !res.members) return ctx.notify(res.error ?? "Open the group's info panel in WhatsApp first.", "bad");
    if (res.groupName !== set.sourceGroupName) {
      return ctx.notify(`Open the group "${set.sourceGroupName}". The open one is "${res.groupName}".`, "bad");
    }
    // Adhoori list se compare karne par log galti se "left" dikhte hain
    if (res.total) return ctx.notify(`Only ${res.members.length} of ${res.total} members are on screen. Open the full list first.`, "bad");
    const current = res.members;
    const diff = groupChanges(set.members, set.groupSnapshot ?? [], current);
    const line = (title: string, list: RecipientMember[]) =>
      make("p", "note warn", `${title}: ${list.map((m) => m.name).join(", ") || "nobody"}`);
    const removed = new Set(diff.removedByYou.map((m) => m.name));
    const members = [...current.filter((m) => !removed.has(m.name)), ...diff.addedByYou];
    const apply = () =>
      ctx.attempt(async () => {
        const saved = await ctx.send<{ ok: boolean; error?: string }>("SAVE_SET", { ...set, members, groupSnapshot: current, updatedAt: Date.now() });
        ctx.notify(saved.ok ? "Set updated." : (saved.error ?? "It did not work."), saved.ok ? "good" : "bad");
        await ctx.refresh();
      });
    openChoices(document, {
      title: `"${set.name}" compared with the group`,
      body: [
        line("You added (not in the group)", diff.addedByYou),
        line("You left out", diff.removedByYou),
        line("New in the group", diff.joinedGroup),
        line("Left the group", diff.leftGroup),
      ],
      closeLabel: "Keep my set as it is",
      choices: members.length
        ? [{ label: `Update set (${members.length} people)`, tone: "go", hint: "Takes the group's members now, keeps your additions and removals.", onPick: apply }]
        : [],
    });
  });
}

export function showRuleGuide(ctx: ChoiceContext): void {
  const box = make("textarea", "guide");
  box.rows = 12;
  box.readOnly = true;
  box.value = RULE_GUIDE;
  box.setAttribute("aria-label", "Rule writing guide");
  openChoices(document, {
    title: "How to write a rule",
    body: [make("p", "note warn", "Copy this, paste it into any AI, then paste its answer into Rules. Do not add client data."), box],
    choices: [
      {
        label: "Copy guide",
        tone: "go",
        onPick: () =>
          ctx.attempt(async () => {
            await navigator.clipboard.writeText(RULE_GUIDE);
            ctx.notify("Guide copied.");
          }),
      },
    ],
  });
}

export function wireExtras(ctx: ChoiceContext, showTab: (name: string) => void): void {
  for (const id of ["ai-provider", "ai-base"]) byId(id).addEventListener("input", () => (aiDirty = true));
  // Doosre provider ka address purane ke saath nahi chalta
  byId("ai-provider").addEventListener("change", () => {
    aiDirty = true;
    input("ai-base").value = "";
    input("ai-base").placeholder = "Leave empty for the default";
  });
  wireAiHelpers(ctx, () => showTab("ai"));
  if (new URLSearchParams(location.search).has("full")) document.body.classList.add("full");
  const openFull = () => ctx.openUrl(`${location.href.split("?")[0]}?full=1`);
  byId("full-btn").addEventListener("click", openFull);

  // Seedha message: yahan sirf list mein judta hai, send "Review and send" se hi hota hai
  byId("quick-btn").addEventListener("click", () => {
    const group = input("quick-group").checked;
    const typed = input("quick-to").value.trim();
    const names = group ? [typed] : typed.split(",").map((n) => n.trim()).filter(Boolean);
    const messageText = area("quick-text").value.trim();
    if (!typed || !messageText) return ctx.notify("Type who and what to send.", "bad");
    openSheet(
      document,
      {
        title: "Prepare this message?",
        recipients: names,
        preview: messageText,
        effects: ["It is added to the list. Nothing is sent until you press Review and send."],
        confirmLabel: "Prepare",
        tone: "go",
      },
      () =>
        ctx.attempt(async () => {
          const res = await ctx.send<{ ok: boolean; error?: string }>("QUICK_MESSAGE", { names, messageText, group });
          if (!res.ok) return ctx.notify(res.error ?? "It did not work.", "bad");
          input("quick-to").value = "";
          area("quick-text").value = "";
          ctx.notify("Prepared. Review it below.");
          await ctx.refresh();
        })
    );
  });

  byId("rule-paste-btn").addEventListener("click", () => {
    const rule = parseRuleText(area("rule-paste").value);
    if (!rule) return ctx.notify("The text needs a Filing line and a Message part. See the guide.", "bad");
    fillRule(rule);
    ctx.notify("Form filled. Check it, then press Save rule.");
  });

  byId("ai-save-btn").addEventListener("click", () => {
    const providerId = byId<HTMLSelectElement>("ai-provider").value;
    const baseUrl = input("ai-base").value.trim();
    const key = input("ai-key").value.trim();
    openSheet(
      document,
      {
        title: "Save this AI connection?",
        recipients: [providerId + (baseUrl ? ` at ${baseUrl}` : " (default address)")],
        effects: [
          key ? "The key is stored encrypted in the vault and never shown again." : "The saved key stays as it is.",
          "Changing the provider or key clears the verified model; you must test again.",
          "Only the chosen provider's address is contacted.",
        ],
        confirmLabel: "Save connection",
        tone: "go",
      },
      () =>
        ctx.attempt(async () => {
          const res = await ctx.send<{ ok: boolean; error?: string }>("SAVE_AI_CONFIG", { providerId, baseUrl, key });
          if (!res.ok) return ctx.notify(aiProblem(res), "bad");
          input("ai-key").value = "";
          aiDirty = false;
          ctx.notify("Connection saved. Now load models and test one.");
          await ctx.refresh();
        })
    );
  });

  byId("ai-list-btn").addEventListener("click", () =>
    ctx.attempt(async () => {
      ctx.notify("Loading models…", "busy");
      const res = await ctx.send<{ ok: boolean; value?: string[]; error?: string }>("AI_LIST_MODELS");
      if (!res.ok || !res.value) return ctx.notify(aiProblem(res), "bad");
      fillModels(res.value, "");
      ctx.notify(`${res.value.length} models found. Pick one and test it.`);
    })
  );

  byId("ai-ping-btn").addEventListener("click", () => {
    const model = byId<HTMLSelectElement>("ai-model").value;
    if (!model) return ctx.notify("Load models and pick one first.", "bad");
    openSheet(
      document,
      {
        title: "Test this model?",
        recipients: [model],
        effects: [
          "A tiny \"ping\" is sent to this model at the provider's address.",
          "No client names, numbers or messages are sent.",
          "If it answers, this model becomes the verified connection for Draft with AI.",
        ],
        confirmLabel: "Test and use",
        tone: "go",
      },
      () =>
        ctx.attempt(async () => {
          ctx.notify("Testing the model…", "busy");
          const res = await ctx.send<{ ok: boolean; error?: string; detail?: string }>("AI_PING", { model });
          if (!res.ok) return ctx.notify(aiProblem(res), "bad");
          ctx.notify(`Connected. ${model} answered and is now your AI.`);
          await ctx.refresh();
        })
    );
  });

  byId("ai-draft-btn").addEventListener("click", () => {
    const request = area("ai-request").value.trim();
    if (!request) return ctx.notify("Write what rule you want first.", "bad");
    openSheet(
      document,
      {
        title: "Send this request to the AI?",
        preview: request,
        effects: [
          "Sent to the verified provider: the rule guide and this text only.",
          "No client names, numbers or messages are sent.",
          "The answer fills the rule form. Nothing is saved until you press Save rule.",
        ],
        confirmLabel: "Send request",
        tone: "go",
      },
      () =>
        ctx.attempt(async () => {
          ctx.notify("Asking the AI…", "busy");
          const res = await ctx.send<{ ok: boolean; value?: string; error?: string }>("AI_DRAFT_RULE", { request });
          if (!res.ok || !res.value) return ctx.notify(aiProblem(res), "bad");
          area("rule-paste").value = res.value;
          const rule = parseRuleText(res.value);
          if (!rule) return ctx.notify("The AI answer is not in rule format. It is in the paste box; check it.", "bad");
          fillRule(rule);
          ctx.notify("AI draft filled in Rules. Check it, then press Save rule.");
        })
    );
  });

  const keys: Record<string, () => void> = {
    "1": () => showTab("queue"),
    "2": () => showTab("sets"),
    "3": () => showTab("rules"),
    "4": () => showTab("history"),
    n: () => {
      showTab("queue");
      byId<HTMLDetailsElement>("quick-box").open = true;
      input("quick-to").focus();
    },
    "5": () => showTab("ai"),
    "6": () => showTab("find"),
    f: openFull,
  };
  document.addEventListener("keydown", (e) => {
    const typing = (e.target as HTMLElement).closest?.("input, textarea, select, dialog");
    if (typing || e.ctrlKey || e.metaKey || e.altKey || byId("main-view").classList.contains("hidden")) return;
    const run = keys[e.key.toLowerCase()];
    if (!run) return;
    e.preventDefault();
    run();
  });
}

function fillRule(rule: { category: FilingCategory; keywords: string[]; message: string }): void {
  byId<HTMLSelectElement>("rule-category").value = rule.category;
  input("rule-keywords").value = rule.keywords.join(", ");
  area("rule-template").value = rule.message;
}

/** AI tab: status aur saved settings wapas dikhata hai; user abhi type kar raha ho toh nahi chhedta. */
export function renderAi(ai: AiState): void {
  renderAiChip(ai);
  const on = aiConnected(ai);
  const el = byId("ai-status");
  el.className = `ai-status ${on ? "ok" : "warn"}`;
  el.textContent = on
    ? `Connected: ${ai.model}. Verified ${new Date(ai.verified!.at).toLocaleString("en-IN")}.`
    : ai.hasKey
      ? "Key saved. Load models, pick one and test it."
      : "Not connected yet. Save a connection with your API key.";
  const key = input("ai-key");
  key.placeholder = ai.hasKey ? "Key saved and hidden. Paste only to replace it" : "Paste the key once";
  if (aiDirty) return;
  byId<HTMLSelectElement>("ai-provider").value = ai.providerId;
  input("ai-base").value = ai.baseUrl;
  if (ai.models.length) fillModels(ai.models, ai.model);
}

let aiDirty = false;

function fillModels(models: string[], chosen: string): void {
  const select = byId<HTMLSelectElement>("ai-model");
  const keep = chosen || select.value;
  select.replaceChildren(
    ...models.map((id) => {
      const opt = make("option", "", id);
      opt.value = id;
      return opt;
    })
  );
  if (models.includes(keep)) select.value = keep;
}
