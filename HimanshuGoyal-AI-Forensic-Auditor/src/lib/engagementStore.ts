import {
  collection,
  deleteDoc,
  doc,
  getDoc,
  getDocs,
  limit,
  query,
  serverTimestamp,
  setDoc,
  updateDoc,
  where,
  writeBatch,
  type DocumentReference,
} from 'firebase/firestore';
import {
  OperationType,
  db,
  handleFirestoreError,
} from './firebase';
import type {
  AIChatMessage,
  AIInvestigationReport,
  AuditTaskItem,
  EngagementSummaryDoc,
  FindingDisposition,
  ForensicAnalysisResult,
  ForensicSettings,
  InvoiceEvidenceCheck,
  MasterEntityRecord,
  TransactionRecord,
} from '../types/forensics';

function sanitizeDocId(raw: string): string {
  const cleaned = raw.replace(/[^a-zA-Z0-9_-]/g, '_').slice(0, 120);
  return cleaned || `doc_${Date.now()}`;
}

function clampStr(val: string | undefined, max: number, fallback = ''): string {
  const s = (val ?? fallback).trim();
  return s.length > max ? s.slice(0, max) : s;
}

type BatchOp =
  | { type: 'set'; ref: DocumentReference; data: Record<string, unknown> }
  | { type: 'delete'; ref: DocumentReference };

async function commitBatchedOps(ops: BatchOp[]): Promise<void> {
  const BATCH_LIMIT = 400;
  for (let i = 0; i < ops.length; i += BATCH_LIMIT) {
    const slice = ops.slice(i, i + BATCH_LIMIT);
    const batch = writeBatch(db);
    slice.forEach((op) => {
      if (op.type === 'set') {
        batch.set(op.ref, op.data);
      } else {
        batch.delete(op.ref);
      }
    });
    await batch.commit();
  }
}

function serializeTransactionRow(t: TransactionRecord): Record<string, unknown> {
  return {
    rowIndex: t.rowIndex,
    transactionId: t.transactionId,
    dateIso: t.dateIso,
    timestamp: t.timestamp ?? null,
    rawDate: t.rawDate,
    vendorName: t.vendorName,
    normalizedVendor: t.normalizedVendor,
    invoiceNumber: t.invoiceNumber,
    normalizedInvoice: t.normalizedInvoice,
    description: t.description,
    amount: t.amount,
    paymentReference: t.paymentReference,
    department: t.department ?? '',
    approvedBy: t.approvedBy ?? '',
  };
}

function deserializeTransactionRow(r: Record<string, unknown>): TransactionRecord {
  return {
    rowIndex: Number(r.rowIndex ?? 0),
    transactionId: String(r.transactionId ?? ''),
    dateIso: String(r.dateIso ?? ''),
    timestamp: r.timestamp ? String(r.timestamp) : null,
    rawDate: String(r.rawDate ?? ''),
    vendorName: String(r.vendorName ?? ''),
    normalizedVendor: String(r.normalizedVendor ?? ''),
    invoiceNumber: String(r.invoiceNumber ?? ''),
    normalizedInvoice: String(r.normalizedInvoice ?? ''),
    description: String(r.description ?? ''),
    amount: Number(r.amount ?? 0),
    paymentReference: String(r.paymentReference ?? ''),
    department: r.department ? String(r.department) : undefined,
    approvedBy: r.approvedBy ? String(r.approvedBy) : undefined,
    extraFields: {},
  };
}

function serializeMasterRow(m: MasterEntityRecord): Record<string, unknown> {
  return {
    entityType: m.entityType === 'Employee' ? 'Employee' : 'Vendor',
    name: clampStr(m.name, 200, 'Entity'),
    taxId: clampStr(m.taxId, 80),
    bankAccount: clampStr(m.bankAccount, 120),
    phone: clampStr(m.phone, 80),
    address: clampStr(m.address, 300),
  };
}

function deserializeMasterRow(r: Record<string, unknown>): MasterEntityRecord {
  return {
    entityType: r.entityType === 'Employee' ? 'Employee' : 'Vendor',
    name: String(r.name ?? ''),
    taxId: r.taxId ? String(r.taxId) : undefined,
    bankAccount: r.bankAccount ? String(r.bankAccount) : undefined,
    phone: r.phone ? String(r.phone) : undefined,
    address: r.address ? String(r.address) : undefined,
  };
}

async function buildChunkSyncOps(params: {
  uid: string;
  engagementId: string;
  subcollection: 'ledgerChunks' | 'reversalChunks' | 'masterChunks';
  serializedRows: Record<string, unknown>[];
  queryLimit: number;
}): Promise<BatchOp[]> {
  const { uid, engagementId, subcollection, serializedRows, queryLimit } = params;
  const chunkSize = 250;
  const chunkCount = Math.ceil(serializedRows.length / chunkSize);

  const existingSnap = await getDocs(
    query(
      collection(db, `engagements/${engagementId}/${subcollection}`),
      where('ownerId', '==', uid),
      limit(queryLimit)
    )
  );

  const ops: BatchOp[] = [];
  for (let c = 0; c < chunkCount; c++) {
    const slice = serializedRows.slice(c * chunkSize, (c + 1) * chunkSize);
    const chunkRef = doc(db, `engagements/${engagementId}/${subcollection}`, `chunk_${c}`);
    ops.push({
      type: 'set',
      ref: chunkRef,
      data: {
        ownerId: uid,
        chunkIndex: c,
        rows: slice,
        updatedAt: serverTimestamp(),
      },
    });
  }

  existingSnap.docs.forEach((d) => {
    const idx = Number(d.data().chunkIndex ?? -1);
    if (idx >= chunkCount) {
      ops.push({ type: 'delete', ref: d.ref });
    }
  });

  return ops;
}

export async function listUserEngagements(uid: string): Promise<EngagementSummaryDoc[]> {
  const path = 'engagements';
  try {
    const q = query(
      collection(db, path),
      where('ownerId', '==', uid),
      limit(30)
    );
    const snap = await getDocs(q);
    return snap.docs.map((d) => {
      const data = d.data();
      return {
        id: d.id,
        ownerId: String(data.ownerId ?? uid),
        clientEntity: String(data.clientEntity ?? 'Untitled Client'),
        engagementRef: String(data.engagementRef ?? d.id),
        datasetName: String(data.datasetName ?? 'Ledger'),
        firmName: String(data.firmName ?? ''),
        auditorName: String(data.auditorName ?? ''),
        currencyCode: data.currencyCode ?? 'INR',
        totalTransactions: Number(data.totalTransactions ?? 0),
        totalValue: Number(data.totalValue ?? 0),
        suspiciousTransactionCount: Number(data.suspiciousTransactionCount ?? 0),
        suspiciousValue: Number(data.suspiciousValue ?? 0),
        settings: data.settings as ForensicSettings,
        hasAiReport: Boolean(data.hasAiReport),
        aiReport: data.aiReport as AIInvestigationReport | undefined,
        updatedAt: data.updatedAt?.toDate?.()?.toISOString?.() ?? undefined,
      };
    });
  } catch (err) {
    handleFirestoreError(err, OperationType.LIST, path);
  }
}

export async function saveEngagementWorkspace(params: {
  uid: string;
  engagementId?: string;
  settings: ForensicSettings;
  analysis: ForensicAnalysisResult;
  transactions: TransactionRecord[];
  creditReversals?: TransactionRecord[];
  masterRecords?: MasterEntityRecord[];
  aiReport: AIInvestigationReport | null;
}): Promise<string> {
  const {
    uid,
    settings,
    analysis,
    transactions,
    creditReversals = [],
    masterRecords = [],
    aiReport,
  } = params;
  const engId = sanitizeDocId(
    params.engagementId || `eng_${settings.engagementRef}_${Date.now()}`
  );
  const path = `engagements/${engId}`;

  try {
    const ref = doc(db, 'engagements', engId);
    const existingSnap = await getDoc(ref);

    const payloadBase: Record<string, unknown> = {
      ownerId: uid,
      clientEntity: clampStr(settings.clientEntity, 180, 'Client Entity'),
      engagementRef: clampStr(settings.engagementRef, 80, 'FA-REF'),
      datasetName: clampStr(analysis.datasetName, 200, 'Ledger.csv'),
      firmName: clampStr(settings.firmName, 180, 'Audit Firm'),
      auditorName: clampStr(settings.auditorName, 140, 'Auditor'),
      currencyCode: settings.currencyCode,
      totalTransactions: Math.min(50000, Math.max(0, Math.round(analysis.totalTransactions))),
      totalValue: Math.max(0, Number(analysis.totalValue) || 0),
      suspiciousTransactionCount: Math.max(
        0,
        Math.round(analysis.suspiciousTransactionCount)
      ),
      suspiciousValue: Math.max(0, Number(analysis.suspiciousValue) || 0),
      settings: { ...settings },
      hasAiReport: Boolean(aiReport),
      updatedAt: serverTimestamp(),
    };

    if (aiReport) {
      payloadBase.aiReport = aiReport;
    }

    if (existingSnap.exists()) {
      await updateDoc(ref, payloadBase);
    } else {
      await setDoc(ref, {
        ...payloadBase,
        createdAt: serverTimestamp(),
      });
    }

    const [ledgerOps, reversalOps, masterOps] = await Promise.all([
      buildChunkSyncOps({
        uid,
        engagementId: engId,
        subcollection: 'ledgerChunks',
        serializedRows: transactions.map(serializeTransactionRow),
        queryLimit: 205,
      }),
      buildChunkSyncOps({
        uid,
        engagementId: engId,
        subcollection: 'reversalChunks',
        serializedRows: creditReversals.map(serializeTransactionRow),
        queryLimit: 100,
      }),
      buildChunkSyncOps({
        uid,
        engagementId: engId,
        subcollection: 'masterChunks',
        serializedRows: masterRecords.map(serializeMasterRow),
        queryLimit: 100,
      }),
    ]);

    await commitBatchedOps([...ledgerOps, ...reversalOps, ...masterOps]);
    return engId;
  } catch (err) {
    handleFirestoreError(err, OperationType.WRITE, path);
  }
}

export async function loadEngagementWorkspace(
  uid: string,
  engagementId: string
): Promise<{
  summary: EngagementSummaryDoc;
  transactions: TransactionRecord[];
  creditReversals: TransactionRecord[];
  masterRecords: MasterEntityRecord[];
  dispositions: Record<string, FindingDisposition>;
  tasks: AuditTaskItem[];
  evidenceChecks: InvoiceEvidenceCheck[];
  chatHistory: AIChatMessage[];
}> {
  const path = `engagements/${engagementId}`;
  try {
    const engSnap = await getDoc(doc(db, 'engagements', engagementId));
    if (!engSnap.exists()) {
      throw new Error('Engagement workspace not found.');
    }
    const data = engSnap.data();
    const summary: EngagementSummaryDoc = {
      id: engSnap.id,
      ownerId: String(data.ownerId),
      clientEntity: String(data.clientEntity),
      engagementRef: String(data.engagementRef),
      datasetName: String(data.datasetName),
      firmName: String(data.firmName),
      auditorName: String(data.auditorName),
      currencyCode: data.currencyCode ?? 'INR',
      totalTransactions: Number(data.totalTransactions ?? 0),
      totalValue: Number(data.totalValue ?? 0),
      suspiciousTransactionCount: Number(data.suspiciousTransactionCount ?? 0),
      suspiciousValue: Number(data.suspiciousValue ?? 0),
      settings: data.settings as ForensicSettings,
      hasAiReport: Boolean(data.hasAiReport),
      aiReport: data.aiReport as AIInvestigationReport | undefined,
    };

    const [
      chunksSnap,
      reversalChunksSnap,
      masterChunksSnap,
      dispSnap,
      tasksSnap,
      evidenceSnap,
      chatSnap,
    ] = await Promise.all([
      getDocs(
        query(
          collection(db, `engagements/${engagementId}/ledgerChunks`),
          where('ownerId', '==', uid),
          limit(205)
        )
      ),
      getDocs(
        query(
          collection(db, `engagements/${engagementId}/reversalChunks`),
          where('ownerId', '==', uid),
          limit(100)
        )
      ),
      getDocs(
        query(
          collection(db, `engagements/${engagementId}/masterChunks`),
          where('ownerId', '==', uid),
          limit(100)
        )
      ),
      getDocs(
        query(
          collection(db, `engagements/${engagementId}/dispositions`),
          where('ownerId', '==', uid),
          limit(500)
        )
      ),
      getDocs(
        query(
          collection(db, `engagements/${engagementId}/tasks`),
          where('ownerId', '==', uid),
          limit(200)
        )
      ),
      getDocs(
        query(
          collection(db, `engagements/${engagementId}/evidenceChecks`),
          where('ownerId', '==', uid),
          limit(200)
        )
      ),
      getDocs(
        query(
          collection(db, `engagements/${engagementId}/chatMessages`),
          where('ownerId', '==', uid),
          limit(200)
        )
      ),
    ]);

    const flattenChunkSnap = (
      snap: typeof chunksSnap
    ): Record<string, unknown>[] => {
      const sorted = snap.docs
        .map((d) => d.data())
        .sort((a, b) => Number(a.chunkIndex ?? 0) - Number(b.chunkIndex ?? 0));
      const rows: Record<string, unknown>[] = [];
      sorted.forEach((c) => {
        if (Array.isArray(c.rows)) {
          c.rows.forEach((r) => {
            if (r && typeof r === 'object') {
              rows.push(r as Record<string, unknown>);
            }
          });
        }
      });
      return rows;
    };

    const transactions = flattenChunkSnap(chunksSnap).map(deserializeTransactionRow);
    const creditReversals = flattenChunkSnap(reversalChunksSnap).map(
      deserializeTransactionRow
    );
    const masterRecords = flattenChunkSnap(masterChunksSnap).map(deserializeMasterRow);

    const dispositions: Record<string, FindingDisposition> = {};
    dispSnap.docs.forEach((d) => {
      const x = d.data();
      const fid = String(x.findingId ?? d.id);
      dispositions[fid] = {
        findingId: fid,
        transactionId: String(x.transactionId ?? ''),
        status: x.status ?? 'Open',
        remark: String(x.remark ?? ''),
        evidenceRef: String(x.evidenceRef ?? ''),
        updatedByName: String(x.updatedByName ?? ''),
        updatedAt: x.updatedAt?.toDate?.()?.toISOString?.() ?? new Date().toISOString(),
      };
    });

    const tasks: AuditTaskItem[] = tasksSnap.docs.map((d) => {
      const x = d.data();
      return {
        id: d.id,
        title: String(x.title ?? ''),
        txnId: String(x.txnId ?? ''),
        status: x.status ?? 'pending',
      };
    });

    const evidenceChecks: InvoiceEvidenceCheck[] = evidenceSnap.docs
      .map((d) => {
        const x = d.data();
        return {
          id: d.id,
          transactionId: String(x.transactionId ?? ''),
          fileName: String(x.fileName ?? ''),
          verdict: x.verdict ?? 'Inconclusive',
          summary: String(x.summary ?? ''),
          extractedVendor: String(x.extractedVendor ?? ''),
          extractedInvoiceNo: String(x.extractedInvoiceNo ?? ''),
          extractedAmount: String(x.extractedAmount ?? ''),
          extractedDate: String(x.extractedDate ?? ''),
          discrepancies: Array.isArray(x.discrepancies) ? x.discrepancies.map(String) : [],
          createdAt: x.createdAt?.toDate?.()?.toISOString?.() ?? new Date().toISOString(),
        };
      })
      .sort((a, b) => b.createdAt.localeCompare(a.createdAt));

    const chatHistory: AIChatMessage[] = chatSnap.docs
      .map((d) => {
        const x = d.data();
        return {
          id: d.id,
          role: (x.role === 'user' ? 'user' : 'assistant') as AIChatMessage['role'],
          content: String(x.content ?? ''),
          timestamp: x.createdAt?.toDate?.()?.toISOString?.() ?? new Date(0).toISOString(),
        };
      })
      .sort((a, b) => a.timestamp.localeCompare(b.timestamp) || (a.id ?? '').localeCompare(b.id ?? ''));

    return {
      summary,
      transactions,
      creditReversals,
      masterRecords,
      dispositions,
      tasks,
      evidenceChecks,
      chatHistory,
    };
  } catch (err) {
    handleFirestoreError(err, OperationType.GET, path);
  }
}

export async function saveDispositionToFirestore(
  uid: string,
  engagementId: string,
  disposition: FindingDisposition
): Promise<void> {
  const dispId = sanitizeDocId(disposition.findingId);
  const path = `engagements/${engagementId}/dispositions/${dispId}`;
  try {
    const ref = doc(db, `engagements/${engagementId}/dispositions`, dispId);
    const snap = await getDoc(ref);
    if (snap.exists()) {
      await updateDoc(ref, {
        status: disposition.status,
        remark: clampStr(disposition.remark, 1000),
        evidenceRef: clampStr(disposition.evidenceRef, 200),
        updatedByName: clampStr(disposition.updatedByName, 140, 'Auditor'),
        updatedAt: serverTimestamp(),
      });
    } else {
      await setDoc(ref, {
        ownerId: uid,
        findingId: clampStr(disposition.findingId, 128),
        transactionId: clampStr(disposition.transactionId, 80),
        status: disposition.status,
        remark: clampStr(disposition.remark, 1000),
        evidenceRef: clampStr(disposition.evidenceRef, 200),
        updatedByName: clampStr(disposition.updatedByName, 140, 'Auditor'),
        createdAt: serverTimestamp(),
        updatedAt: serverTimestamp(),
      });
    }
  } catch (err) {
    handleFirestoreError(err, OperationType.WRITE, path);
  }
}

export async function upsertAuditTaskToFirestore(
  uid: string,
  engagementId: string,
  task: AuditTaskItem
): Promise<void> {
  const tid = sanitizeDocId(task.id);
  const path = `engagements/${engagementId}/tasks/${tid}`;
  try {
    const ref = doc(db, `engagements/${engagementId}/tasks`, tid);
    const snap = await getDoc(ref);
    if (snap.exists()) {
      await updateDoc(ref, {
        title: clampStr(task.title, 300, 'Audit Check'),
        txnId: clampStr(task.txnId, 80),
        status: task.status,
        updatedAt: serverTimestamp(),
      });
    } else {
      await setDoc(ref, {
        ownerId: uid,
        title: clampStr(task.title, 300, 'Audit Check'),
        txnId: clampStr(task.txnId, 80),
        status: task.status,
        createdAt: serverTimestamp(),
        updatedAt: serverTimestamp(),
      });
    }
  } catch (err) {
    handleFirestoreError(err, OperationType.WRITE, path);
  }
}

export async function deleteAuditTaskFromFirestore(
  engagementId: string,
  taskId: string
): Promise<void> {
  const tid = sanitizeDocId(taskId);
  const path = `engagements/${engagementId}/tasks/${tid}`;
  try {
    await deleteDoc(doc(db, `engagements/${engagementId}/tasks`, tid));
  } catch (err) {
    handleFirestoreError(err, OperationType.DELETE, path);
  }
}

export async function saveEvidenceCheckToFirestore(
  uid: string,
  engagementId: string,
  check: InvoiceEvidenceCheck
): Promise<void> {
  const cid = sanitizeDocId(check.id);
  const path = `engagements/${engagementId}/evidenceChecks/${cid}`;
  try {
    await setDoc(doc(db, `engagements/${engagementId}/evidenceChecks`, cid), {
      ownerId: uid,
      transactionId: clampStr(check.transactionId, 80),
      fileName: clampStr(check.fileName, 200, 'document'),
      verdict: check.verdict,
      summary: clampStr(check.summary, 3000, 'No summary'),
      extractedVendor: clampStr(check.extractedVendor, 200),
      extractedInvoiceNo: clampStr(check.extractedInvoiceNo, 120),
      extractedAmount: clampStr(check.extractedAmount, 80),
      extractedDate: clampStr(check.extractedDate, 80),
      discrepancies: check.discrepancies.slice(0, 25).map((d) => clampStr(d, 250)),
      createdAt: serverTimestamp(),
    });
  } catch (err) {
    handleFirestoreError(err, OperationType.CREATE, path);
  }
}

export async function saveChatMessageToFirestore(
  uid: string,
  engagementId: string,
  msg: AIChatMessage
): Promise<void> {
  const mid = sanitizeDocId(msg.id || `msg_${Date.now()}_${msg.role}`);
  const path = `engagements/${engagementId}/chatMessages/${mid}`;
  try {
    const content = clampStr(msg.content, 8000, ' ');
    if (!content) return;
    await setDoc(doc(db, `engagements/${engagementId}/chatMessages`, mid), {
      ownerId: uid,
      role: msg.role === 'user' ? 'user' : 'assistant',
      content,
      createdAt: serverTimestamp(),
    });
  } catch (err) {
    handleFirestoreError(err, OperationType.CREATE, path);
  }
}

export async function clearChatMessagesInFirestore(
  uid: string,
  engagementId: string
): Promise<void> {
  const path = `engagements/${engagementId}/chatMessages`;
  try {
    const snap = await getDocs(
      query(
        collection(db, path),
        where('ownerId', '==', uid),
        limit(200)
      )
    );
    if (!snap.empty) {
      const ops: BatchOp[] = snap.docs.map((d) => ({ type: 'delete', ref: d.ref }));
      await commitBatchedOps(ops);
    }
  } catch (err) {
    handleFirestoreError(err, OperationType.DELETE, path);
  }
}

export async function deleteEngagementWorkspace(
  uid: string,
  engagementId: string
): Promise<void> {
  const path = `engagements/${engagementId}`;
  try {
    const subcols = [
      'ledgerChunks',
      'reversalChunks',
      'masterChunks',
      'dispositions',
      'tasks',
      'evidenceChecks',
      'chatMessages',
    ];
    for (const sub of subcols) {
      const snap = await getDocs(
        query(
          collection(db, `engagements/${engagementId}/${sub}`),
          where('ownerId', '==', uid),
          limit(500)
        )
      );
      if (!snap.empty) {
        const ops: BatchOp[] = snap.docs.map((d) => ({ type: 'delete', ref: d.ref }));
        await commitBatchedOps(ops);
      }
    }
    await deleteDoc(doc(db, 'engagements', engagementId));
  } catch (err) {
    handleFirestoreError(err, OperationType.DELETE, path);
  }
}
