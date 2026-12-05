// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { composerKey, removeOwnText, writeText } from "../src/whatsapp/composer";

const timing = { timeoutMs: 200, pollMs: 5 };

/**
 * Test fixture: live WhatsApp ka editor (December 2026 mein dekha gaya): execCommand "insertLineBreak"
 * ignore hota hai, aur paste har line ko alag paragraph banata hai.
 */
function liveLikeEditor() {
  document.body.replaceChildren();
  const main = document.body.appendChild(Object.assign(document.createElement("div"), { id: "main" }));
  const box = main.appendChild(document.createElement("footer")).appendChild(document.createElement("div"));
  box.setAttribute("contenteditable", "true");
  box.setAttribute("data-tab", "10");
  document.execCommand = (cmd: string, _ui?: boolean, value?: string) => {
    if (cmd === "delete") box.replaceChildren();
    if (cmd === "insertText") box.append(value ?? "");
    return true;
  };
  return box;
}

const paragraphs = (text: string) =>
  text.split("\n").map((line) => Object.assign(document.createElement("p"), { textContent: line }));

describe("message box on live WhatsApp", () => {
  beforeEach(() => {
    // jsdom mein ClipboardEvent aur DataTransfer nahi hote
    vi.stubGlobal("DataTransfer", class {
      private data = "";
      setData(_type: string, value: string) { this.data = value; }
      getData() { return this.data; }
    });
    vi.stubGlobal("ClipboardEvent", class extends Event {
      clipboardData: { getData(type: string): string };
      constructor(type: string, init: EventInit & { clipboardData: { getData(type: string): string } }) {
        super(type, init);
        this.clipboardData = init.clipboardData;
      }
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("keeps the lines of a multi-line message when line break commands are ignored", () => {
    const box = liveLikeEditor();
    box.addEventListener("paste", (event) => {
      event.preventDefault();
      box.replaceChildren(...paragraphs((event as ClipboardEvent).clipboardData!.getData("text/plain")));
    });
    writeText(document, box, "line one\nline two");
    expect([...box.querySelectorAll("p")].map((p) => p.textContent)).toEqual(["line one", "line two"]);
  });

  it("falls back to editing commands when the editor does not handle paste", () => {
    const box = liveLikeEditor();
    writeText(document, box, "line one\nline two");
    expect(box.textContent).toBe("line oneline two");
  });

  it("removes its own text even when the editor joined the lines", async () => {
    const box = liveLikeEditor();
    box.textContent = "line oneline two";
    expect(await removeOwnText(document, "line one\nline two", timing)).toBe(true);
    expect(composerKey(document)).toBe("");
  });

  it("never removes text that is not its own", async () => {
    const box = liveLikeEditor();
    box.textContent = "line one and my private note";
    expect(await removeOwnText(document, "line one\nline two", timing)).toBe(false);
    expect(box.textContent).toBe("line one and my private note");
  });
});
