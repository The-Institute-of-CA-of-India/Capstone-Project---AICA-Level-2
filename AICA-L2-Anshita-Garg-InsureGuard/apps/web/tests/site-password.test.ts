import { NextRequest } from "next/server";
import { afterEach, describe, expect, it } from "vitest";

import { middleware } from "@/middleware";

const req = (auth?: string) => new NextRequest("https://insureguard.example/dashboard", { headers: auth ? { authorization: auth } : {} });
const basic = (u: string, p: string) => "Basic " + btoa(`${u}:${p}`);

describe("optional site password (SITE_PASSWORD)", () => {
  afterEach(() => {
    delete process.env.SITE_PASSWORD;
    delete process.env.SITE_USERNAME;
  });

  it("lets everything through when SITE_PASSWORD is not set (local development)", () => {
    expect(middleware(req()).status).toBe(200);
  });

  it("asks for a password when it is set", () => {
    process.env.SITE_PASSWORD = "s3cret-demo";
    const res = middleware(req());
    expect(res.status).toBe(401);
    expect(res.headers.get("www-authenticate")).toContain("Basic");
  });

  it("accepts the right user name and password, and nothing else", () => {
    process.env.SITE_PASSWORD = "s3cret-demo";
    expect(middleware(req(basic("insureguard", "s3cret-demo"))).status).toBe(200);
    expect(middleware(req(basic("insureguard", "wrong"))).status).toBe(401);
    expect(middleware(req(basic("someone", "s3cret-demo"))).status).toBe(401);
    expect(middleware(req("Basic !!!not-base64"))).toHaveProperty("status", 401);
    expect(middleware(req("Bearer s3cret-demo")).status).toBe(401);
    process.env.SITE_USERNAME = "riskcell";
    expect(middleware(req(basic("riskcell", "s3cret-demo"))).status).toBe(200);
    expect(middleware(req(basic("insureguard", "s3cret-demo"))).status).toBe(401);
  });

  it("keeps passwords containing a colon intact", () => {
    process.env.SITE_PASSWORD = "a:b:c";
    expect(middleware(req(basic("insureguard", "a:b:c"))).status).toBe(200);
  });
});
