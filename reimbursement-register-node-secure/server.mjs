import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";
import { makeSeed, hashPassword, id, financialYear, calculateClaim, balanceFor } from "./lib.mjs";

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const PUBLIC = path.join(ROOT, "public");
const DATA = path.join(ROOT, "data");
const UPLOADS = path.join(DATA, "uploads");
fs.mkdirSync(UPLOADS, { recursive: true });
const DB_FILE = path.join(DATA, "db.json");
let db = fs.existsSync(DB_FILE) ? JSON.parse(fs.readFileSync(DB_FILE, "utf8")) : makeSeed();
if (!fs.existsSync(DB_FILE)) fs.writeFileSync(DB_FILE, JSON.stringify(db, null, 2));
const legacyDemoEmails = new Set(["admin@reimburse.local", "approver@reimburse.local", "employee01@reimburse.local"]);
if (!db.schemaVersion || db.schemaVersion < 2) {
  db.users = (db.users || []).filter((u) => !legacyDemoEmails.has(String(u.email || "").toLowerCase()));
  db.approverAssignments = (db.approverAssignments || []).filter((a) => db.users.some((u) => u.id === a.userId));
  db.schemaVersion = 2;
  fs.writeFileSync(DB_FILE, JSON.stringify(db, null, 2));
}
const sessions = new Map();
const streams = new Set();

const mime = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json" };
function save() { fs.writeFileSync(DB_FILE, JSON.stringify(db, null, 2)); }
function send(res, status, body, headers = {}) { const data = typeof body === "string" || Buffer.isBuffer(body) ? body : JSON.stringify(body); res.writeHead(status, { "Content-Type": Buffer.isBuffer(data) ? "application/octet-stream" : (headers["Content-Type"] || "application/json; charset=utf-8"), ...headers }); res.end(data); }
function readBody(req) { return new Promise((resolve, reject) => { const chunks = []; let size = 0; req.on("data", (c) => { size += c.length; if (size > 30 * 1024 * 1024) { reject(new Error("Request too large")); req.destroy(); } else chunks.push(c); }); req.on("end", () => resolve(Buffer.concat(chunks))); req.on("error", reject); }); }
function jsonBody(req) { return readBody(req).then((b) => b.length ? JSON.parse(b.toString("utf8")) : {}); }
function cookie(req, key) { const raw = req.headers.cookie || ""; const part = raw.split(";").map((x) => x.trim()).find((x) => x.startsWith(`${key}=`)); return part ? decodeURIComponent(part.slice(key.length + 1)) : null; }
function userFrom(req) { const token = cookie(req, "rr_session"); return token ? db.users.find((u) => u.id === sessions.get(token)) : null; }
function publicUser(u) { return u && { id: u.id, name: u.name, email: u.email, role: u.role, employeeId: u.employeeId }; }
function audit(user, action, entityId, details = {}) { db.auditLogs.unshift({ id: id("audit"), userId: user.id, userName: user.name, action, entityId, details, createdAt: new Date().toISOString() }); }
function publish(event, payload = {}) { const message = `event: ${event}\ndata: ${JSON.stringify(payload)}\n\n`; for (const res of streams) res.write(message); }
function employeeForUser(user) { return user?.employeeId ? db.employees.find((e) => e.id === user.employeeId) : null; }
function canSeeClaim(user, claim) { if (user.role === "administrator") return true; if (user.role === "employee") return claim.employeeId === user.employeeId; const emp = db.employees.find((e) => e.id === claim.employeeId); return !!emp && (db.approverAssignments.some((a) => a.userId === user.id && (a.department === "*" || a.department === emp.department) && (a.grade === "*" || a.grade === emp.grade))); }
function visibleClaims(user) { return db.claims.filter((c) => canSeeClaim(user, c)).map((c) => ({ ...c, employeeName: db.employees.find((e) => e.id === c.employeeId)?.name || "", claimTypeName: db.policies.find((p) => p.id === c.claimTypeId)?.name || "", documentCount: db.documents.filter((d) => d.claimId === c.id).length })); }
function visibleEmployees(user) { if (user.role === "administrator") return db.employees; if (user.role === "employee") return db.employees.filter((e) => e.id === user.employeeId); return db.employees.filter((e) => db.approverAssignments.some((a) => a.userId === user.id && (a.department === "*" || a.department === e.department) && (a.grade === "*" || a.grade === e.grade))); }
function safeUsers() { return db.users.map((u) => publicUser(u)); }
function bootstrap(user) { const employees = visibleEmployees(user); const claims = visibleClaims(user); return { user: publicUser(user), users: user.role === "administrator" ? safeUsers() : [], employees, dependants: db.dependants.filter((d) => user.role === "administrator" || d.employeeId === user.employeeId || employees.some((e) => e.id === d.employeeId)), policies: db.policies, ltcBlocks: db.ltcBlocks, claims, settings: db.settings, balances: employees.flatMap((e) => db.policies.map((p) => ({ employeeId: e.id, employeeName: e.name, grade: e.grade, policyId: p.id, policyName: p.name, ...balanceFor(db, e, p) }))), notifications: db.notifications.filter((n) => n.userId === user.id).slice(0, 20), auditLogs: user.role === "administrator" ? db.auditLogs.slice(0, 100) : [] }; }
function requireUser(req, res) { const user = userFrom(req); if (!user) { send(res, 401, { error: "Please log in" }); return null; } return user; }
function parsePath(req) { return new URL(req.url, `http://${req.headers.host}`).pathname; }

async function api(req, res, pathname) {
  if (req.method === "GET" && pathname === "/api/setup/status") return send(res, 200, { needsSetup: !db.users.some((u) => u.role === "administrator") });
  if (req.method === "POST" && pathname === "/api/setup/admin") {
    if (db.users.some((u) => u.role === "administrator")) return send(res, 409, { error: "An administrator already exists" });
    const body = await jsonBody(req); const name = String(body.name || "").trim(); const email = String(body.email || "").trim().toLowerCase(); const password = String(body.password || "");
    if (!name || !email || password.length < 8) return send(res, 400, { error: "Name, email and a password of at least 8 characters are required" });
    if (db.users.some((u) => u.email === email)) return send(res, 409, { error: "This email already has a login" });
    db.users.push({ id: id("usr"), name, email, passwordHash: hashPassword(password), role: "administrator", employeeId: null }); save(); return send(res, 201, { user: publicUser(db.users.at(-1)) });
  }
  if (req.method === "POST" && pathname === "/api/auth/login") {
    const { email, password } = await jsonBody(req); const user = db.users.find((u) => u.email.toLowerCase() === String(email || "").toLowerCase() && u.passwordHash === hashPassword(password || ""));
    if (!user) return send(res, 401, { error: "Invalid email or password" });
    const token = crypto.randomBytes(24).toString("hex"); sessions.set(token, user.id); send(res, 200, { user: publicUser(user) }, { "Set-Cookie": `rr_session=${encodeURIComponent(token)}; HttpOnly; SameSite=Lax; Path=/` }); return;
  }
  if (req.method === "POST" && pathname === "/api/auth/logout") { const token = cookie(req, "rr_session"); if (token) sessions.delete(token); return send(res, 200, { ok: true }, { "Set-Cookie": "rr_session=; Max-Age=0; Path=/" }); }
  const user = requireUser(req, res); if (!user) return;
  if (req.method === "GET" && pathname === "/api/bootstrap") return send(res, 200, bootstrap(user));
  if (req.method === "POST" && pathname === "/api/users") {
    if (user.role !== "administrator") return send(res, 403, { error: "Administrator only" });
    const body = await jsonBody(req); const name = String(body.name || "").trim(); const email = String(body.email || "").trim().toLowerCase(); const password = String(body.password || ""); const role = body.role;
    if (!name || !email || password.length < 8 || !["employee", "approver", "administrator"].includes(role)) return send(res, 400, { error: "Name, email, password and a valid role are required" });
    if (db.users.some((u) => u.email === email)) return send(res, 409, { error: "This email already has a login" });
    if (role === "employee" && !body.employeeId) return send(res, 400, { error: "An employee login must be linked to an employee record" });
    const created = { id: id("usr"), name, email, passwordHash: hashPassword(password), role, employeeId: body.employeeId || null }; db.users.push(created);
    if (role === "approver") db.approverAssignments.push({ id: id("assign"), userId: created.id, department: body.department || "*", grade: body.grade || "*" });
    audit(user, "login_created", created.id, { email, role }); save(); return send(res, 201, { user: publicUser(created) });
  }
  if (req.method === "POST" && pathname === "/api/employees") {
    if (user.role !== "administrator") return send(res, 403, { error: "Administrator only" });
    const body = await jsonBody(req); const name = String(body.name || "").trim(); const email = String(body.email || "").trim().toLowerCase(); const password = String(body.password || "");
    if (!name || !email || password.length < 8 || !body.department || !["A", "B"].includes(body.grade)) return send(res, 400, { error: "Name, email, password, department and grade are required" });
    if (db.users.some((u) => u.email === email)) return send(res, 409, { error: "This email already has a login" });
    const employee = { id: id("emp"), employeeCode: `EMP${String(db.employees.length + 1).padStart(3, "0")}`, name, email, department: body.department, grade: body.grade, joiningDate: body.joiningDate || new Date().toISOString().slice(0, 10), active: true }; db.employees.push(employee);
    const created = { id: id("usr"), name, email, passwordHash: hashPassword(password), role: "employee", employeeId: employee.id }; db.users.push(created); audit(user, "employee_created", employee.id, { loginId: created.id }); save(); return send(res, 201, { employee, user: publicUser(created) });
  }
  if (req.method === "GET" && pathname === "/api/stream") { res.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-cache", Connection: "keep-alive" }); res.write(`event: connected\ndata: ${JSON.stringify({ at: new Date().toISOString() })}\n\n`); streams.add(res); req.on("close", () => streams.delete(res)); return; }
  if (req.method === "GET" && pathname.startsWith("/api/documents/")) { const doc = db.documents.find((d) => d.id === pathname.split("/").pop()); const claim = doc && db.claims.find((c) => c.id === doc.claimId); if (!doc || !claim || !canSeeClaim(user, claim)) return send(res, 404, { error: "Document not found" }); if (!fs.existsSync(doc.path)) return send(res, 404, { error: "File not found" }); res.writeHead(200, { "Content-Type": doc.mimeType, "Content-Disposition": `inline; filename="${doc.originalName.replaceAll('"', "")}"` }); fs.createReadStream(doc.path).pipe(res); return; }
  if (req.method === "POST" && pathname === "/api/claims") {
    const body = await jsonBody(req); const employeeId = user.role === "employee" ? user.employeeId : body.employeeId; const employee = db.employees.find((e) => e.id === employeeId); const policy = db.policies.find((p) => p.id === body.claimTypeId);
    if (!employee || !policy) return send(res, 400, { error: "Employee and claim type are required" });
    if (!body.billDate || new Date(`${body.billDate}T00:00:00`) > new Date()) return send(res, 400, { error: "Bill date cannot be in the future" });
    if (Number(body.amount) <= 0) return send(res, 400, { error: "Amount must be greater than zero" });
    if (db.claims.some((c) => c.employeeId === employee.id && String(c.billNumber).toLowerCase() === String(body.billNumber || "").trim().toLowerCase())) return send(res, 409, { error: "Duplicate bill number for this employee" });
    if (policy.eligibleDependants.length && !body.dependantId) return send(res, 400, { error: "Please select an eligible dependant" });
    if (body.dependantId) { const dep = db.dependants.find((d) => d.id === body.dependantId && d.employeeId === employee.id && d.active); if (!dep || (policy.eligibleDependants.length && !policy.eligibleDependants.includes(dep.relationship))) return send(res, 400, { error: "Selected dependant is not eligible" }); }
    const claimId = id("claim"); const calc = calculateClaim(db, employee, policy, { ...body, id: claimId }, db.settings.pendingReserves); const claim = { id: claimId, claimNumber: `CLM-${new Date().getFullYear()}-${String(db.claims.length + 1).padStart(4, "0")}`, employeeId: employee.id, claimTypeId: policy.id, dependantId: body.dependantId || null, billDate: body.billDate, billNumber: String(body.billNumber || "").trim(), vendor: body.vendor || "", amount: Number(body.amount), eligibleAmount: calc.eligibleAmount, excessAmount: calc.excessAmount, notes: body.notes || "", tripReference: body.tripReference || null, ltcBlockId: body.ltcBlockId || null, status: "pending", submittedAt: new Date().toISOString(), createdAt: new Date().toISOString(), updatedAt: new Date().toISOString() };
    db.claims.unshift(claim); (body.documents || []).forEach((file) => { const allowed = ["application/pdf", "image/jpeg", "image/png"]; if (!allowed.includes(file.mimeType) || Number(file.size) > 10 * 1024 * 1024) return; const filename = `${claimId}_${crypto.randomUUID()}${path.extname(file.name).toLowerCase()}`; const filePath = path.join(UPLOADS, filename); fs.writeFileSync(filePath, Buffer.from(file.dataBase64, "base64")); db.documents.push({ id: id("doc"), claimId, originalName: file.name, mimeType: file.mimeType, size: file.size, path: filePath, createdAt: new Date().toISOString() }); });
    audit(user, "claim_submitted", claim.id, { claimNumber: claim.claimNumber }); db.users.filter((u) => u.role === "approver").forEach((approver) => db.notifications.unshift({ id: id("note"), userId: approver.id, message: `New claim ${claim.claimNumber} submitted by ${employee.name}`, claimId: claim.id, createdAt: new Date().toISOString(), read: false })); save(); publish("claim_updated", { claimId: claim.id, action: "submitted" }); return send(res, 201, { claim, calculation: calc });
  }
  if (req.method === "PATCH" && pathname.startsWith("/api/claims/") && pathname.endsWith("/status")) {
    const claimId = pathname.split("/")[3]; const claim = db.claims.find((c) => c.id === claimId); const body = await jsonBody(req); if (!claim || !canSeeClaim(user, claim)) return send(res, 404, { error: "Claim not found" }); if (!(["approver", "administrator"].includes(user.role))) return send(res, 403, { error: "Only approvers or administrators can change status" }); if (user.role === "approver" && claim.employeeId === user.employeeId) return send(res, 403, { error: "You cannot approve your own claim" }); if (!["approved", "rejected"].includes(body.status)) return send(res, 400, { error: "Invalid status" }); if (body.status === "rejected" && !String(body.reason || "").trim()) return send(res, 400, { error: "Rejection reason is required" }); const old = claim.status; claim.status = body.status; claim.rejectionReason = body.status === "rejected" ? body.reason : ""; claim.reviewedAt = new Date().toISOString(); claim.reviewedBy = user.id; claim.updatedAt = new Date().toISOString(); audit(user, `claim_${body.status}`, claim.id, { oldStatus: old, reason: claim.rejectionReason }); const employeeUser = db.users.find((u) => u.employeeId === claim.employeeId); if (employeeUser) db.notifications.unshift({ id: id("note"), userId: employeeUser.id, message: `${claim.claimNumber} was ${body.status}`, claimId: claim.id, createdAt: new Date().toISOString(), read: false }); save(); publish("claim_updated", { claimId: claim.id, action: body.status }); return send(res, 200, { claim });
  }
  if (req.method === "PATCH" && pathname.startsWith("/api/policies/")) { if (user.role !== "administrator") return send(res, 403, { error: "Administrator only" }); const policy = db.policies.find((p) => p.id === pathname.split("/").pop()); if (!policy) return send(res, 404, { error: "Policy not found" }); const body = await jsonBody(req); ["limitA", "limitB", "repeatYears", "maxChildren"].forEach((k) => { if (body[k] !== undefined) policy[k] = body[k] === "" ? null : Number(body[k]); }); if (body.period) policy.period = body.period; audit(user, "policy_updated", policy.id, body); save(); publish("policy_updated", { policyId: policy.id }); return send(res, 200, { policy }); }
  if (req.method === "GET" && pathname === "/api/export/claims.csv") { const rows = visibleClaims(user); const head = ["Claim Number", "Employee", "Claim Type", "Bill Date", "Bill Number", "Amount Claimed", "Eligible Amount", "Excess", "Status", "Submitted At"]; const lines = [head, ...rows.map((c) => [c.claimNumber, c.employeeName, c.claimTypeName, c.billDate, c.billNumber, c.amount, c.eligibleAmount, c.excessAmount, c.status, c.submittedAt])].map((r) => r.map((x) => `"${String(x ?? "").replaceAll('"', '""')}"`).join(",")); return send(res, 200, lines.join("\n"), { "Content-Type": "text/csv; charset=utf-8", "Content-Disposition": "attachment; filename=claims.csv" }); }
  return send(res, 404, { error: "Not found" });
}

const server = http.createServer(async (req, res) => { try { const pathname = parsePath(req); if (pathname.startsWith("/api/")) return await api(req, res, pathname); const requested = pathname === "/" ? "/index.html" : pathname; const file = path.join(PUBLIC, requested); if (!file.startsWith(PUBLIC) || !fs.existsSync(file)) return send(res, 404, "Not found", { "Content-Type": "text/plain" }); send(res, 200, fs.readFileSync(file), { "Content-Type": mime[path.extname(file)] || "application/octet-stream" }); } catch (e) { console.error(e); if (!res.headersSent) send(res, 500, { error: e.message }); else res.end(); } });
const port = Number(process.env.PORT || 3000); server.listen(port, () => console.log(`Reimbursement Register running at http://localhost:${port}`));
