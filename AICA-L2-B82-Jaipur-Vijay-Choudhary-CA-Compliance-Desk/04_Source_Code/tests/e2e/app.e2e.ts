import { expect, type Page, test } from "@playwright/test";

// All names, numbers and secrets here are invented.
const API = "http://127.0.0.1:54399/rest/v1";
const SERVICE = { Authorization: "Bearer local-test-secret", Prefer: "return=representation" };
const FIRM = "Invented Traders";
let clientId: string;

async function signIn(page: Page, email: string) {
  await page.goto("/login");
  await page.locator('input[name="email"]').fill(email);
  await page.locator('input[name="password"]').fill("invented-test-pass");
  await page.locator('button[type="submit"]').click();
  await page.waitForURL("**/today");
}

const noSideScroll = async (page: Page) =>
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);

test.describe.configure({ mode: "serial" });

test.beforeAll(async ({ request }) => {
  const created = await request.post(`${API}/clients`, {
    headers: SERVICE,
    data: { firm_name: FIRM, proprietor_name: "Sample Name", mobile: "919000000000" },
  });
  clientId = (await created.json())[0].id;
  const [gstr1] = await (
    await request.get(`${API}/compliance_types?select=id&code=eq.GSTR1`, { headers: SERVICE })
  ).json();
  await request.post(`${API}/client_compliances`, {
    headers: SERVICE,
    data: { client_id: clientId, compliance_id: gstr1.id, applies: true },
  });
  const job = await request.post("/api/cron/daily", {
    headers: { Authorization: "Bearer local-test-cron-secret-0123456789abcdef" },
  });
  expect(job.ok()).toBe(true);
});

test("the daily job refuses callers without the secret", async ({ request }) => {
  expect((await request.post("/api/cron/daily")).status()).toBe(401);
});

test("staff send a reminder and mark a return filed, and see no money", async ({ page }) => {
  await signIn(page, "staff@example.test");
  await expect(page.getByRole("link", { name: FIRM }).filter({ visible: true }).first()).toBeVisible();
  await expect(page.getByText("Outstanding payments")).toHaveCount(0);
  await noSideScroll(page);

  await page.goto("/remind");
  const send = page.getByRole("link", { name: "Send on WhatsApp" }).first();
  expect(await send.getAttribute("href")).toContain("https://wa.me/919000000000?text=");
  // Record the send without leaving for WhatsApp.
  await send.evaluate((a) => a.addEventListener("click", (e) => e.preventDefault()));
  await send.click();
  await expect(page.getByText("The queue is empty.")).toBeVisible();

  await page.goto(`/clients/${clientId}`);
  await page.getByText("Mark filed").first().click();
  await page.getByLabel("Acknowledgment / ARN (optional)").first().fill("INVENTED-ARN");
  await page.getByRole("button", { name: "Confirm filed" }).first().click();
  // The filed card moves into a collapsed history, so check it is there.
  await expect(page.getByText("Ack / ARN: INVENTED-ARN")).toHaveCount(1);

  await expect(page.getByRole("link", { name: "Payments" })).toHaveCount(0); // no tab, no menu item
  await page.goto("/payments");
  await page.waitForURL("**/today");
});

test("owner keeps a ledger and a masked login", async ({ page }) => {
  await signIn(page, "owner@example.test");

  await page.goto(`/clients/${clientId}?tab=payments`);
  await page.getByText("+ Add bill").click();
  const bill = page.locator("details", { hasText: "+ Add bill" });
  await bill.getByLabel("Amount (₹)").fill("750");
  await bill.getByRole("button", { name: "Save bill" }).click();
  await expect(page.getByText("₹750 due").first()).toBeVisible();
  await noSideScroll(page);

  await page.goto(`/clients/${clientId}?tab=logins`);
  await page.getByText("+ Add login").click();
  await page.getByLabel("Portal", { exact: true }).fill("GST portal");
  await page.getByLabel("Portal username").fill("invented-user");
  await page.getByLabel("Portal password").fill("invented-portal-secret");
  await page.getByRole("button", { name: "Encrypt and save" }).click();
  await expect(page.getByText("Saved, encrypted")).toBeVisible();
  expect(await page.content()).not.toContain("invented-portal-secret");

  await page.getByText("Reveal", { exact: true }).click();
  await page.getByLabel("Your app password").fill("wrong-password");
  await page.getByRole("button", { name: "Show login" }).click();
  await expect(page.getByText("Wrong password")).toBeVisible();
  await page.getByLabel("Your app password").fill("invented-test-pass");
  await page.getByRole("button", { name: "Show login" }).click();
  await expect(page.getByText("invented-portal-secret")).toBeVisible();
  await page.getByRole("button", { name: "Hide now" }).click();
  await expect(page.getByText("invented-portal-secret")).toHaveCount(0);

  await page.goto("/more/audit?type=vault");
  await expect(page.getByText("Viewed a login")).toBeVisible();
});

test("can be installed on a phone and says so when offline", async ({ page, context }) => {
  await page.goto("/login");
  await page.evaluate(() => navigator.serviceWorker.ready);

  const session = await context.newCDPSession(page);
  const { errors } = await session.send("Page.getAppManifest");
  expect(errors).toEqual([]);
  const { installabilityErrors } = await session.send("Page.getInstallabilityErrors");
  // Test browsers use a private profile, which can never install.
  expect(installabilityErrors.map((e) => e.errorId).filter((id) => id !== "in-incognito")).toEqual([]);

  await page.reload();
  await context.setOffline(true);
  await page.goto("/today");
  await expect(page.locator("body")).toContainText(/offline/i);
  await context.setOffline(false);
});
