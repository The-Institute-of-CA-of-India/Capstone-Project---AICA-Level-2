// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { describeOpenChat, findChatRows, listCandidates, openChat, readWhatsAppState } from "../src/whatsapp/chatList";
import { dispatchMessageInActiveChat, testMessageInActiveChat } from "../src/whatsapp/domAdapter";

const fast = { timeoutMs: 150, pollMs: 5 };

/** Test fixture: sidebar rows, header aur composer; sab naam synthetic hain */
function wa(rows: { name: string; preview: string }[], openName = "", draft = "") {
  const doc = document.implementation.createHTMLDocument("WhatsApp");
  const el = (parent: Element, tag: string, attrs: Record<string, string> = {}, text = "") => {
    const node = parent.appendChild(doc.createElement(tag));
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (text) node.textContent = text;
    return node;
  };
  const side = el(doc.body, "div", { id: "side" });
  const pane = el(side, "div", { id: "pane-side" });
  const main = el(doc.body, "div", { id: "main" });
  const header = el(main, "header");
  const title = el(header, "span", { "data-testid": "conversation-info-header-chat-title" }, openName);
  const sub = el(el(header, "div", { "data-testid": "chat-subtitle" }), "span", {}, "");
  const footer = el(main, "footer");
  const composer = el(footer, "div", { contenteditable: "true", "data-tab": "10" }, draft);
  let sent = "";
  el(footer, "button", { "data-testid": "send" }).addEventListener("click", () => {
    sent = composer.textContent ?? "";
    composer.textContent = "";
  });
  const addRow = (r: { name: string; preview: string }) => {
    const row = el(pane, "div", { role: "listitem" });
    el(row, "span", { title: r.name }, r.name);
    el(row, "span", {}, r.preview);
    row.addEventListener("click", () => {
      title.textContent = r.name;
      sub.textContent = r.preview;
    });
  };
  rows.forEach(addRow);
  // Test fixture: editor ke commands; line break ko <br> ki tarah rakhta hai
  doc.execCommand = (cmd: string, _ui?: boolean, value?: string) => {
    const selection = doc.getSelection();
    const all = selection && !selection.isCollapsed;
    if (cmd === "delete") composer.replaceChildren();
    if (cmd === "insertLineBreak") composer.appendChild(doc.createElement("br"));
    if (cmd === "insertText") {
      if (all) composer.replaceChildren();
      composer.appendChild(doc.createTextNode(value ?? ""));
      selection?.removeAllRanges();
    }
    return true;
  };
  return { doc, composer, side, addRow, sent: () => sent };
}

describe("two chats with the same name", () => {
  const rows = [
    { name: "Test", preview: "group: see you" },
    { name: "Test", preview: "person: ok" },
  ];

  it("never picks one by itself", async () => {
    const { doc } = wa(rows, "Test");
    expect(findChatRows(doc, "Test")).toHaveLength(2);
    expect(await openChat(doc, "Test", fast)).toEqual({ ok: false, errorCode: "DUPLICATE_CHATS" });
  });

  it("describes each one so the user can tell them apart", async () => {
    const { doc } = wa(rows);
    const found = await listCandidates(doc, "Test", fast);
    expect(found.map((c) => c.lines.join(" "))).toEqual(["group: see you", "person: ok"]);
  });

  it("sends to the chat the user opened and confirmed, and stops if it changed", async () => {
    const t = wa(rows);
    (t.doc.querySelectorAll('[role="listitem"]')[1] as HTMLElement).click();
    const key = describeOpenChat(t.doc)!.key;
    (t.doc.querySelectorAll('[role="listitem"]')[0] as HTMLElement).click();
    expect(await dispatchMessageInActiveChat(t.doc, "Test", "hi", fast, { openChat: key })).toMatchObject({ errorCode: "CHAT_CHANGED" });
    (t.doc.querySelectorAll('[role="listitem"]')[1] as HTMLElement).click();
    expect(await dispatchMessageInActiveChat(t.doc, "Test", "hi", fast, { openChat: key })).toEqual({ status: "SENT" });
  });
});

describe("chats that are not on screen", () => {
  it("finds the chat through the search box and clears its own search", async () => {
    const t = wa([]);
    const search = t.side.appendChild(t.doc.createElement("input"));
    search.setAttribute("type", "text");
    search.addEventListener("input", () => {
      t.doc.querySelector("#pane-side")!.replaceChildren();
      if (search.value.toLowerCase() === "far chat") t.addRow({ name: "Far Chat", preview: "old" });
    });
    expect(await openChat(t.doc, "Far Chat", fast)).toEqual({ ok: true });
    expect(search.value).toBe("");
  });

  it("says not found when search has nothing", async () => {
    const t = wa([]);
    expect(await openChat(t.doc, "Nobody", fast)).toEqual({ ok: false, errorCode: "CHAT_NOT_FOUND" });
  });
});

describe("multi-line messages", () => {
  it("keeps the lines and sends once", async () => {
    const t = wa([], "Asha");
    expect(await testMessageInActiveChat(t.doc, "Asha", "Line one\nLine two", fast)).toEqual({ status: "TEST_OK" });
    let seen = "";
    t.doc.querySelector("button")!.addEventListener("click", () => (seen = "clicked"), { capture: true });
    await dispatchMessageInActiveChat(t.doc, "Asha", "Line one\nLine two", fast);
    expect(seen).toBe("clicked");
  });
});

describe("existing draft", () => {
  const text = (node: Element) =>
    [...node.childNodes].map((n) => (n.nodeName === "BR" ? "\n" : n.textContent)).join("");

  it("still stops when the user has not chosen", async () => {
    const t = wa([], "Asha", "my draft");
    expect(await dispatchMessageInActiveChat(t.doc, "Asha", "hi", fast)).toMatchObject({ errorCode: "USER_DRAFT_PRESENT" });
    expect(t.composer.textContent).toBe("my draft");
  });

  it("restore: sends only the reminder and puts the draft back", async () => {
    const t = wa([], "Asha", "my draft");
    expect(await dispatchMessageInActiveChat(t.doc, "Asha", "hi", fast, { draftAction: "restore" })).toEqual({ status: "SENT" });
    expect(t.sent()).toBe("hi");
    expect(text(t.composer)).toBe("my draft");
  });

  it("replace: sends only the reminder and returns the removed draft", async () => {
    const t = wa([], "Asha", "my draft");
    expect(await dispatchMessageInActiveChat(t.doc, "Asha", "hi", fast, { draftAction: "replace" })).toEqual({
      status: "SENT", draftBackup: "my draft",
    });
    expect(t.sent()).toBe("hi");
  });

  it("together: sends draft and reminder as one message", async () => {
    const t = wa([], "Asha", "my draft");
    await dispatchMessageInActiveChat(t.doc, "Asha", "hi", fast, { draftAction: "together" });
    expect(t.sent()).toBe("my drafthi");
  });
});

describe("login state without reading any session data", () => {
  const make = (build: (doc: Document) => void) => {
    const doc = document.implementation.createHTMLDocument("w");
    build(doc);
    return readWhatsAppState(doc);
  };
  it("tells ready, logged out, open elsewhere and loading apart", () => {
    expect(make((d) => (d.body.appendChild(d.createElement("div")).id = "pane-side"))).toBe("ready");
    expect(make((d) => d.body.appendChild(d.createElement("canvas")).setAttribute("aria-label", "Scan this QR code"))).toBe("logged_out");
    expect(make((d) => {
      const box = d.body.appendChild(d.createElement("div"));
      box.setAttribute("role", "dialog");
      box.textContent = "WhatsApp is open in another window. Use here";
    })).toBe("other_window");
    expect(make(() => {})).toBe("loading");
  });
});
