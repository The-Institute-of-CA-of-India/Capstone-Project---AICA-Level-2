import assert from "node:assert/strict";
import { makeSeed, calculateClaim, balanceFor, financialYear, periodKey } from "./lib.mjs";

const db = makeSeed();
const employee = db.employees[0];
const medical = db.policies.find((p) => p.id === "medical");

assert.equal(financialYear("2026-03-31"), "2025-2026");
assert.equal(financialYear("2026-04-01"), "2026-2027");

let c = calculateClaim(db, employee, medical, { id: "x", billDate: "2026-05-01", amount: 10000, dependantId: null }, true);
assert.equal(c.limit, 50000);
assert.equal(c.eligibleAmount, 10000);
assert.equal(c.excessAmount, 0);

db.claims.push({ id: "existing", employeeId: employee.id, claimTypeId: medical.id, billDate: "2026-05-01", amount: 48000, eligibleAmount: 48000, status: "approved" });
c = calculateClaim(db, employee, medical, { id: "x", billDate: "2026-06-01", amount: 10000, dependantId: null }, true);
assert.equal(c.available, 2000);
assert.equal(c.eligibleAmount, 2000);
assert.equal(c.excessAmount, 8000);

db.claims[0].status = "rejected";
assert.equal(balanceFor(db, employee, medical, "2026-06-01").used, 0);

const laptop = db.policies.find((p) => p.id === "laptop");
assert.equal(periodKey(laptop, "2026-08-20", { id: "l" }, db.ltcBlocks), "2026-8");
assert.equal(db.ltcBlocks[0].journeys, 2);

console.log("All reimbursement calculation tests passed.");
