import * as XLSX from 'xlsx';
import type {
  ColumnMapping,
  MasterEntityRecord,
  ParsedLedgerResult,
  TransactionRecord,
  ValidationIssue,
} from '../types/forensics.ts';

const STANDARD_ALIASES: Record<keyof ColumnMapping, string[]> = {
  transactionId: [
    'transaction id',
    'txn id',
    'txnid',
    'voucher no',
    'voucher id',
    'id',
    'entry id',
    'doc no',
  ],
  date: [
    'transaction date',
    'date',
    'posting date',
    'txn date',
    'voucher date',
    'payment date',
    'created at',
  ],
  vendorName: [
    'vendor name',
    'vendor',
    'party name',
    'supplier',
    'supplier name',
    'payee',
    'beneficiary',
  ],
  invoiceNumber: [
    'invoice number',
    'invoice no',
    'invoice',
    'bill no',
    'bill number',
    'inv no',
    'doc ref',
  ],
  description: [
    'description',
    'narration',
    'particulars',
    'memo',
    'remarks',
    'details',
  ],
  amount: [
    'transaction amount',
    'amount',
    'debit',
    'net amount',
    'total amount',
    'value',
    'payment amount',
  ],
  paymentReference: [
    'payment reference',
    'payment ref',
    'utr',
    'cheque no',
    'reference',
    'ref no',
    'bank ref',
  ],
  department: ['department', 'dept', 'cost center', 'cost centre', 'division'],
  approvedBy: ['approved by', 'approver', 'authorized by', 'authorizer'],
};

export function detectColumnMapping(headers: string[]): ColumnMapping {
  const lowerMap = new Map<string, string>();
  headers.forEach((h) => lowerMap.set(h.trim().toLowerCase(), h));

  const findMatch = (field: keyof ColumnMapping): string => {
    const aliases = STANDARD_ALIASES[field];
    for (const alias of aliases) {
      if (lowerMap.has(alias)) {
        return lowerMap.get(alias)!;
      }
    }
    for (const alias of aliases) {
      for (const [low, orig] of lowerMap.entries()) {
        if (low.includes(alias)) {
          return orig;
        }
      }
    }
    return '';
  };

  return {
    transactionId: findMatch('transactionId'),
    date: findMatch('date'),
    vendorName: findMatch('vendorName'),
    invoiceNumber: findMatch('invoiceNumber'),
    description: findMatch('description'),
    amount: findMatch('amount'),
    paymentReference: findMatch('paymentReference'),
    department: findMatch('department'),
    approvedBy: findMatch('approvedBy'),
  };
}

function pad2(n: number): string {
  return n < 10 ? `0${n}` : `${n}`;
}

export function parseDateValue(
  raw: unknown
): { dateIso: string; timestamp: string | null; rawStr: string } | null {
  if (raw === null || raw === undefined || raw === '') return null;

  if (typeof raw === 'number' && Number.isFinite(raw) && raw > 10000 && raw < 90000) {
    const parsed = XLSX.SSF.parse_date_code(raw);
    if (parsed && parsed.y && parsed.m && parsed.d) {
      const dateIso = `${parsed.y}-${pad2(parsed.m)}-${pad2(parsed.d)}`;
      const hasTime = parsed.H > 0 || parsed.M > 0 || parsed.S > 0;
      const timestamp = hasTime
        ? `${pad2(parsed.H)}:${pad2(parsed.M)}:${pad2(Math.floor(parsed.S))}`
        : null;
      return {
        dateIso,
        timestamp,
        rawStr: timestamp ? `${dateIso} ${timestamp}` : dateIso,
      };
    }
  }

  if (raw instanceof Date && !Number.isNaN(raw.getTime())) {
    const dateIso = `${raw.getFullYear()}-${pad2(raw.getMonth() + 1)}-${pad2(raw.getDate())}`;
    const hasTime = raw.getHours() > 0 || raw.getMinutes() > 0 || raw.getSeconds() > 0;
    const timestamp = hasTime
      ? `${pad2(raw.getHours())}:${pad2(raw.getMinutes())}:${pad2(raw.getSeconds())}`
      : null;
    return { dateIso, timestamp, rawStr: raw.toISOString() };
  }

  const str = String(raw).trim();
  if (!str) return null;

  const isoMatch = str.match(
    /^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[T\s](\d{1,2}):(\d{2})(?::(\d{2}))?)?/
  );
  if (isoMatch) {
    const y = Number(isoMatch[1]);
    const m = Number(isoMatch[2]);
    const d = Number(isoMatch[3]);
    if (m >= 1 && m <= 12 && d >= 1 && d <= 31) {
      const check = new Date(Date.UTC(y, m - 1, d));
      if (
        check.getUTCFullYear() === y &&
        check.getUTCMonth() === m - 1 &&
        check.getUTCDate() === d
      ) {
        const dateIso = `${y}-${pad2(m)}-${pad2(d)}`;
        const timestamp =
          isoMatch[4] !== undefined
            ? `${pad2(Number(isoMatch[4]))}:${pad2(Number(isoMatch[5]))}:${pad2(
                Number(isoMatch[6] ?? 0)
              )}`
            : null;
        return { dateIso, timestamp, rawStr: str };
      }
    }
    return null;
  }

  const dmyMatch = str.match(
    /^(\d{1,2})[-/](\d{1,2})[-/](\d{4})(?:\s+(\d{1,2}):(\d{2})(?::(\d{2}))?)?/
  );
  if (dmyMatch) {
    let d = Number(dmyMatch[1]);
    let m = Number(dmyMatch[2]);
    const y = Number(dmyMatch[3]);
    if (m > 12 && d <= 12) {
      const temp = d;
      d = m;
      m = temp;
    }
    if (m >= 1 && m <= 12 && d >= 1 && d <= 31) {
      const check = new Date(Date.UTC(y, m - 1, d));
      if (
        check.getUTCFullYear() === y &&
        check.getUTCMonth() === m - 1 &&
        check.getUTCDate() === d
      ) {
        const dateIso = `${y}-${pad2(m)}-${pad2(d)}`;
        const timestamp =
          dmyMatch[4] !== undefined
            ? `${pad2(Number(dmyMatch[4]))}:${pad2(Number(dmyMatch[5]))}:${pad2(
                Number(dmyMatch[6] ?? 0)
              )}`
            : null;
        return { dateIso, timestamp, rawStr: str };
      }
    }
    return null;
  }

  const fallback = new Date(str);
  if (!Number.isNaN(fallback.getTime())) {
    const y = fallback.getFullYear();
    const m = fallback.getMonth() + 1;
    const d = fallback.getDate();
    if (y >= 1990 && y <= 2100) {
      const dateIso = `${y}-${pad2(m)}-${pad2(d)}`;
      const hasTime = /\d{1,2}:\d{2}/.test(str);
      const timestamp = hasTime
        ? `${pad2(fallback.getHours())}:${pad2(fallback.getMinutes())}:${pad2(
            fallback.getSeconds()
          )}`
        : null;
      return { dateIso, timestamp, rawStr: str };
    }
  }

  return null;
}

export function parseAmountValue(raw: unknown): number | null {
  if (typeof raw === 'number') {
    return Number.isFinite(raw) ? raw : null;
  }
  if (raw === null || raw === undefined) return null;
  let s = String(raw).trim();
  if (!s) return null;
  let negative = false;
  if (s.startsWith('(') && s.endsWith(')')) {
    negative = true;
    s = s.slice(1, -1);
  }
  s = s.replace(/[₹$€£,\s]/g, '');
  if (!/^[-+]?\d+(\.\d+)?$/.test(s)) {
    return null;
  }
  const num = Number(s);
  if (!Number.isFinite(num)) return null;
  return negative ? -num : num;
}

export function validateAndTransformRows(
  fileName: string,
  sheetName: string,
  sheetNames: string[],
  headers: string[],
  rawRows: Record<string, unknown>[],
  mapping: ColumnMapping
): ParsedLedgerResult {
  const validationIssues: ValidationIssue[] = [];
  const validTransactions: TransactionRecord[] = [];
  const creditReversals: TransactionRecord[] = [];
  const seenTxnIds = new Set<string>();

  rawRows.forEach((row, idx) => {
    const rowNum = idx + 2;

    const rawTxnId = mapping.transactionId ? String(row[mapping.transactionId] ?? '').trim() : '';
    const rawDateVal = mapping.date ? row[mapping.date] : '';
    const rawVendor = mapping.vendorName ? String(row[mapping.vendorName] ?? '').trim() : '';
    const rawInvoice = mapping.invoiceNumber ? String(row[mapping.invoiceNumber] ?? '').trim() : '';
    const rawDesc = mapping.description ? String(row[mapping.description] ?? '').trim() : '';
    const rawAmountVal = mapping.amount ? row[mapping.amount] : '';
    const rawPayRef = mapping.paymentReference
      ? String(row[mapping.paymentReference] ?? '').trim()
      : '';
    const rawDept = mapping.department ? String(row[mapping.department] ?? '').trim() : '';
    const rawApprover = mapping.approvedBy ? String(row[mapping.approvedBy] ?? '').trim() : '';

    let rowHasFatal = false;

    const txnId = rawTxnId || `ROW-${rowNum}`;
    if (!rawTxnId) {
      validationIssues.push({
        rowIndex: rowNum,
        severity: 'warning',
        field: 'Transaction ID',
        rawValue: '',
        message: `Missing Transaction ID; auto-assigned ${txnId}.`,
      });
    } else if (seenTxnIds.has(txnId)) {
      validationIssues.push({
        rowIndex: rowNum,
        severity: 'warning',
        field: 'Transaction ID',
        rawValue: txnId,
        message: `Duplicate Transaction ID "${txnId}" detected in ledger.`,
      });
    }
    seenTxnIds.add(txnId);

    const parsedDate = parseDateValue(rawDateVal);
    if (!parsedDate) {
      validationIssues.push({
        rowIndex: rowNum,
        severity: 'error',
        field: 'Transaction Date',
        rawValue: String(rawDateVal ?? ''),
        message: `Invalid or missing date "${String(rawDateVal ?? '')}". Row excluded from analysis.`,
      });
      rowHasFatal = true;
    }

    if (!rawVendor) {
      validationIssues.push({
        rowIndex: rowNum,
        severity: 'error',
        field: 'Vendor Name',
        rawValue: '',
        message: 'Missing vendor/payee name. Row excluded from analysis.',
      });
      rowHasFatal = true;
    }

    const parsedAmount = parseAmountValue(rawAmountVal);
    if (parsedAmount === null) {
      validationIssues.push({
        rowIndex: rowNum,
        severity: 'error',
        field: 'Transaction Amount',
        rawValue: String(rawAmountVal ?? ''),
        message: `Invalid non-numeric amount "${String(rawAmountVal ?? '')}". Row excluded from analysis.`,
      });
      rowHasFatal = true;
    } else if (parsedAmount === 0) {
      validationIssues.push({
        rowIndex: rowNum,
        severity: 'warning',
        field: 'Transaction Amount',
        rawValue: String(rawAmountVal ?? ''),
        message: 'Zero-value entry excluded from disbursement & Benford analysis.',
      });
      rowHasFatal = true;
    } else if (parsedAmount < 0) {
      validationIssues.push({
        rowIndex: rowNum,
        severity: 'warning',
        field: 'Transaction Amount',
        rawValue: String(rawAmountVal ?? ''),
        message: `Credit / reversal entry (${parsedAmount}) routed to Period-End Reversal Pairing detector.`,
      });
    }

    if (!rawInvoice) {
      validationIssues.push({
        rowIndex: rowNum,
        severity: 'warning',
        field: 'Invoice Number',
        rawValue: '',
        message: 'Missing invoice number; duplicate-invoice matching skipped for this row.',
      });
    }

    if (!rowHasFatal && parsedDate && parsedAmount !== null && parsedAmount !== 0) {
      const extraFields: Record<string, string> = {};
      headers.forEach((h) => {
        if (
          h !== mapping.transactionId &&
          h !== mapping.date &&
          h !== mapping.vendorName &&
          h !== mapping.invoiceNumber &&
          h !== mapping.description &&
          h !== mapping.amount &&
          h !== mapping.paymentReference
        ) {
          const val = row[h];
          if (val !== undefined && val !== null && String(val).trim() !== '') {
            extraFields[h] = String(val).trim();
          }
        }
      });

      const record: TransactionRecord = {
        rowIndex: rowNum,
        transactionId: txnId,
        dateIso: parsedDate.dateIso,
        timestamp: parsedDate.timestamp,
        rawDate: parsedDate.rawStr,
        vendorName: rawVendor,
        normalizedVendor: rawVendor.toLowerCase().replace(/\s+/g, ' '),
        invoiceNumber: rawInvoice,
        normalizedInvoice: rawInvoice.toUpperCase().replace(/\s+/g, ''),
        description: rawDesc || '—',
        amount: parsedAmount,
        paymentReference: rawPayRef || '—',
        department: rawDept || undefined,
        approvedBy: rawApprover || undefined,
        extraFields,
      };

      if (parsedAmount < 0) {
        creditReversals.push(record);
      } else {
        validTransactions.push(record);
      }
    }
  });

  return {
    fileName,
    sheetName,
    sheetNames,
    totalRawRows: rawRows.length,
    validTransactions,
    creditReversals,
    validationIssues,
    headers,
    columnMapping: mapping,
    rawPreviewRows: rawRows.slice(0, 100),
  };
}

export function readWorkbookInfo(
  buffer: ArrayBuffer | Uint8Array
): { workbook: XLSX.WorkBook; sheetNames: string[] } {
  const workbook = XLSX.read(buffer, { type: 'array', cellDates: false });
  if (workbook.SheetNames.length === 0) {
    throw new Error('The uploaded file contains no worksheets.');
  }
  return { workbook, sheetNames: workbook.SheetNames };
}

export function extractSheetRows(
  workbook: XLSX.WorkBook,
  sheetName: string
): { headers: string[]; rows: Record<string, unknown>[]; suggestedMapping: ColumnMapping } {
  const sheet = workbook.Sheets[sheetName];
  if (!sheet) {
    throw new Error(`Worksheet "${sheetName}" not found.`);
  }
  const rows = XLSX.utils.sheet_to_json<Record<string, unknown>>(sheet, {
    defval: '',
    raw: true,
  });
  if (rows.length === 0) {
    throw new Error(`Worksheet "${sheetName}" has no data rows.`);
  }
  const headers = Object.keys(rows[0]).filter((h) => h && !h.startsWith('__EMPTY'));
  const suggestedMapping = detectColumnMapping(headers);
  return { headers, rows, suggestedMapping };
}

export function parseMasterSheetRows(rows: Record<string, unknown>[]): MasterEntityRecord[] {
  const records: MasterEntityRecord[] = [];
  if (rows.length === 0) return records;
  const headers = Object.keys(rows[0]);

  const findHeader = (candidates: string[]): string | undefined => {
    for (const c of candidates) {
      const exact = headers.find((h) => h.trim().toLowerCase() === c);
      if (exact) return exact;
    }
    for (const c of candidates) {
      const partial = headers.find((h) => h.trim().toLowerCase().includes(c));
      if (partial) return partial;
    }
    return undefined;
  };

  const nameH = findHeader(['name', 'vendor name', 'entity name', 'party name', 'employee name']);
  const typeH = findHeader(['entity type', 'type', 'category', 'role']);
  const taxH = findHeader(['gstin', 'pan', 'tax id', 'tin']);
  const bankH = findHeader(['bank account', 'account no', 'bank', 'iban']);
  const phoneH = findHeader(['phone', 'mobile', 'contact']);
  const addrH = findHeader(['address', 'location', 'registered address']);

  if (!nameH) return records;

  rows.forEach((r) => {
    const name = String(r[nameH] ?? '').trim();
    if (!name) return;
    const rawType = typeH ? String(r[typeH] ?? '').toLowerCase() : 'vendor';
    const entityType: 'Vendor' | 'Employee' = rawType.includes('emp') ? 'Employee' : 'Vendor';
    records.push({
      entityType,
      name,
      taxId: taxH ? String(r[taxH] ?? '').trim() || undefined : undefined,
      bankAccount: bankH ? String(r[bankH] ?? '').trim() || undefined : undefined,
      phone: phoneH ? String(r[phoneH] ?? '').trim() || undefined : undefined,
      address: addrH ? String(r[addrH] ?? '').trim() || undefined : undefined,
    });
  });

  return records;
}
