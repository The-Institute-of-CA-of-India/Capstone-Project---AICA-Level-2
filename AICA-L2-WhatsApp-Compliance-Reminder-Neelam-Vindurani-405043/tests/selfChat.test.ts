// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { describeOpenChat } from "../src/whatsapp/chatList";

// Test fixture: synthetic self chat header
function header(name: string, subtitle: string) {
  const main = Object.assign(document.createElement("div"), { id: "main" });
  const head = main.appendChild(document.createElement("header"));
  head.appendChild(Object.assign(document.createElement("span"), { textContent: name, title: name }));
  head.appendChild(Object.assign(document.createElement("span"), { textContent: subtitle }));
  document.body.replaceChildren(main);
}

describe("own chat on screen", () => {
  it("is shown only as You, never with the account name", () => {
    header("Sample Person (You)", "Message yourself");
    expect(describeOpenChat(document)?.title).toBe("You");
  });

  it("keeps the real name for any other chat that ends with (You)", () => {
    header("Dinner (You)", "Asha, Ravi");
    expect(describeOpenChat(document)?.title).toBe("Dinner (You)");
  });
});
