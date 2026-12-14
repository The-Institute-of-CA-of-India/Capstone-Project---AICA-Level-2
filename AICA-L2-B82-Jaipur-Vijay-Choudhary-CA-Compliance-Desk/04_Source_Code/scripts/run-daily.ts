/** Runs the daily job on a running app: npm run daily */
const url = `${process.env.APP_URL || "http://localhost:3100"}/api/cron/daily`;
const secret = process.env.CRON_SECRET;
if (!secret) throw new Error("Set CRON_SECRET in .env.local");

const response = await fetch(url, { method: "POST", headers: { Authorization: `Bearer ${secret}` } });
console.log(response.status, await response.text());
if (!response.ok) process.exitCode = 1;

export {};
