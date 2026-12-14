import { randomBytes } from "node:crypto";
import { defineConfig } from "@playwright/test";

// Browser tests run against a local stand-in with invented data. These values
// override .env.local, so they can never reach the real database.
const env = {
  NEXT_PUBLIC_SUPABASE_URL: "http://127.0.0.1:54399",
  NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: "local-test-publishable",
  SUPABASE_SECRET_KEY: "local-test-secret",
  CRON_SECRET: "local-test-cron-secret-0123456789abcdef",
  VAULT_KEY: randomBytes(32).toString("base64"),
  RESEND_API_KEY: "",
};

export default defineConfig({
  testDir: "tests/e2e",
  testMatch: "*.e2e.ts",
  workers: 1,
  timeout: 60_000,
  use: {
    baseURL: "http://localhost:3100",
    // The browser already installed with Windows; nothing extra to download.
    channel: process.env.E2E_BROWSER || "msedge",
    viewport: { width: 360, height: 740 },
    hasTouch: true,
  },
  webServer: [
    {
      command: "npx tsx tests/e2e/standin.mts",
      port: 54399,
      reuseExistingServer: false,
    },
    {
      command: "npm run build && npm run start",
      url: "http://localhost:3100/login",
      env,
      reuseExistingServer: false,
      timeout: 240_000,
    },
  ],
});
