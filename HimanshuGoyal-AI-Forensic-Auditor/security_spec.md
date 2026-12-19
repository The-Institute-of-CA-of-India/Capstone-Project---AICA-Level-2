# Firestore Security Specification (Veritas Forensics)

## 1. Data Invariants
1. Every engagement belongs strictly to a single authenticated and email-verified user (`ownerId == request.auth.uid`).
2. Subcollections (`ledgerChunks`, `dispositions`, `tasks`, `evidenceChecks`) cannot exist without a valid parent `engagements/{engagementId}` owned by `request.auth.uid` (Master Gate via `get()`), AND carry `ownerId == request.auth.uid`.
3. All document IDs (`engagementId`, `chunkId`, `dispositionId`, `taskId`, `checkId`) must match `^[a-zA-Z0-9_\-]+$` and be `<= 128` chars.
4. `ownerId` and `createdAt` are immutable after creation; timestamps must equal `request.time`.
5. No shadow/ghost fields allowed on create (`keys().hasAll(...) && keys().hasOnly(...)`) or update (`affectedKeys().hasOnly(...)`).
6. No blanket `isSignedIn()` reads or list queries; every `get` and `list` evaluates ownership (`resource.data.ownerId == request.auth.uid`).

## 2. Adversarial "Dirty Dozen" Payloads (All Must Return PERMISSION_DENIED)
1. Unauthenticated read/write on `/engagements/eng_1`.
2. Signed-in user with `email_verified: false` creating `/engagements/eng_1`.
3. Identity spoofing: User A creating `/engagements/eng_2` with `ownerId: "user_B"`.
4. Shadow field injection: Creating `/engagements/eng_1` with an extra `"isAdmin": true` key.
5. Resource poisoning: Document ID longer than 128 chars or containing invalid symbols (`../`).
6. Oversized string: `clientEntity` exceeding 180 chars or `remark` exceeding 1000 chars.
7. Timestamp spoofing: Setting `createdAt` to a client-forged past timestamp (`!= request.time`).
8. Owner transfer on update: User A updating `ownerId` to `"user_B"`.
9. Cross-tenant list scraping: User B listing `/engagements` without `where('ownerId', '==', uid)` or reading User A's docs.
10. Orphaned subcollection write: Creating `/engagements/nonexistent/tasks/t1`.
11. Cross-tenant subcollection hijack: User B writing to `/engagements/user_A_eng/dispositions/d1`.
12. Unbounded array injection: Passing > 250 items in `ledgerChunks.rows` or > 25 items in `evidenceChecks.discrepancies`.
