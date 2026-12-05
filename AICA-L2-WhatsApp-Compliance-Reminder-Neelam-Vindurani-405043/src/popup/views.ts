import type { DeadlineRule, DispatchQueueItem, RecipientSet } from "../shared/types";
import { explainProblem, PORTALS, STATUS_LABEL, targetsFor } from "./copy";
import { button, byId, make } from "./dom";
import { withIcon } from "./icons";

/** @fileoverview State se list views banata hai. Actions bahar se aate hain; yahan koi side effect nahi. */

export interface TestNote {
  ok: boolean;
  text: string;
}

export interface QueueActions {
  test(item: DispatchQueueItem): void;
  approve(item: DispatchQueueItem): void;
  discard(item: DispatchQueueItem): void;
  choose(item: DispatchQueueItem): void;
  sendAgain(item: DispatchQueueItem): void;
  edit(item: DispatchQueueItem): void;
}

export type QueueFilter = "all" | "waiting" | "attention" | "sent";

const FILTERS: Record<QueueFilter, (i: DispatchQueueItem) => boolean> = {
  all: () => true,
  waiting: (i) => i.status === "PENDING_APPROVAL",
  attention: (i) => ["ABORTED", "FAILED", "VERIFICATION_PENDING"].includes(i.status),
  sent: (i) => i.status === "SENT",
};

function emptyState(title: string, hint: string): HTMLElement {
  const box = make("div", "empty");
  box.append(make("strong", "", title), make("p", "", hint));
  return box;
}

export function chatHead(name: string, sub: string, tag?: HTMLElement, photo?: string): HTMLElement {
  const head = make("div", "chat-head");
  const avatar = make("span", "avatar", photo ? "" : ([...name.replace(/^[@\s]+/, "")][0]?.toUpperCase() ?? "?"));
  // Sirf data: URL, taaki popup se koi network request na ho
  if (photo?.startsWith("data:image/")) {
    const img = make("img");
    img.src = photo;
    img.alt = "";
    avatar.append(img);
  }
  avatar.setAttribute("aria-hidden", "true");
  const text = make("div", "chat-name");
  text.append(make("strong", "", name), make("span", "muted", sub));
  head.append(avatar, text);
  if (tag) head.append(tag);
  return head;
}

function dueText(item: DispatchQueueItem): string {
  if (item.quick) return "Direct message";
  const [y, m, d] = item.obligation.dueDateIso.split("-");
  return `${item.obligation.category} due ${d}/${m}/${y}`;
}

export function renderQueue(
  items: DispatchQueueItem[],
  actions: QueueActions,
  notes: ReadonlyMap<string, TestNote>,
  filter: QueueFilter = "all"
): void {
  const waiting = items.filter((i) => i.status === "PENDING_APPROVAL").length;
  const badge = byId("queue-count");
  badge.textContent = String(waiting);
  badge.classList.toggle("hidden", waiting === 0);

  if (items.length === 0) {
    byId("queue-list").replaceChildren(
      emptyState("No reminders yet", "Add a recipient set and a rule, then paste a notice above. Its due date must be within the next 7 days.")
    );
    return;
  }

  const shown = items.filter(FILTERS[filter]);
  if (shown.length === 0) {
    byId("queue-list").replaceChildren(emptyState("Nothing here", "Choose another filter above."));
    return;
  }

  byId("queue-list").replaceChildren(
    ...shown.map((item) => {
      const card = make("article", "chat");
      const targets = targetsFor(item);
      const who =
        item.dispatchMode === "BROADCAST_CHAT" ? "One group chat" : `To ${targets.join(", ")}`;
      const state = make("span", `state ${item.status.toLowerCase()}`, STATUS_LABEL[item.status]);
      card.append(chatHead(item.targetSetName, who, state));

      const wall = make("div", "wall");
      const bubble = make("div", "bubble");
      const meta = make("span", "meta", dueText(item));
      if (item.status === "SENT") meta.append(make("span", "ticks", " \u2713\u2713"));
      bubble.append(make("p", "", item.messageText), meta);
      wall.append(bubble);
      card.append(wall);

      if (item.setDiff.status === "DIFFERENT") {
        const names = (list: typeof item.setDiff.missing) => list.map((m) => m.name).join(", ") || "none";
        card.append(
          make("p", "note warn", `Group members changed. Missing: ${names(item.setDiff.missing)}. New: ${names(item.setDiff.extra)}.`)
        );
      }
      if (item.errorCode) {
        const several = targets.length > 1 ? " Earlier recipients may already have received it." : "";
        card.append(make("p", "note bad", explainProblem(item.errorCode) + several));
      }
      if ((item.done ?? 0) > 0 && item.status !== "SENT") {
        card.append(make("p", "note warn", `${item.done} of ${targets.length} done. Continuing starts from the next one.`));
      }
      if (item.skipped?.length) card.append(make("p", "note warn", `Skipped: ${item.skipped.join(", ")}`));
      if (item.draftBackup) card.append(make("p", "note warn", `Your removed draft: ${item.draftBackup}`));
      const note = notes.get(item.id);
      if (note) card.append(make("p", `note ${note.ok ? "good" : "bad"}`, note.text));

      const row = make("div", "actions");
      if (item.status === "PENDING_APPROVAL") {
        row.append(
          withIcon(button("Reject", "btn quiet", () => actions.discard(item)), "trash", true),
          withIcon(button("Edit", "btn quiet", () => actions.edit(item)), "edit", true),
          withIcon(button("Test without sending", "btn quiet", () => actions.test(item)), "flask"),
          withIcon(button("Review and send", "btn go", () => actions.approve(item)), "send")
        );
      } else if (item.status !== "APPROVED" && item.status !== "DISPATCHING") {
        row.append(
          withIcon(button("Remove entry", "btn quiet", () => actions.discard(item)), "trash", true),
          withIcon(button("Send again", "btn quiet", () => actions.sendAgain(item)), "again")
        );
        if (item.status === "ABORTED") row.append(withIcon(button("See choices", "btn go", () => actions.choose(item)), "choose"));
      }
      if (item.status === "PENDING_APPROVAL" && note && !note.ok) {
        row.append(button("See choices", "btn quiet", () => actions.choose(item)));
      }
      if (row.childElementCount) card.append(row);
      return card;
    })
  );
}

export function renderSets(
  sets: RecipientSet[],
  onDelete: (set: RecipientSet) => void,
  onCompare: (set: RecipientSet) => void
): void {
  const select = byId<HTMLSelectElement>("rule-set");
  const chosen = select.value;
  select.replaceChildren(
    ...sets.map((s) => {
      const opt = make("option", "", s.preferBroadcastIfPresent ? `${s.name} (group)` : `${s.name} (${s.members.length})`);
      opt.value = s.id;
      return opt;
    })
  );
  if (sets.some((s) => s.id === chosen)) select.value = chosen;
  byId<HTMLButtonElement>("save-rule-btn").disabled = sets.length === 0;
  byId("rule-needs-set").classList.toggle("hidden", sets.length > 0);

  if (sets.length === 0) {
    byId("sets-list").replaceChildren(emptyState("No recipient sets", "Create one above. For a safe first try, add only yourself."));
    return;
  }
  byId("sets-list").replaceChildren(
    ...sets.map((s) => {
      const card = make("article", "chat");
      const who = s.preferBroadcastIfPresent ? "One group chat" : s.members.map((m) => m.name).join(", ");
      card.append(chatHead(s.name, who, withIcon(button("Delete", "btn link", () => onDelete(s)), "trash", true)));
      if (s.groupSnapshot) {
        const row = make("div", "actions");
        row.append(button("Compare with group", "btn quiet small", () => onCompare(s)));
        card.append(row);
      }
      return card;
    })
  );
}

export function renderRules(rules: DeadlineRule[], sets: RecipientSet[], onDelete: (rule: DeadlineRule) => void): void {
  if (rules.length === 0) {
    byId("rules-list").replaceChildren(emptyState("No rules", "A rule says who gets which reminder."));
    return;
  }
  byId("rules-list").replaceChildren(
    ...rules.map((r) => {
      const set = sets.find((s) => s.id === r.targetSetId);
      const card = make("article", "chat");
      const keywords = r.keywords.length ? ` with ${r.keywords.join(", ")}` : "";
      card.append(
        chatHead(set?.name ?? "Deleted set", `${r.categories.join(", ")}${keywords}`, withIcon(button("Delete", "btn link", () => onDelete(r)), "trash", true))
      );
      const wall = make("div", "wall");
      wall.append(make("p", "bubble", r.messageTemplate));
      card.append(wall);
      return card;
    })
  );
}

export function renderPortals(origins: string[], onAllow: (origin: string, host: string) => void): void {
  const allowed = new Set(origins);
  byId("portal-list").replaceChildren(
    ...PORTALS.map((p) => {
      const row = make("div", "portal");
      const text = make("div", "chat-name");
      text.append(make("strong", "", p.label), make("span", "muted", p.host));
      row.append(
        text,
        allowed.has(p.origin)
          ? make("span", "state sent", "Allowed")
          : button("Allow", "btn quiet", () => onAllow(p.origin, p.host))
      );
      return row;
    })
  );
  const known = new Set<string>([...PORTALS.map((p) => p.origin), "https://web.whatsapp.com/*"]);
  const others = origins.filter((o) => !known.has(o));
  byId("other-origins").textContent = others.length ? `Also allowed: ${others.join(", ")}` : "";
}
