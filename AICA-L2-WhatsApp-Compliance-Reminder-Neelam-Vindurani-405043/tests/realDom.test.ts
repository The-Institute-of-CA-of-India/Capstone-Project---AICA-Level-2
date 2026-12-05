// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { findChatRows, listCandidates, openChat } from "../src/whatsapp/chatList";
import { captureOpenGroupMembers } from "../src/whatsapp/domAdapter";

const fast = { timeoutMs: 150, pollMs: 5 };

/**
 * Test fixture: 2026-12-05 ke console probe jaisa dhancha (text masked tha), naam synthetic.
 * Row mein pehla `span[title]` avatar ka icon hai; naam `cell-frame-title` mein bina title ke hai.
 */
function build() {
  const doc = document.implementation.createHTMLDocument("WhatsApp");
  const el = (parent: Element, tag: string, attrs: Record<string, string> = {}, text = "") => {
    const node = parent.appendChild(doc.createElement(tag));
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (text) node.textContent = text;
    return node;
  };
  const icon = (parent: Element, name: string) => {
    const holder = el(el(parent, "div"), "span", { title: name });
    const svg = holder.appendChild(doc.createElementNS("http://www.w3.org/2000/svg", "svg"));
    svg.appendChild(doc.createElementNS("http://www.w3.org/2000/svg", "title")).textContent = name;
  };
  const side = el(doc.body, "div", { id: "side" });
  const search = el(side, "input", { type: "text", role: "textbox", "data-tab": "3" }) as HTMLInputElement;
  const pane = el(side, "div", { id: "pane-side" });
  const main = el(doc.body, "div", { id: "main" });
  const header = el(main, "header", { "data-testid": "conversation-header" });
  const title = el(header, "span", { "data-testid": "conversation-info-header-chat-title" });

  const addRow = (name: string, preview: string) => {
    const row = el(pane, "div", { "data-testid": "cell-frame-container" });
    icon(row, "default-group");
    el(el(el(row, "div", { role: "group" }), "div", { "data-testid": "cell-frame-title" }), "span", {}, name);
    el(el(row, "div"), "span", {}, preview);
    // Live WhatsApp row mousedown par khulti hai
    row.addEventListener("mousedown", () => (title.textContent = name));
  };
  return { doc, el, icon, search, pane, title, addRow };
}

describe("live sidebar structure", () => {
  it("reads the row name from cell-frame-title, not from the avatar icon", async () => {
    const t = build();
    t.addRow("Test", "hello");
    expect(findChatRows(t.doc, "Test")).toHaveLength(1);
    expect(findChatRows(t.doc, "default-group")).toHaveLength(0);
    const [found] = await listCandidates(t.doc, "Test", fast);
    expect(found).toMatchObject({ title: "Test", lines: ["hello"] });
  });

  it("opens the row the way WhatsApp expects", async () => {
    const t = build();
    t.addRow("Test", "hello");
    expect(await openChat(t.doc, "Test", fast)).toEqual({ ok: true });
  });

  it("uses the real search input for a chat that is off screen", async () => {
    const t = build();
    t.search.addEventListener("input", () => {
      t.pane.replaceChildren();
      if (t.search.value === "Far") t.addRow("Far", "x");
    });
    expect(await openChat(t.doc, "Far", fast)).toEqual({ ok: true });
    expect(t.search.value).toBe("");
  });
});

describe("live group info drawer", () => {
  function drawer(memberNames: string[], total: number) {
    const t = build();
    t.title.textContent = "Test";
    const panel = t.el(t.doc.body, "div", { "data-testid": "chat-info-drawer" });
    const body = t.el(panel, "section", { "data-testid": "group-info-drawer-body" });
    t.el(t.el(body, "div", { "data-testid": "group-info-top-card-subtitle" }), "button", {}, `${total} members`);
    for (const name of memberNames) {
      const row = t.el(body, "div", { "data-testid": "cell-frame-container" });
      t.icon(row, "default-contact");
      t.el(t.el(row, "div", { "data-testid": "cell-frame-title" }), "span", {}, name);
    }
    return t.doc;
  }

  it("reads member names, leaving out you and action rows", () => {
    const res = captureOpenGroupMembers(drawer(["Add member", "You", "Asha", "Ravi"], 3));
    expect(res.members?.map((m) => m.name)).toEqual(["Asha", "Ravi"]);
    expect(res).toMatchObject({ ok: true, groupName: "Test" });
    expect(res.total).toBeUndefined();
  });

  it("says when only part of the member list is on screen", () => {
    expect(captureOpenGroupMembers(drawer(["Asha"], 40)).total).toBe(40);
  });

  it("does not treat a contact info panel as a group", () => {
    const t = build();
    t.el(t.doc.body, "div", { "data-testid": "chat-info-drawer" });
    expect(captureOpenGroupMembers(t.doc).ok).toBe(false);
  });
});

describe("live member rows (second probe)", () => {
  function panel() {
    const t = build();
    t.title.textContent = "Test";
    const body = t.el(t.el(t.doc.body, "div", { "data-testid": "chat-info-drawer" }), "section", {
      "data-testid": "group-info-drawer-body",
    });
    // "Add member" row: cell-frame-title nahi hota, sirf icon aur text
    const action = t.el(body, "div", { "data-testid": "cell-frame-container", role: "button" });
    t.icon(action, "ic-person-add");
    t.el(t.el(action, "div"), "span", {}, "Naya sadasya jodein");
    const member = (i: number, name: string, secondary: string) => {
      const item = t.el(body, "div", { "data-testid": `list-item-${i}`, role: "listitem" });
      const row = t.el(t.el(item, "div", { role: "button" }), "div", { "data-testid": "cell-frame-container" });
      t.el(t.el(row, "div"), "img");
      const cell = t.el(t.el(row, "div"), "div", { role: "gridcell" });
      const title = t.el(cell, "div", { "data-testid": "cell-frame-title" });
      t.el(t.el(t.el(title, "div"), "span"), "div", {}, name);
      t.el(t.el(cell, "div", { "data-testid": "cell-frame-primary-detail" }), "div", { "data-testid": "group-admin-marker" }, "Group admin");
      t.el(t.el(row, "div", { "data-testid": "cell-frame-secondary" }), "span", {}, secondary);
    };
    member(0, "You", "busy");
    member(1, "Asha", "available 2026 12 05 1130");
    member(2, "~Ravi", "+91 91234 56789");
    return t.doc;
  }

  it("reads only real members, and a phone only when it is written as one", () => {
    expect(captureOpenGroupMembers(panel()).members).toEqual([{ name: "Asha" }, { name: "~Ravi", phone: "+91 91234 56789" }]);
  });
});
