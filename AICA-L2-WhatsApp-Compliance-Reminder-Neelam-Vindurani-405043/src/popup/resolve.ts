import type { ChatCandidate, ChatResolution, DispatchQueueItem, OpenChatInfo } from "../shared/types";
import { explainProblem, targetsFor } from "./copy";
import { button, make } from "./dom";
import { openChoices, type Choice } from "./sheet";
import { chatHead } from "./views";

/**
 * @fileoverview Send ruk jaye toh error nahi, raaste dikhate hain: sahi chat chunna,
 * draft ka faisla, skip, ya tab chunna. Har raasta user ke click se hi chalta hai.
 */

export interface ChoiceContext {
  send<T>(type: string, payload?: unknown): Promise<T>;
  notify(text: string, tone?: "good" | "bad" | "busy"): void;
  attempt(job: () => Promise<void>): void;
  refresh(): Promise<void>;
  openUrl(url: string): void;
}

interface Reply {
  ok?: boolean;
  error?: string;
}

export interface TabInfo {
  id: number;
  windowId: number;
  title: string;
  active: boolean;
}

const note = (text: string, tone = "warn") => make("p", `note ${tone}`, text);

function bubble(text: string): HTMLElement {
  const wall = make("div", "wall");
  wall.append(make("p", "bubble", text));
  return wall;
}

async function resolve(ctx: ChoiceContext, item: DispatchQueueItem, resolution: ChatResolution & { skip?: boolean }): Promise<void> {
  const res = await ctx.send<Reply>("RESOLVE_ITEM", { id: item.id, resolution });
  ctx.notify(res.ok ? "Continuing. The result shows on the reminder." : (res.error ?? "It did not work."), res.ok ? "good" : "bad");
  await ctx.refresh();
}

const canResume = (item: DispatchQueueItem) => item.status === "ABORTED";

function skipChoice(ctx: ChoiceContext, item: DispatchQueueItem, target: string): Choice[] {
  if (!canResume(item)) return [];
  return [{ label: `Skip "${target}"`, hint: "Continue with the others.", onPick: () => ctx.attempt(() => resolve(ctx, item, { skip: true })) }];
}

export async function chooseTab(ctx: ChoiceContext, then?: () => void): Promise<void> {
  const res = await ctx.send<{ tabs?: TabInfo[]; chosen?: number | null }>("WA_TABS");
  const use = (type: string, payload?: unknown) => () =>
    ctx.attempt(async () => {
      await ctx.send(type, payload);
      ctx.notify("WhatsApp tab chosen.");
      then?.();
    });
  openChoices(document, {
    title: "Which WhatsApp tab should be used?",
    body: [note("WhatsApp Web works in one tab at a time. Switching to a tab can close this popup; open it again.")],
    choices: [
      ...(res.tabs ?? []).map((tab, i) => ({
        label: `Tab ${i + 1}: ${tab.title}${tab.id === res.chosen ? " (in use)" : ""}`,
        hint: `Window ${tab.windowId}${tab.active ? ", visible there now" : ""}`,
        onPick: use("WA_USE_TAB", { id: tab.id }),
      })),
      { label: "Open a new WhatsApp tab", tone: "go" as const, onPick: use("WA_NEW_TAB") },
    ],
  });
}

/** User ko chat ki puri pehchaan dikha kar haan lete hain; wahi pehchaan send ke waqt dobara milni chahiye. */
function confirmChat(ctx: ChoiceContext, item: DispatchQueueItem, target: string, chat: OpenChatInfo): void {
  const differs = chat.title.trim().toLowerCase() !== target.trim().toLowerCase();
  const card = make("div", "candidate");
  card.append(chatHead(chat.title, chat.subtitle || "No extra details shown by WhatsApp", undefined, chat.avatar));
  const resolution: ChatResolution = { openChat: chat.key, asName: chat.title };
  openChoices(document, {
    title: "Is this the right chat?",
    body: [
      card,
      ...(differs && target !== "You" ? [note(`The saved name is "${target}". This chat is "${chat.title}".`)] : []),
      bubble(item.messageText),
    ],
    acknowledge: "I checked this chat in WhatsApp",
    choices: [
      ...(canResume(item)
        ? [{ label: "Send to this chat", tone: "go" as const, needsTick: true, onPick: () => ctx.attempt(() => resolve(ctx, item, resolution)) }]
        : []),
      {
        label: "Test on this chat without sending",
        onPick: () =>
          ctx.attempt(async () => {
            const res = await ctx.send<{ status?: string; errorCode?: string }>("TEST_RESOLVED", { id: item.id, resolution });
            const ok = res.status === "TEST_OK";
            ctx.notify(ok ? "Test passed on this chat. Nothing was sent." : explainProblem(res.errorCode ?? "UNKNOWN"), ok ? "good" : "bad");
          }),
      },
      { label: "Back to the list", onPick: () => ctx.attempt(() => chooseChat(ctx, item, target)) },
    ],
  });
}

async function useOpenChat(ctx: ChoiceContext, item: DispatchQueueItem, target: string): Promise<void> {
  const res = await ctx.send<Reply & { chat?: OpenChatInfo | null }>("WA_PEEK");
  if (!res.chat) return ctx.notify(res.error ? explainProblem(res.error) : "No chat is open in WhatsApp.", "bad");
  confirmChat(ctx, item, target, res.chat);
}

async function chooseChat(ctx: ChoiceContext, item: DispatchQueueItem, target: string): Promise<void> {
  ctx.notify("Looking for matching chats…", "busy");
  const res = await ctx.send<Reply & { candidates?: ChatCandidate[] }>("WA_CANDIDATES", { chatName: target });
  if (res.error) return ctx.notify(explainProblem(res.error), "bad");
  const found = res.candidates ?? [];
  ctx.notify(found.length ? `${found.length} chat(s) named "${target}".` : `No chat named "${target}" found.`, found.length ? "good" : "bad");

  const cards = found.map((c) => {
    const card = make("div", "candidate");
    const open = button("Open", "btn quiet small", () => {
      ctx.attempt(async () => {
        const opened = await ctx.send<Reply & { chat?: OpenChatInfo | null }>("WA_OPEN_CANDIDATE", { chatName: target, index: c.index });
        if (!opened.chat) return ctx.notify("That chat could not be opened. Open it yourself in WhatsApp.", "bad");
        confirmChat(ctx, item, target, opened.chat);
      });
    });
    card.append(chatHead(c.title, c.lines.join("  |  ") || "No preview", open, c.avatar));
    return card;
  });

  openChoices(document, {
    title: found.length > 1 ? `Which "${target}"?` : `Find "${target}"`,
    body: found.length
      ? [note("Open one to see its members or details. Opening a chat marks its unread messages as read."), ...cards]
      : [note("Open the right chat yourself in WhatsApp, then choose the button below.")],
    choices: [
      { label: "Use the chat that is open now", onPick: () => ctx.attempt(() => useOpenChat(ctx, item, target)) },
      ...skipChoice(ctx, item, target),
    ],
  });
}

async function chooseDraft(ctx: ChoiceContext, item: DispatchQueueItem, target: string): Promise<void> {
  const res = await ctx.send<Reply & { chat?: OpenChatInfo | null; draft?: string }>("WA_PEEK");
  if (res.error) return ctx.notify(explainProblem(res.error), "bad");
  const draft = res.draft ?? "";
  const go = (resolution: ChatResolution) => () => ctx.attempt(() => resolve(ctx, item, resolution));
  const options: Choice[] = draft
    ? [
        { label: "Send the reminder, then put my draft back", tone: "go", hint: "Your draft is not sent.", onPick: go({ draftAction: "restore" }) },
        { label: "Send draft and reminder as one message", hint: "Draft first, reminder on the next line.", onPick: go({ draftAction: "together" }) },
        { label: "Remove my draft and send the reminder", tone: "danger", hint: "A copy of the draft stays on this reminder.", onPick: go({ draftAction: "replace" }) },
      ]
    : [{ label: "The box is empty now. Send", tone: "go", onPick: go({}) }];
  openChoices(document, {
    title: `You have a draft in "${res.chat?.title ?? target}"`,
    body: [...(draft ? [note("Your draft:"), bubble(draft)] : []), note("Reminder:"), bubble(item.messageText)],
    choices: [...(canResume(item) ? options : []), ...skipChoice(ctx, item, target)],
    closeLabel: "Keep my draft and stop",
  });
}

export async function chooseForItem(ctx: ChoiceContext, item: DispatchQueueItem): Promise<void> {
  const target = targetsFor(item)[item.done ?? 0] ?? item.targetSetName;
  const code = item.errorCode ?? "";
  if (code === "CHOOSE_TAB" || code === "WHATSAPP_TAB_NOT_OPEN") {
    return chooseTab(ctx, () => ctx.attempt(() => resolve(ctx, item, {})));
  }
  if (code === "USER_DRAFT_PRESENT" || code === "DRAFT_NOT_REMOVED") return chooseDraft(ctx, item, target);
  if (code === "SEARCH_IN_USE") {
    return openChoices(document, {
      title: "The WhatsApp search box has text",
      body: [note(explainProblem(code))],
      choices: [
        { label: "I cleared it. Continue", tone: "go", onPick: () => ctx.attempt(() => resolve(ctx, item, {})) },
        ...skipChoice(ctx, item, target),
      ],
    });
  }
  if (code === "DAILY_CAP_REACHED") return ctx.notify(explainProblem(code), "bad");
  return chooseChat(ctx, item, target);
}
