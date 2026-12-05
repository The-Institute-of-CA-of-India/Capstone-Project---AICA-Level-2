import { afterEach, describe, expect, it, vi } from "vitest";
import { isTraceId, newTraceId, rung, span } from "../src/shared/trace";

// Test fixture: console ko pakad kar dekhte hain ki kya nikla
function lines(spy: ReturnType<typeof vi.spyOn>): string[] {
  return spy.mock.calls.map((c) => String(c[0]));
}

afterEach(() => vi.restoreAllMocks());

describe("trace", () => {
  it("creates 12-hex trace ids that pass validation", () => {
    const id = newTraceId();
    expect(id).toMatch(/^[0-9a-f]{12}$/);
    expect(isTraceId(id)).toBe(true);
    expect(isTraceId("../../etc")).toBe(false);
    expect(isTraceId(undefined)).toBe(false);
  });

  it("logs ok spans with file, function, duration and touched resources", async () => {
    const debug = vi.spyOn(console, "debug").mockImplementation(() => {});
    const out = await span({ trace: "aaaaaaaaaaaa", file: "a.ts", fn: "load", count: 2, touched: ["storage", "storage"] }, () => 7);
    expect(out).toBe(7);
    const [line] = lines(debug);
    expect(line).toContain("[wcr]");
    const json = JSON.parse(line!.replace("[wcr] ", ""));
    expect(json).toMatchObject({ trace: "aaaaaaaaaaaa", file: "a.ts", fn: "load", status: "ok", count: 2, touched: ["storage"] });
    expect(typeof json.ms).toBe("number");
  });

  it("records only the error name, never the error message", async () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    await expect(
      span({ trace: "bbbbbbbbbbbb", file: "b.ts", fn: "send" }, () => {
        throw new TypeError("Ramesh Shah 98765 43210 hello");
      })
    ).rejects.toThrow("Ramesh");
    const text = lines(error).join("\n");
    expect(text).toContain('"errorName":"TypeError"');
    expect(text).not.toContain("Ramesh");
    expect(text).not.toContain("98765");
  });

  it("drops unknown fields so callers cannot leak data through the tracer", async () => {
    const debug = vi.spyOn(console, "debug").mockImplementation(() => {});
    await span({ trace: "cccccccccccc", file: "c.ts", fn: "x", ...({ target: "Ramesh Shah" } as object) }, () => 1);
    expect(lines(debug).join("")).not.toContain("Ramesh");
  });

  it("records fallback rungs with a fixed reason code", () => {
    const info = vi.spyOn(console, "info").mockImplementation(() => {});
    rung({ trace: "dddddddddddd", file: "d.ts", fn: "clear", rung: "beforeinput", reason: "DELETE_IGNORED" });
    expect(lines(info)[0]).toContain('"rung":"beforeinput:DELETE_IGNORED"');
  });
});
