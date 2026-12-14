import { describe, expect, it } from "vitest";
import { parseCsv } from "@/lib/import/csv";
import { firmKey, openingEntries, planImport } from "@/lib/import/plan";
import { readCredentials } from "@/lib/import/secrets";
import { parseDate, parseMoney, parseMonth, readSheet, type Sheet, tabOfFile } from "@/lib/import/sheet";

// Everything here is invented.
const sheet = (tab: Parameters<typeof readSheet>[0], csv: string): Sheet => readSheet(tab, parseCsv(csv))!;

describe("reading files", () => {
  it("parses quotes, commas, new lines and Hindi", () => {
    expect(parseCsv('﻿a,b\r\n"x, ""y""","नमस्ते\nदूसरी"\r\n')).toEqual([
      ["a", "b"],
      ['x, "y"', "नमस्ते\nदूसरी"],
    ]);
  });

  it("recognises tab names and finds the heading row", () => {
    expect(tabOfFile("clinte master - Payment Reminder.csv")).toBe("Payment Reminder");
    expect(tabOfFile("clients.csv")).toBe("clintes");
    expect(tabOfFile("clinte master - OS.csv")).toBeNull();
    const s = sheet("GST", "My GST sheet,\n,\nFirm Name,Mobile\nA,1\n");
    expect(s.headings).toEqual(["Firm Name", "Mobile"]);
    expect(s.rows).toEqual([{ line: 4, cells: ["A", "1"] }]);
    expect(readSheet("GST", [["x", "y"], ["1", "2"]])).toBeNull();
  });

  it("reads Indian dates, months and amounts", () => {
    expect(parseDate("02/12/2026")).toBe("2026-12-02");
    expect(parseDate("2-Dec-26")).toBe("2026-12-02");
    expect(parseDate("31/02/2026")).toBeNull();
    expect(parseMonth("April 2025")).toBe("2025-04-01");
    expect(parseMonth("Apr-25")).toBe("2025-04-01");
    expect(parseMoney("₹ 1,50,000.50")).toBe(150000.5);
    expect(parseMoney("-")).toBeNull();
    expect(parseMoney("paid")).toBeNaN();
  });
});

describe("planning the import", () => {
  const master = sheet(
    "clintes",
    "Firm Name,Proprietor Name,GSTR-1\nExample Traders,Sample Name,Due today\nSample Stores,,\n,Nobody,\nM/s Example Traders,Again,\n",
  );
  const gst = sheet(
    "GST",
    [
      "Firm Name,Mobile No,GSTIN,GSTR-1,GSTR-3B,GST User ID,GST Password,GSTR-1 Message",
      "EXAMPLE TRADERS,90000 00000 / 90000 00001,08AAAAA0000A1Z5,DONE,Pending,u1,secret-1,hello",
      "Sample Store,123,bad,November,,u2,secret-2,",
    ].join("\n"),
  );
  const plan = planImport([gst, master]);

  it("creates clients from the master tab and enriches them from the others", () => {
    expect(plan.clients.map((c) => c.firm_name)).toEqual(["Example Traders", "Sample Stores"]);
    expect(plan.clients[0]).toMatchObject({ mobile: "919000000000", gstin: "08AAAAA0000A1Z5" });
    expect(plan.filed).toEqual([{ key: firmKey("Example Traders"), code: "GSTR1" }]);
  });

  it("gives a client the compliances of the tabs that list them", () => {
    // Both clients are on the GST tab once the spelling is aliased.
    const both = planImport([master, gst], { aliases: { "Sample Store": "Sample Stores" } });
    expect(both.applies.map((a) => `${a.key} ${a.code}`)).toEqual([
      "exampletraders GSTR1",
      "exampletraders GSTR3B",
      "samplestores GSTR1",
      "samplestores GSTR3B",
    ]);
  });

  it("reports blank names, duplicates, spelling mismatches and extra numbers", () => {
    const problems = plan.notes.map((n) => n.problem).join("\n");
    expect(problems).toContain("Blank firm name");
    expect(problems).toContain("Duplicate firm name");
    expect(problems).toContain('did you mean "Sample Stores"');
    expect(problems).toContain("only the first was kept");
  });

  it("never carries a password into the ordinary plan", () => {
    expect(JSON.stringify(plan)).not.toMatch(/secret-|u1|u2/);
  });

  it("follows an alias, then reports the bad phone and month-name status", () => {
    const mapping = { aliases: { "Sample Store": "Sample Stores" } };
    const problems = planImport([master, gst], mapping).notes.map((n) => n.problem).join("\n");
    expect(problems).toContain('Bad phone number for "Sample Store"');
    expect(problems).toContain("holds a month name");
  });

  it("reads credentials only through the vault importer", () => {
    expect(readCredentials(gst)[0]).toEqual({
      line: 2,
      firm: "EXAMPLE TRADERS",
      label: "GST portal",
      secret: { username: "u1", password: "secret-1" },
    });
  });
});

describe("when the master tab is out of date and ignored", () => {
  const ignore = { ignoreTabs: ["clintes" as const] };
  const calendar = sheet("Calendar", "Type,NAME OF FIRM\nTrader,Example Traders\n");
  const pf = sheet("PF", "NAME OF FIRM,NAME\nExample Traders,Asha Sample\nSample Stores,Ravi Sample\n");
  const esi = sheet("ESI", "NAME OF FIRM,NAME\nSample Storess,Ravi Sample\n");

  it("takes clients from every other tab and reports near spellings", () => {
    const plan = planImport([calendar, pf, esi], ignore);
    expect(plan.clients.map((c) => c.firm_name)).toEqual(["Example Traders", "Sample Stores", "Sample Storess"]);
    expect(plan.notes.map((n) => n.problem).join("\n")).toContain('looks like "Sample Stores"');
  });

  it("takes the proprietor from the NAME column beside the firm name", () => {
    const plan = planImport([calendar, pf], ignore);
    expect(plan.clients.map((c) => c.proprietor_name)).toEqual(["Asha Sample", "Ravi Sample"]);
  });

  it("does not make clients from a tab that only has a person's NAME", () => {
    const gst = sheet("GST", "NAME,Mobile\nAsha Sample,9000000000\n");
    const plan = planImport([calendar, gst], ignore);
    expect(plan.clients.map((c) => c.firm_name)).toEqual(["Example Traders"]);
    expect(plan.notes.map((n) => n.problem).join("\n")).toContain("NAME OF FIRM");
  });
});

describe("GST month names and schemes", () => {
  const gst = sheet(
    "GST",
    [
      "Firm Name,SCHEME,GSTR1,GSTR 3B",
      "Example Traders,REGULAR,November,October",
      "Sample Stores,QRMPE,September,June",
      "Sample Mills,CLOSED,March,March",
    ].join("\n"),
  );
  const plan = planImport([gst], { monthNameMeans: "filed" }, "2026-12-14");

  it("reads a month name as filed up to that month", () => {
    expect(plan.filed).toContainEqual({ key: firmKey("Example Traders"), code: "GSTR1", upto: "2026-11-01" });
    expect(plan.filed).toContainEqual({ key: firmKey("Example Traders"), code: "GSTR3B", upto: "2026-10-01" });
  });

  it("gives QRMP clients the quarterly returns", () => {
    expect(plan.applies.filter((a) => a.key === firmKey("Sample Stores")).map((a) => a.code)).toEqual([
      "GSTR1_Q",
      "GSTR3B_Q",
    ]);
    expect(plan.filed).toContainEqual({ key: firmKey("Sample Stores"), code: "GSTR1_Q", upto: "2026-09-01" });
    expect(plan.clients.map((c) => c.gst_scheme)).toEqual(["REGULAR", "QRMP", "CLOSED"]);
  });

  it("switches nothing on for a closed registration", () => {
    expect(plan.applies.some((a) => a.key === firmKey("Sample Mills"))).toBe(false);
    expect(plan.filed.some((f) => f.key === firmKey("Sample Mills"))).toBe(false);
  });

  it("lists returns older than what the app tracks", () => {
    const behind = plan.notes.filter((n) => n.problem.includes("earlier returns")).map((n) => n.problem);
    expect(behind).toEqual([expect.stringContaining('GSTR3B_Q for "Sample Stores" filed only up to Jun 2026')]);
  });

  it("takes a month later in the year to mean last year", () => {
    const january = planImport([gst], { monthNameMeans: "filed" }, "2027-01-10");
    expect(january.filed).toContainEqual({ key: firmKey("Example Traders"), code: "GSTR1", upto: "2026-11-01" });
  });
});

describe("logins whose username column is only an ID", () => {
  const tds = sheet("TDS", "Firm Name,Traces USER NAME,PASSWORD,E-filling,PASSWORD\nExample Traders,t1,secret-1,e1,secret-2\n");
  const roc = sheet("ROC", "Firm Name,mca business id,PASSWORD,Director id,PASSWORD\nExample Traders,m1,secret-3,d1,secret-4\n");

  it("keeps the ID as the username and names the portal", () => {
    expect([...readCredentials(tds), ...readCredentials(roc)].map((c) => [c.label, c.secret.username])).toEqual([
      ["TRACES", "t1"],
      ["Income tax e-filing", "e1"],
      ["MCA - mca business id", "m1"],
      ["MCA - Director id", "d1"],
    ]);
  });
});

describe("payment balances", () => {
  const pay = sheet(
    "Payment Reminder",
    "Firm Name,Bill Date,Current Bill Amount,Receipt Amount,Opening Balance,Net Due\nExample Traders,02/12/2026,1500,200,500,1800\n",
  );
  const [payment] = planImport([sheet("clintes", "Firm Name\nExample Traders\n"), pay]).payments;

  it("reproduces net due and does not bill this month twice", () => {
    const entries = openingEntries(payment, "2026-12-10");
    expect(entries.map((e) => [e.kind, e.amount])).toEqual([
      ["opening", 300],
      ["fee", 1500],
    ]);
    expect(entries[1].period_start).toBe("2026-12-01");
  });

  it("uses a single opening balance when the bill is from an earlier month", () => {
    expect(openingEntries(payment, "2027-01-05").map((e) => [e.kind, e.amount])).toEqual([["opening", 1800]]);
  });
});
