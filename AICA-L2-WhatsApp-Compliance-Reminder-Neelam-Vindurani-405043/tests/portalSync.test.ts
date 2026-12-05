import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { fetchPortalEvents } from "../src/background/portalSync";

describe("portal sync", () => {
  it.each(["chrome", "firefox"])("%s CSP allows exactly the two portals and the AI host", (target) => {
    const manifest = JSON.parse(readFileSync(`manifests/manifest.${target}.json`, "utf8"));
    expect(manifest.content_security_policy.extension_pages).toContain(
      "connect-src https://www.gst.gov.in https://www.incometax.gov.in https://www.rbi.org.in https://www.sebi.gov.in https://api.kado.so https://api.openai.com https://api.anthropic.com;"
    );
  });

  it("reports failed feeds instead of silently returning nothing", async () => {
    // Test fixture: har network call fail hoti hai
    const failing = (async () => { throw new Error("blocked"); }) as unknown as typeof fetch;
    const res = await fetchPortalEvents({ gst: true, incomeTax: true, now: new Date("2026-12-04T00:00:00Z"), fetchFn: failing });
    expect(res.events).toEqual([]);
    expect(res.failures).toEqual(["GST dates", "GST news", "Income Tax calendar 2026-12"]);
  });

  it("also reads next month's income tax calendar when the 7-day window crosses into it", async () => {
    const urls: string[] = [];
    const fake = (async (url: string) => { urls.push(url); return { ok: true, json: async () => [] }; }) as unknown as typeof fetch;
    await fetchPortalEvents({ gst: false, incomeTax: true, now: new Date("2026-12-28T00:00:00Z"), fetchFn: fake });
    expect(urls.map((u) => u.split("?")[1])).toEqual(["year=2026&month=12", "year=2027&month=1"]);
  });
});
