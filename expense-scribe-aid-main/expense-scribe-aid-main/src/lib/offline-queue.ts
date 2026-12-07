// Offline queue for receipts captured without a network connection.
// Stored in IndexedDB so captures survive reloads and app restarts.

export type QueuedExpense = {
  id: string;
  userId: string;
  tripId: string;
  vendor: string;
  expense_date: string;
  amount: number;
  currency: string;
  category: string;
  bill_number: string | null;
  payment_method: string | null;
  city: string | null;
  country: string | null;
  address: string | null;
  latitude: number | null;
  longitude: number | null;
  captured_via: "camera" | "upload";
  raw_text: string;
  needsScan: boolean;
  fileName: string;
  fileType: string;
  blob: Blob;
  createdAt: number;
};

const DB_NAME = "triprecon-offline";
const STORE = "pending-expenses";

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === "undefined") {
      reject(new Error("Offline storage is not available in this browser"));
      return;
    }
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE)) {
        db.createObjectStore(STORE, { keyPath: "id" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error ?? new Error("Could not open offline storage"));
  });
}

function tx<T>(mode: IDBTransactionMode, run: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return openDb().then(
    (db) =>
      new Promise<T>((resolve, reject) => {
        const t = db.transaction(STORE, mode);
        const req = run(t.objectStore(STORE));
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => reject(req.error ?? new Error("Offline storage error"));
        t.oncomplete = () => db.close();
      }),
  );
}

export async function queueExpense(entry: QueuedExpense): Promise<void> {
  await tx("readwrite", (s) => s.put(entry) as IDBRequest<IDBValidKey>);
  notify();
}

export async function listQueued(): Promise<QueuedExpense[]> {
  const all = await tx<QueuedExpense[]>("readonly", (s) => s.getAll() as IDBRequest<QueuedExpense[]>);
  return all.sort((a, b) => a.createdAt - b.createdAt);
}

export async function removeQueued(id: string): Promise<void> {
  await tx("readwrite", (s) => s.delete(id) as unknown as IDBRequest<undefined>);
  notify();
}

export async function countQueued(tripId?: string): Promise<number> {
  const all = await listQueued();
  return tripId ? all.filter((e) => e.tripId === tripId).length : all.length;
}

const EVENT = "triprecon:offline-queue";

function notify() {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(EVENT));
}

export function onQueueChange(handler: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  window.addEventListener(EVENT, handler);
  return () => window.removeEventListener(EVENT, handler);
}
