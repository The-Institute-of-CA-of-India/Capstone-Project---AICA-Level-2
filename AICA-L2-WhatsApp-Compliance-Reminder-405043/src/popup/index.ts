import { getBrowserApi } from "../shared/browser";
import type { AuditEntry, DeadlineRule, DispatchQueueItem, FilingCategory, RecipientMember, RecipientSet, TrashEntry } from "../shared/types";
import * as copy from "./copy";
import type { AiState } from "./aiAssist";
import { decorate } from "./icons";
import { renderScanSetup, wireFound } from "./found";
import { byId, make } from "./dom";
import { newTraceId, span } from "../shared/trace";
import { openSheet, type ConfirmSpec } from "./sheet";
import { renderPortals, renderQueue, renderRules, renderSets, type QueueFilter, type TestNote } from "./views";
import { chooseForItem, type ChoiceContext } from "./resolve";
import { checkWhatsApp, compareWithGroup, editMessage, renderAi, renderHistory, showRuleGuide, wireExtras } from "./extras";

/**
 * @fileoverview CSP-locked popup controller. Har action: pehle confirmation sheet,
 * phir background ko message, phir saaf shabdon mein nateeja.
 */

const api = getBrowserApi();
const testNotes = new Map<string, TestNote>();
let state: AppState = { unlocked: false, sets: [], rules: [], queue: [], authorizedOrigins: [] };
let vaultExists = false;
let captured: RecipientMember[] = [];
let capturedGroupName = "";

interface AppState {
  unlocked: boolean;
  sets: RecipientSet[];
  rules: DeadlineRule[];
  queue: DispatchQueueItem[];
  authorizedOrigins: string[];
  audit?: AuditEntry[];
  trash?: TrashEntry[];
  ai?: AiState;
}

interface Reply {
  ok: boolean;
  error?: string;
}

const input = (id: string) => byId<HTMLInputElement>(id);
/** Har message ke saath trace id: popup aur background ke logs ek hi id se jude rehte hain */
const send = <T>(type: string, payload?: unknown): Promise<T> => {
  const trace = newTraceId();
  return span({ trace, file: "popup/index.ts", fn: `popup:${type.slice(0, 40)}`, touched: ["session"] }, () =>
    api.runtime.sendMessage({ type, payload, trace }) as Promise<T>
  );
};

function notify(text: string, tone: "good" | "bad" | "busy" = "good"): void {
  const bar = byId("notice");
  bar.textContent = text;
  bar.className = `notice ${tone}`;
}

/** Async kaam ka error kabhi chup-chaap nahi jaata. */
function attempt(job: () => Promise<void>): void {
  job().catch((err: unknown) => notify(`It did not work: ${err instanceof Error ? err.message : "unknown error"}`, "bad"));
}

function confirmThen(spec: ConfirmSpec, job: () => Promise<void>): void {
  openSheet(document, spec, () => attempt(job));
}

async function mustSucceed(type: string, payload: unknown, done: string): Promise<boolean> {
  const res = await send<Reply>(type, payload);
  if (!res.ok) {
    notify(res.error ?? "It did not work.", "bad");
    return false;
  }
  notify(done);
  await refresh();
  return true;
}

let filter: QueueFilter = "all";
const context: ChoiceContext = {
  send,
  notify,
  attempt,
  refresh: () => refresh(),
  openUrl: (url) => void api.tabs.create({ url }),
};

function render(): void {
  renderHistory(context, state.audit ?? [], state.trash ?? []);
  if (state.ai) renderAi(state.ai);
  renderQueue(
    state.queue,
    {
      test: (item) =>
        confirmThen(copy.testConfirm(item), async () => {
          notify("Testing, nothing will be sent…", "busy");
          const res = await send<{ status?: string; errorCode?: string; headerSeen?: string; error?: string }>(
            "TEST_QUEUE_ITEM",
            { id: item.id }
          );
          const ok = res.status === "TEST_OK";
          const seen = res.headerSeen ? ` Open chat: "${res.headerSeen}".` : "";
          const text = ok
            ? "Test passed: chat matched, text typed and removed, Send button found. Nothing was sent."
            : `Test failed. ${copy.explainProblem(res.errorCode ?? res.error ?? "UNKNOWN")}${seen}`;
          testNotes.set(item.id, { ok, text });
          notify(ok ? "Test passed. Nothing was sent." : "Test failed. Details are on the reminder.", ok ? "good" : "bad");
          render();
        }),
      approve: (item) =>
        confirmThen(copy.approveConfirm(item), async () => {
          testNotes.delete(item.id);
          await mustSucceed("APPROVE_QUEUE_ITEM", { id: item.id }, "Approved. The result shows on the reminder.");
        }),
      discard: (item) =>
        confirmThen(copy.discardConfirm(item), async () => {
          await mustSucceed("REJECT_QUEUE_ITEM", { id: item.id }, "Removed.");
        }),
      choose: (item) => attempt(() => chooseForItem(context, item)),
      sendAgain: (item) =>
        confirmThen(copy.sendAgainConfirm(item), async () => {
          await mustSucceed("SEND_AGAIN", { id: item.id }, "A copy is waiting for your approval.");
        }),
      edit: (item) => editMessage(context, item),
    },
    testNotes,
    filter
  );
  renderSets(state.sets, (set) =>
    confirmThen(copy.deleteSetConfirm(set, state.rules.filter((r) => r.targetSetId === set.id).length), async () => {
      await mustSucceed("DELETE_SET", { id: set.id }, "Set deleted.");
    }),
    (set) => compareWithGroup(context, set)
  );
  renderRules(state.rules, state.sets, (rule) =>
    confirmThen(copy.DELETE_RULE_CONFIRM, async () => {
      await mustSucceed("DELETE_RULE", { id: rule.id }, "Rule deleted.");
    })
  );
  renderPortals(state.authorizedOrigins, allowOrigin);
  renderScanSetup(state.authorizedOrigins, state.sets, allowOrigin);
}

function allowOrigin(originPattern: string, host: string): void {
  openSheet(document, copy.allowPortalConfirm(host), () => {
    // Pehla call permissions.request hi hona chahiye, warna user gesture kho jaata hai
    const request = api.permissions.request({ origins: [originPattern] });
    attempt(async () => {
      if (!(await request)) return notify("Access was not granted. Nothing changed.", "bad");
      await mustSucceed("AUTHORIZE_ORIGIN", { originPattern }, `${host} allowed.`);
    });
  });
}

/** Popup naya aur background purana ho toh ajeeb errors aate hain; yahin ek click se reload. */
function showStale(): void {
  byId("wa-banner-text").textContent = "The extension was updated but is still running the old version.";
  const reload = byId<HTMLButtonElement>("wa-banner-btn");
  reload.textContent = "Reload now";
  reload.onclick = () => (api.runtime as typeof chrome.runtime).reload();
  byId("wa-banner").classList.remove("hidden");
}

async function refresh(): Promise<void> {
  const status = await send<{ initialized: boolean; unlocked: boolean; build?: string }>("VAULT_STATUS");
  if (status.build !== __BUILD_ID__) return showStale();
  vaultExists = status.initialized;
  byId("vault-view").classList.toggle("hidden", status.unlocked);
  byId("main-view").classList.toggle("hidden", !status.unlocked);
  byId("lock-btn").classList.toggle("hidden", !status.unlocked);

  if (!status.unlocked) {
    byId("vault-title").textContent = vaultExists ? "Unlock your reminders" : "Set a passphrase";
    byId("vault-subtitle").textContent = vaultExists
      ? "Everything is encrypted on this computer."
      : "At least 10 characters. It encrypts everything on this computer and cannot be recovered.";
    byId("vault-submit").textContent = vaultExists ? "Unlock" : "Create vault";
    byId("vault-repeat-field").classList.toggle("hidden", vaultExists);
    input("vault-repeat").required = !vaultExists;
    return;
  }
  state = await send<AppState>("GET_STATE");
  render();
  await checkWhatsApp(context);
}

async function openVault(type: "VAULT_SETUP" | "VAULT_UNLOCK", passphrase: string): Promise<void> {
  notify(type === "VAULT_SETUP" ? "Creating the vault…" : "Unlocking…", "busy");
  const res = await send<Reply>(type, { passphrase });
  if (!res.ok) return notify(res.error ?? "Could not open the vault.", "bad");
  input("vault-pass").value = "";
  input("vault-repeat").value = "";
  notify("Vault open.");
  await refresh();
}

function selectedMembers(): RecipientMember[] {
  const ticked = [...document.querySelectorAll<HTMLInputElement>("#captured-members input:checked")].flatMap((cb) => {
    const member = captured[Number(cb.dataset.idx)];
    return member ? [member] : [];
  });
  const typed = byId<HTMLTextAreaElement>("manual-members").value.split(/[,\n]/).map((n) => n.trim()).filter(Boolean);
  return [...ticked, ...typed.map((name) => ({ name }))];
}

function showCaptured(members: RecipientMember[]): void {
  captured = members;
  byId("captured-members").replaceChildren(
    ...members.map((m, i) => {
      const label = make("label", "check");
      const cb = make("input");
      cb.type = "checkbox";
      cb.checked = true;
      cb.dataset.idx = String(i);
      label.append(cb, make("span", "", m.phone ? `${m.name} (${m.phone})` : m.name));
      return label;
    })
  );
}

function showTab(name: string): void {
  for (const tab of document.querySelectorAll<HTMLButtonElement>(".tab")) {
    tab.setAttribute("aria-selected", String(tab.dataset.tab === name));
  }
  for (const panel of document.querySelectorAll(".tab-panel")) {
    panel.classList.toggle("hidden", panel.id !== `tab-${name}`);
  }
}

function wireEvents(): void {
  wireExtras(context, showTab);
  wireFound(context);
  byId("guide-btn").addEventListener("click", () => showRuleGuide(context));
  for (const chip of document.querySelectorAll<HTMLButtonElement>(".filter")) {
    chip.addEventListener("click", () => {
      filter = (chip.dataset.filter ?? "all") as QueueFilter;
      document.querySelectorAll(".filter").forEach((c) => c.setAttribute("aria-pressed", String(c === chip)));
      render();
    });
  }
  byId<HTMLTextAreaElement>("manual-deadline").placeholder = copy.exampleNotice(new Date());

  byId("vault-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const passphrase = input("vault-pass").value;
    if (vaultExists) return attempt(() => openVault("VAULT_UNLOCK", passphrase));
    if (passphrase !== input("vault-repeat").value) return notify("The two passphrases do not match.", "bad");
    if (passphrase.trim().length < 10) return notify("Use at least 10 characters.", "bad");
    confirmThen(copy.CREATE_VAULT_CONFIRM, () => openVault("VAULT_SETUP", passphrase));
  });

  byId("lock-btn").addEventListener("click", () =>
    confirmThen(copy.LOCK_CONFIRM, async () => {
      await mustSucceed("VAULT_LOCK", undefined, "Locked.");
    })
  );

  for (const tab of document.querySelectorAll<HTMLButtonElement>(".tab")) {
    tab.addEventListener("click", () => showTab(tab.dataset.tab ?? "queue"));
  }

  byId("sync-portals-btn").addEventListener("click", () => showTab("find"));

  byId("analyze-btn").addEventListener("click", () => {
    const box = byId<HTMLTextAreaElement>("manual-deadline");
    const rawText = box.value.trim();
    if (!rawText) return notify("Paste or type a notice with a due date first.", "bad");
    confirmThen(copy.analyzeConfirm(rawText), async () => {
      const res = await send<copy.IngestReply>("INGEST_DEADLINE", {
        id: `manual-${Date.now()}`,
        sourceOrigin: "https://manual.local",
        rawText,
        capturedAt: Date.now(),
      });
      notify(copy.explainIngest(res), res.queuedCount ? "good" : "bad");
      if (res.queuedCount) box.value = "";
      await refresh();
    });
  });

  byId("capture-group-btn").addEventListener("click", () =>
    confirmThen(copy.CAPTURE_CONFIRM, async () => {
      const res = await send<Reply & { groupName?: string; members?: RecipientMember[]; total?: number }>("CAPTURE_OPEN_GROUP");
      if (!res.ok || !res.members) return notify(res.error ?? "Could not read the group.", "bad");
      capturedGroupName = res.groupName ?? "";
      if (!input("set-name").value.trim()) input("set-name").value = capturedGroupName;
      showCaptured(res.members);
      notify(
        res.total
          ? `Read ${res.members.length} of ${res.total} members. Open "View all" or scroll the list, then read again.`
          : `Read ${res.members.length} members. Untick anyone to leave out.`,
        res.total ? "bad" : "good"
      );
    })
  );

  byId("add-self-btn").addEventListener("click", () => {
    const box = byId<HTMLTextAreaElement>("manual-members");
    box.value = box.value.trim() ? `${box.value.trim()}, You` : "You";
  });

  const showMode = () => {
    byId("members-label").textContent = input("mode-group").checked
      ? "Members (optional for a group)"
      : "People, exactly as WhatsApp shows them";
  };
  for (const id of ["mode-individual", "mode-group"]) byId(id).addEventListener("change", showMode);

  byId("save-set-btn").addEventListener("click", () => {
    const name = input("set-name").value.trim();
    const group = input("mode-group").checked;
    if (!name) return notify(group ? "Type the group's exact name as the set name." : "Give the set a name.", "bad");
    const members = selectedMembers();
    if (members.length === 0 && !group) return notify("Add at least one person.", "bad");
    const problem = members.map((m) => copy.memberNameProblem(m.name)).find(Boolean);
    if (problem) return notify(problem, "bad");
    const set: RecipientSet = {
      id: `set-${Date.now()}`,
      name,
      ...(capturedGroupName && captured.length ? { sourceGroupName: capturedGroupName } : {}),
      preferBroadcastIfPresent: group,
      members,
      ...(captured.length ? { groupSnapshot: captured } : {}),
      createdAt: Date.now(),
      updatedAt: Date.now(),
    };
    confirmThen(copy.saveSetConfirm(set), async () => {
      if (!(await mustSucceed("SAVE_SET", set, "Set saved."))) return;
      input("set-name").value = "";
      byId<HTMLTextAreaElement>("manual-members").value = "";
      input("mode-individual").checked = true;
      showMode();
      capturedGroupName = "";
      showCaptured([]);
    });
  });

  byId("save-rule-btn").addEventListener("click", () => {
    const category = byId<HTMLSelectElement>("rule-category").value as FilingCategory;
    const set = state.sets.find((s) => s.id === byId<HTMLSelectElement>("rule-set").value);
    const template = byId<HTMLTextAreaElement>("rule-template").value.trim();
    if (!set) return notify("Create a recipient set first.", "bad");
    if (!template) return notify("Write the message to send.", "bad");
    const keywords = input("rule-keywords").value.split(",").map((k) => k.trim()).filter(Boolean);
    confirmThen(copy.saveRuleConfirm(category, set.name, template), async () => {
      const rule: DeadlineRule = {
        id: `rule-${Date.now()}`,
        categories: [category],
        keywords,
        targetSetId: set.id,
        autoSend: false,
        messageTemplate: template,
        createdAt: Date.now(),
      };
      await mustSucceed("SAVE_RULE", rule, "Rule saved.");
    });
  });

  byId("auth-origin-btn").addEventListener("click", () => {
    let url: URL;
    try {
      url = new URL(input("portal-origin").value.trim().replace(/\*$/, ""));
    } catch {
      return notify("Type a full address, like https://example.gov.in", "bad");
    }
    if (url.protocol !== "https:" || url.hostname.includes("*")) {
      return notify("Only one https:// site at a time.", "bad");
    }
    allowOrigin(`${url.origin}/*`, url.hostname);
  });

  // Send ka status ya auto-lock hote hi view apne aap update ho
  api.storage.onChanged.addListener(() => attempt(refresh));
}

document.addEventListener("DOMContentLoaded", () => {
  decorate(document);
  wireEvents();
  attempt(refresh);
});
