// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import {
  captureOpenGroupMembers,
  dispatchMessageInActiveChat,
  testMessageInActiveChat,
  runPreflight,
  verifyHeaderExact,
} from "../src/whatsapp/domAdapter";

function createMockWhatsAppDoc(headerTitle: string, composerDraft = ""): Document {
  const doc = document.implementation.createHTMLDocument("WhatsApp");
  const side = doc.createElement("div");
  side.id = "pane-side";
  doc.body.appendChild(side);

  const main = doc.createElement("div");
  main.id = "main";
  const header = doc.createElement("header");
  const titleSpan = doc.createElement("span");
  titleSpan.setAttribute("title", headerTitle);
  titleSpan.textContent = headerTitle;
  header.appendChild(titleSpan);
  main.appendChild(header);

  const footer = doc.createElement("footer");
  const composer = doc.createElement("div");
  composer.setAttribute("contenteditable", "true");
  composer.setAttribute("data-tab", "10");
  composer.textContent = composerDraft;
  footer.appendChild(composer);

  // Test fixture: jsdom mein execCommand nahi hota, isliye editor ka behaviour yahan simulate hota hai
  doc.execCommand = (command: string, _ui?: boolean, value?: string) => {
    composer.textContent = command === "insertText" ? (value ?? "") : "";
    return true;
  };

  const sendBtn = doc.createElement("button");
  sendBtn.setAttribute("data-testid", "send");
  // Simulate WhatsApp clearing composer on send click
  sendBtn.addEventListener("click", () => {
    composer.textContent = "";
  });
  footer.appendChild(sendBtn);

  main.appendChild(footer);
  doc.body.appendChild(main);
  return doc;
}

describe("whatsapp domAdapter", () => {
  it("aborts immediately when active chat header does not exact-match expected recipient", async () => {
    const doc = createMockWhatsAppDoc("Wrong Client Chat");
    expect(verifyHeaderExact(doc, "Ramesh Shah")).toBe(false);

    const result = await dispatchMessageInActiveChat(doc, "Ramesh Shah", "GSTR-3B due tomorrow");
    expect(result).toEqual({ status: "ABORTED", errorCode: "CONTACT_CONTEXT_UNVERIFIED" });
  });

  it("aborts when user has an active draft in composer", async () => {
    const doc = createMockWhatsAppDoc("Ramesh Shah", "half typed message");
    const result = await dispatchMessageInActiveChat(doc, "Ramesh Shah", "GSTR-3B due tomorrow");
    expect(result).toEqual({ status: "ABORTED", errorCode: "USER_DRAFT_PRESENT" });
  });

  it("sends when preflight passes and header exact-matches", async () => {
    const doc = createMockWhatsAppDoc("Ramesh Shah");
    const pf = runPreflight(doc);
    expect(pf.ok).toBe(true);
    expect(pf.activeChatTitle).toBe("Ramesh Shah");

    const result = await dispatchMessageInActiveChat(doc, "Ramesh Shah", "GSTR-3B due 20/12/2026");
    expect(result).toEqual({ status: "SENT" });
  });

  const fast = { timeoutMs: 200, pollMs: 5 };

  it("waits for a Send button that renders late", async () => {
    const doc = createMockWhatsAppDoc("Ramesh Shah");
    const btn = doc.querySelector("button")!;
    const footer = btn.parentElement!;
    btn.remove();
    setTimeout(() => footer.appendChild(btn), 30);
    expect(await dispatchMessageInActiveChat(doc, "Ramesh Shah", "hello", fast)).toEqual({ status: "SENT" });
  });

  it("removes its own text when no Send button ever appears", async () => {
    const doc = createMockWhatsAppDoc("Ramesh Shah");
    doc.querySelector("button")!.remove();
    const result = await dispatchMessageInActiveChat(doc, "Ramesh Shah", "hello", fast);
    expect(result).toEqual({ status: "ABORTED", errorCode: "SEND_BUTTON_NOT_FOUND" });
    expect(doc.querySelector("[data-tab]")!.textContent).toBe("");
  });

  it("aborts without clicking when the editor does not accept the text", async () => {
    const doc = createMockWhatsAppDoc("Ramesh Shah");
    doc.execCommand = () => false;
    let clicked = false;
    doc.querySelector("button")!.addEventListener("click", () => (clicked = true));
    const result = await dispatchMessageInActiveChat(doc, "Ramesh Shah", "hello", fast);
    expect(result).toEqual({ status: "ABORTED", errorCode: "TEXT_NOT_INSERTED" });
    expect(clicked).toBe(false);
  });

  it("test mode types, finds Send, cleans up and never clicks", async () => {
    const doc = createMockWhatsAppDoc("Me (You)");
    let clicks = 0;
    doc.querySelector("button")!.addEventListener("click", () => clicks++);
    expect(await testMessageInActiveChat(doc, "Me (You)", "hello", fast)).toEqual({ status: "TEST_OK" });
    expect(clicks).toBe(0);
    expect(doc.querySelector("[data-tab]")!.textContent).toBe("");
  });

  it("test mode reports the header it saw when the chat does not match", async () => {
    const doc = createMockWhatsAppDoc("Someone Else");
    expect(await testMessageInActiveChat(doc, "Me (You)", "hello", fast)).toEqual({
      status: "TEST_FAILED", errorCode: "CONTACT_CONTEXT_UNVERIFIED", headerSeen: "Someone Else",
    });
  });

  it("test mode says so when it cannot remove its text", async () => {
    const doc = createMockWhatsAppDoc("Me (You)");
    const type = doc.execCommand.bind(doc);
    doc.execCommand = (cmd: string, ui?: boolean, value?: string) => (cmd === "delete" ? false : type(cmd, ui, value));
    expect(await testMessageInActiveChat(doc, "Me (You)", "hello", fast)).toMatchObject({ errorCode: "TEXT_LEFT_IN_BOX" });
  });

  it("captures members from open Group Info drawer", () => {
    const doc = createMockWhatsAppDoc("GST Monthly Clients");
    const drawer = doc.createElement("div");
    drawer.setAttribute("data-testid", "group-info-drawer");

    for (const [name, phone] of [
      ["Ramesh Shah", "+91 98765 43210"],
      ["You", "+91 90000 00000"],
      ["Anita Jain", "+91 91234 56789"],
    ]) {
      const row = doc.createElement("div");
      row.setAttribute("data-testid", "cell-frame-container");
      const span = doc.createElement("span");
      span.setAttribute("title", name!);
      span.textContent = `${name} ${phone}`;
      row.appendChild(span);
      drawer.appendChild(row);
    }
    doc.body.appendChild(drawer);

    const captured = captureOpenGroupMembers(doc);
    expect(captured.ok).toBe(true);
    expect(captured.groupName).toBe("GST Monthly Clients");
    expect(captured.members?.map((m) => m.name)).toEqual(["Ramesh Shah", "Anita Jain"]);
  });
});

describe("self chat (Message yourself)", () => {
  // Test fixture: live screenshot jaisa header, jahan sirf subtitle par `title` attribute hai
  function selfDoc(name: string, subtitle: string): Document {
    const doc = document.implementation.createHTMLDocument("WhatsApp");
    const main = doc.body.appendChild(doc.createElement("div"));
    main.id = "main";
    const header = main.appendChild(doc.createElement("header"));
    const title = header.appendChild(doc.createElement("div")).appendChild(doc.createElement("span"));
    title.setAttribute("dir", "auto");
    const sub = header.appendChild(doc.createElement("div")).appendChild(doc.createElement("span"));
    title.textContent = name;
    sub.textContent = subtitle;
    sub.setAttribute("title", subtitle);
    return doc;
  }

  it("reads the (You) name, not the subtitle", () => {
    const doc = selfDoc("@some.user (You)", "Message yourself");
    expect(verifyHeaderExact(doc, "@some.user (You)")).toBe(true);
    expect(verifyHeaderExact(doc, "Message yourself")).toBe(false);
  });

  it("accepts the target 'You' only for the real self chat", () => {
    expect(verifyHeaderExact(selfDoc("@some.user (You)", "Message yourself"), "You")).toBe(true);
    // Koi bhi group apna naam "(You)" rakh sakta hai
    expect(verifyHeaderExact(selfDoc("Offers (You)", "Asha, Ravi, You"), "You")).toBe(false);
    expect(verifyHeaderExact(selfDoc("Ramesh Shah", "online"), "You")).toBe(false);
  });
});

describe("real chat header (live console table, Dec 2026)", () => {
  // Test fixture: live header ka structure, naam synthetic hai
  function liveDoc(name: string, subtitle: string, selfChat: boolean): Document {
    const doc = document.implementation.createHTMLDocument("WhatsApp");
    const main = doc.body.appendChild(doc.createElement("div"));
    main.id = "main";
    const info = main.appendChild(doc.createElement("header")).appendChild(doc.createElement("div"));
    info.setAttribute("data-testid", "conversation-info-header");
    const add = (parent: Element, tag: string, testid: string, text = "") => {
      const el = parent.appendChild(doc.createElement(tag));
      el.setAttribute("data-testid", testid);
      el.textContent = text;
      return el;
    };
    const titleRow = add(info, "div", "conversation-info-header-chat-title-name");
    add(titleRow, "span", "conversation-info-header-chat-title", name).setAttribute("dir", "auto");
    if (selfChat) add(titleRow, "span", "you-label", "(You)").setAttribute("dir", "auto");
    const sub = add(info, "div", "chat-subtitle").appendChild(doc.createElement("span"));
    sub.textContent = subtitle;
    sub.setAttribute("title", subtitle);
    return doc;
  }

  it("reads the self chat as name plus (You), not the bare label or the subtitle", () => {
    const doc = liveDoc("@sample.person", "Message yourself", true);
    expect(runPreflight(withChatList(doc)).activeChatTitle).toBe("@sample.person (You)");
    for (const target of ["You", "(You)", "@sample.person (You)", "@sample.person(You)"]) {
      expect(verifyHeaderExact(doc, target), target).toBe(true);
    }
    for (const target of ["Message yourself", "@sample.person", "@other (You)"]) {
      expect(verifyHeaderExact(doc, target), target).toBe(false);
    }
  });

  it("reads a normal chat from the chat title, never from a titled subtitle", () => {
    const doc = liveDoc("Ramesh Shah", "click here for contact info", false);
    expect(verifyHeaderExact(doc, "Ramesh Shah")).toBe(true);
    expect(verifyHeaderExact(doc, "click here for contact info")).toBe(false);
    expect(verifyHeaderExact(doc, "You")).toBe(false);
  });

  it("keeps emoji in names so a look-alike chat cannot match", () => {
    const doc = liveDoc("Ramesh ", "online", false);
    const emoji = doc.querySelector('[data-testid="conversation-info-header-chat-title"]')!
      .appendChild(doc.createElement("img"));
    emoji.setAttribute("alt", "🙂");
    expect(verifyHeaderExact(doc, "Ramesh")).toBe(false);
    expect(verifyHeaderExact(doc, "Ramesh 🙂")).toBe(true);
  });

  function withChatList(doc: Document): Document {
    doc.body.appendChild(doc.createElement("div")).id = "pane-side";
    return doc;
  }
});

describe("cleanup in an editor that syncs selection late", () => {
  it("still removes its own text", async () => {
    const doc = createMockWhatsAppDoc("Me (You)");
    const composer = doc.querySelector<HTMLElement>("[data-tab]")!;
    const run = doc.execCommand.bind(doc);
    // Test fixture: Lexical jaisa editor, select ke turant baad delete ignore karta hai
    let synced = false;
    composer.focus = () => {
      synced = false;
      setTimeout(() => (synced = true), 0);
    };
    doc.execCommand = (cmd: string, ui?: boolean, value?: string) =>
      cmd === "delete" && !synced ? false : run(cmd, ui, value);
    expect(await testMessageInActiveChat(doc, "Me (You)", "hello", { timeoutMs: 200, pollMs: 5 })).toEqual({ status: "TEST_OK" });
    expect(composer.textContent).toBe("");
  });

  it("never deletes text the user added meanwhile", async () => {
    const doc = createMockWhatsAppDoc("Me (You)");
    const composer = doc.querySelector<HTMLElement>("[data-tab]")!;
    const run = doc.execCommand.bind(doc);
    let focused = 0;
    // Doosra focus cleanup ka hai: usi waqt user kuch aur likh deta hai
    composer.focus = () => {
      if (++focused === 2) setTimeout(() => (composer.textContent = "user typing"), 0);
    };
    doc.execCommand = run;
    const result = await testMessageInActiveChat(doc, "Me (You)", "hello", { timeoutMs: 50, pollMs: 5 });
    expect(result.status).toBe("TEST_FAILED");
    expect(composer.textContent).toBe("user typing");
  });
});

describe("cleanup when execCommand delete is ignored (live WhatsApp editor)", () => {
  it("clears its own text through a beforeinput delete when the command is ignored", async () => {
    const doc = createMockWhatsAppDoc("Me (You)");
    const composer = doc.querySelector<HTMLElement>("[data-tab]")!;
    doc.execCommand = (cmd: string, _ui?: boolean, value?: string) => {
      // Test fixture: live editor delete command ko ignore karta hai, insert chalta hai
      if (cmd === "delete") return false;
      composer.textContent = value ?? "";
      return true;
    };
    composer.addEventListener("beforeinput", (e) => {
      if ((e as InputEvent).inputType === "deleteContentBackward") composer.textContent = "";
    });
    expect(await testMessageInActiveChat(doc, "Me (You)", "hello", { timeoutMs: 300, pollMs: 5 })).toEqual({ status: "TEST_OK" });
    expect(composer.textContent).toBe("");
  });
});
