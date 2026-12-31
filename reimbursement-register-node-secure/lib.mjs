import crypto from "node:crypto";

export const DEFAULT_POLICIES = [
  { id: "telephone", name: "Telephone", period: "monthly", limitA: 2000, limitB: 1000, repeatYears: null, perChild: false, maxChildren: null, eligibleDependants: [], billRequired: false },
  { id: "medical", name: "Medical", period: "financial_year", limitA: 50000, limitB: 30000, repeatYears: null, perChild: false, maxChildren: null, eligibleDependants: ["spouse", "child", "parent"], billRequired: true },
  { id: "laptop", name: "Laptop purchase", period: "repeat_years", limitA: 80000, limitB: 60000, repeatYears: 4, perChild: false, maxChildren: null, eligibleDependants: [], billRequired: true },
  { id: "mobile", name: "Mobile purchase", period: "repeat_years", limitA: 30000, limitB: 20000, repeatYears: 3, perChild: false, maxChildren: null, eligibleDependants: [], billRequired: true },
  { id: "education", name: "Children’s education allowance", period: "financial_year", limitA: 30000, limitB: 20000, repeatYears: null, perChild: true, maxChildren: 2, eligibleDependants: ["child"], billRequired: true },
  { id: "travel", name: "Travel allowance", period: "per_trip", limitA: 25000, limitB: 15000, repeatYears: null, perChild: false, maxChildren: null, eligibleDependants: [], billRequired: true },
  { id: "ltc", name: "LTC", period: "ltc_block", limitA: 100000, limitB: 60000, repeatYears: null, perChild: false, maxChildren: null, eligibleDependants: ["spouse", "child", "parent"], billRequired: true }
];

export function hashPassword(password) {
  return crypto.createHash("sha256").update(password).digest("hex");
}

export function id(prefix = "id") {
  return `${prefix}_${crypto.randomUUID().replaceAll("-", "").slice(0, 16)}`;
}

export function financialYear(dateLike) {
  const d = new Date(`${dateLike}T00:00:00`);
  const year = d.getFullYear();
  const start = d.getMonth() >= 3 ? year : year - 1;
  return `${start}-${start + 1}`;
}

export function monthKey(dateLike) {
  return String(dateLike).slice(0, 7);
}

export function ltcBlockKey(dateLike, blocks) {
  const year = new Date(`${dateLike}T00:00:00`).getFullYear();
  const block = blocks.find((b) => year >= b.startYear && year <= b.endYear);
  return block ? block.id : null;
}

export function periodKey(policy, billDate, claim, blocks = []) {
  if (policy.period === "monthly") return monthKey(billDate);
  if (policy.period === "financial_year") return financialYear(billDate);
  if (policy.period === "ltc_block") return ltcBlockKey(billDate, blocks);
  if (policy.period === "per_trip") return claim.tripReference || claim.id;
  if (policy.period === "repeat_years") {
    const d = new Date(`${billDate}T00:00:00`);
    return `${d.getFullYear()}-${d.getMonth() + 1}`;
  }
  return financialYear(billDate);
}

export function policyLimit(policy, grade, dependantId = null) {
  const base = grade === "A" ? policy.limitA : policy.limitB;
  return policy.perChild && dependantId ? base : base;
}

export function activeClaimsForPeriod(db, employeeId, policy, claim, includePending = true) {
  const key = periodKey(policy, claim.billDate, claim, db.ltcBlocks);
  return db.claims.filter((c) => {
    if (c.employeeId !== employeeId || c.claimTypeId !== policy.id) return false;
    if (c.status === "rejected" || c.status === "draft") return false;
    if (!includePending && c.status === "pending") return false;
    return periodKey(policy, c.billDate, c, db.ltcBlocks) === key;
  });
}

export function calculateClaim(db, employee, policy, draft, includePending = true) {
  const usedClaims = activeClaimsForPeriod(db, employee.id, policy, draft, includePending);
  const used = usedClaims.reduce((sum, c) => sum + Number(c.eligibleAmount || 0), 0);
  let limit = policyLimit(policy, employee.grade, draft.dependantId);
  if (policy.perChild) limit = limit;
  const available = Math.max(0, limit - used);
  const amount = Number(draft.amount || 0);
  const eligible = Math.min(amount, available);
  return { limit, used, available, eligibleAmount: eligible, excessAmount: Math.max(0, amount - eligible) };
}

export function balanceFor(db, employee, policy, periodDate = new Date().toISOString().slice(0, 10)) {
  const draft = { billDate: periodDate, id: "balance", tripReference: null, dependantId: null };
  const claims = activeClaimsForPeriod(db, employee.id, policy, draft, true);
  const used = claims.reduce((sum, c) => sum + Number(c.eligibleAmount || 0), 0);
  const limit = policyLimit(policy, employee.grade);
  return { limit, used, balance: Math.max(0, limit - used), percentage: limit ? Math.min(100, Math.round((used / limit) * 100)) : 0 };
}

export function makeSeed() {
  const employees = Array.from({ length: 21 }, (_, i) => {
    const n = i + 1;
    const names = ["Aarav Mehta", "Diya Shah", "Kabir Rao", "Ananya Iyer", "Vivaan Nair", "Ishita Das", "Aditya Menon", "Meera Joshi", "Arjun Kapoor", "Riya Sen", "Kunal Verma", "Sara Khan", "Rohan Bhat", "Nisha Pillai", "Dev Malhotra", "Tara Bose", "Neil Sinha", "Pooja Jain", "Aman Gupta", "Maya Roy", "Yash Patel"];
    return { id: `emp_${String(n).padStart(3, "0")}`, employeeCode: `EMP${String(n).padStart(3, "0")}`, name: names[i], email: "", department: i % 3 === 0 ? "Finance" : i % 3 === 1 ? "Operations" : "Technology", grade: i % 3 === 0 ? "A" : "B", joiningDate: `202${i % 5}-04-01`, active: true };
  });
  const users = [];
  const dependants = [
    { id: "dep_001", employeeId: "emp_001", name: "Nisha Mehta", relationship: "spouse", dateOfBirth: "1993-06-12", dependent: true, active: true },
    { id: "dep_002", employeeId: "emp_001", name: "Ira Mehta", relationship: "child", dateOfBirth: "2019-11-04", dependent: true, active: true },
    { id: "dep_003", employeeId: "emp_001", name: "Rajesh Mehta", relationship: "parent", dateOfBirth: "1960-01-19", dependent: true, active: true }
  ];
  return { schemaVersion: 2, users, employees, dependants, policies: DEFAULT_POLICIES, ltcBlocks: [{ id: "ltc_2026_2029", label: "2026–2029", startYear: 2026, endYear: 2029, journeys: 2, active: true }], claims: [], documents: [], auditLogs: [], notifications: [], settings: { pendingReserves: true, currency: "INR" }, approverAssignments: [] };
}
