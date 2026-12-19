import 'dotenv/config';
import express from 'express';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { GoogleGenAI, Type } from '@google/genai';
import { createServer as createViteServer } from 'vite';
import { formatCurrency, runDeterministicForensics } from './src/lib/forensicsEngine.ts';
import type {
  AIInvestigationReport,
  FindingDisposition,
  ForensicAnalysisResult,
  ForensicSettings,
  InvoiceEvidenceCheck,
  MasterEntityRecord,
  TransactionRecord,
} from './src/types/forensics.ts';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PORT = 3000;

const ALLOWED_EVIDENCE_MIMES = new Set([
  'image/png',
  'image/jpeg',
  'image/webp',
  'application/pdf',
]);

function getGeminiClient(): GoogleGenAI {
  const apiKey = process.env.GEMINI_API_KEY;
  if (!apiKey || apiKey === 'MY_GEMINI_API_KEY' || apiKey.trim() === '') {
    throw new Error(
      'GEMINI_API_KEY is not configured. Please verify your API key in the Settings > Secrets panel.'
    );
  }
  return new GoogleGenAI({
    apiKey,
    httpOptions: {
      headers: {
        'User-Agent': 'aistudio-build',
      },
    },
  });
}

async function callWithRetry<T>(fn: () => Promise<T>, maxRetries = 2): Promise<T> {
  let lastError: unknown;
  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    try {
      return await fn();
    } catch (err: unknown) {
      lastError = err;
      const msg = err instanceof Error ? err.message : String(err);
      const isTransient =
        msg.includes('503') ||
        msg.includes('UNAVAILABLE') ||
        msg.includes('DEADLINE_EXCEEDED') ||
        msg.includes('ECONNRESET');
      if (!isTransient || attempt === maxRetries) {
        throw err;
      }
      await new Promise((r) => setTimeout(r, 800 * Math.pow(2, attempt)));
    }
  }
  throw lastError;
}

function formatGeminiError(err: unknown): { status: number; message: string } {
  const raw = err instanceof Error ? err.message : String(err);
  if (raw.includes('GEMINI_API_KEY')) {
    return { status: 400, message: raw };
  }
  if (
    raw.includes('PERMISSION_DENIED') ||
    raw.includes('API_KEY_INVALID') ||
    raw.includes('403') ||
    raw.includes('400')
  ) {
    return {
      status: 400,
      message:
        'Gemini API authentication failed. Please check or select a valid API key in the Settings > Secrets panel.',
    };
  }
  if (raw.includes('RESOURCE_EXHAUSTED') || raw.includes('429')) {
    return {
      status: 429,
      message:
        'Gemini API rate limit or quota reached. Please wait briefly or select a billing-enabled API key in Settings > Secrets.',
    };
  }
  return {
    status: 502,
    message: `Gemini forensic analysis failed: ${raw}`,
  };
}

function buildCompactForensicPayload(
  analysis: ForensicAnalysisResult,
  settings: ForensicSettings,
  dispositions: Record<string, FindingDisposition> = {},
  evidenceChecks: InvoiceEvidenceCheck[] = []
) {
  const cc = settings.currencyCode;

  // Complete population sub-type counts (never truncated regardless of ledger size)
  const subTypeDistribution: Record<string, { count: number; totalAmount: number; clearedCount: number }> = {};
  const dispositionCounts = {
    Open: 0,
    'Query Raised': 0,
    'Confirmed Exception': 0,
    'False Positive': 0,
  };
  const activeTxnIds = new Set<string>();
  const txnAmountMap = new Map<string, number>();

  analysis.findings.forEach((f) => {
    txnAmountMap.set(f.transactionId, f.amount);
    const status = dispositions[f.id]?.status ?? 'Open';
    dispositionCounts[status] = (dispositionCounts[status] ?? 0) + 1;
    if (status !== 'False Positive') {
      activeTxnIds.add(f.transactionId);
    }

    const entry = subTypeDistribution[f.subType] ?? { count: 0, totalAmount: 0, clearedCount: 0 };
    entry.count += 1;
    entry.totalAmount += f.amount;
    if (status === 'False Positive') {
      entry.clearedCount += 1;
    }
    subTypeDistribution[f.subType] = entry;
  });

  let netActiveExposure = 0;
  activeTxnIds.forEach((txnId) => {
    netActiveExposure += txnAmountMap.get(txnId) ?? 0;
  });

  // Sort active (non-False-Positive) findings ahead of cleared findings so 80-row cap focuses on live risk
  const prioRank: Record<string, number> = { High: 3, Medium: 2, Low: 1 };
  const orderedFindings = [...analysis.findings].sort((a, b) => {
    const aCleared = (dispositions[a.id]?.status ?? 'Open') === 'False Positive' ? 1 : 0;
    const bCleared = (dispositions[b.id]?.status ?? 'Open') === 'False Positive' ? 1 : 0;
    if (aCleared !== bCleared) return aCleared - bCleared;
    return (prioRank[b.priority] ?? 0) - (prioRank[a.priority] ?? 0);
  });

  const findingById = new Map(analysis.findings.map((f) => [f.id, f]));
  const dispEntries = Object.values(dispositions);

  const buildDispSnippet = (d: FindingDisposition) => {
    const f = findingById.get(d.findingId);
    return {
      findingId: d.findingId,
      transactionId: d.transactionId,
      vendorName: f?.vendorName ?? 'Unknown',
      module: f?.moduleLabel ?? 'Unknown',
      amountFormatted: f ? formatCurrency(f.amount, cc) : 'N/A',
      remark: d.remark.slice(0, 400),
      evidenceRef: d.evidenceRef.slice(0, 120),
      updatedByName: d.updatedByName,
    };
  };

  return {
    engagement: {
      firmName: settings.firmName,
      auditorName: settings.auditorName,
      engagementRef: settings.engagementRef,
      clientEntity: settings.clientEntity,
      datasetName: analysis.datasetName,
      currency: cc,
    },
    ledgerMetrics: {
      totalTransactions: analysis.totalTransactions,
      totalValueFormatted: formatCurrency(analysis.totalValue, cc),
      suspiciousTransactionCount: analysis.suspiciousTransactionCount,
      suspiciousValueFormatted: formatCurrency(analysis.suspiciousValue, cc),
      netActiveExposureFormatted: formatCurrency(netActiveExposure, cc),
      creditReversalCount: analysis.creditReversalCount ?? 0,
      priorityCounts: analysis.priorityCounts,
      moduleCounts: analysis.moduleCounts,
      fullPopulationSubTypeSummary: Object.entries(subTypeDistribution).map(
        ([subType, stat]) => ({
          subType,
          alertCount: stat.count,
          clearedAsFalsePositive: stat.clearedCount,
          totalExposureFormatted: formatCurrency(stat.totalAmount, cc),
        })
      ),
      configuredApprovalThreshold: formatCurrency(settings.approvalThreshold, cc),
      configuredSplitWindowDays: settings.splitWindowDays,
      configuredRoundMultiple: formatCurrency(settings.roundMultiple, cc),
    },
    auditorDispositions: {
      counts: dispositionCounts,
      confirmedExceptions: dispEntries
        .filter((d) => d.status === 'Confirmed Exception')
        .slice(0, 25)
        .map(buildDispSnippet),
      raisedQueries: dispEntries
        .filter((d) => d.status === 'Query Raised')
        .slice(0, 25)
        .map(buildDispSnippet),
      clearedFalsePositives: dispEntries
        .filter((d) => d.status === 'False Positive')
        .slice(0, 30)
        .map(buildDispSnippet),
    },
    invoiceEvidenceChecks: evidenceChecks.slice(0, 25).map((c) => ({
      transactionId: c.transactionId,
      fileName: c.fileName,
      verdict: c.verdict,
      extractedVendor: c.extractedVendor,
      extractedInvoiceNo: c.extractedInvoiceNo,
      extractedAmount: c.extractedAmount,
      extractedDate: c.extractedDate,
      discrepancies: c.discrepancies.slice(0, 8),
      summary: c.summary.slice(0, 400),
    })),
    benfordSummary: analysis.benford.applicable
      ? {
          applicable: true,
          sampleSize: analysis.benford.sampleSize,
          confidenceLevel: analysis.benford.confidenceLevel,
          chiSquare: Number(analysis.benford.chiSquare.toFixed(2)),
          chiSquareCritical: analysis.benford.chiSquareCritical,
          mad: Number(analysis.benford.mad.toFixed(4)),
          conformityVerdict: analysis.benford.conformityVerdict,
          significantDigits: analysis.benford.digits
            .filter((d) => d.isSignificant)
            .map((d) => ({
              digit: d.digit,
              actualPct: Number(d.actualPct.toFixed(2)),
              expectedPct: Number(d.expectedPct.toFixed(2)),
              zScore: Number(d.zScore.toFixed(2)),
            })),
          topTwoDigitSpikes: (analysis.benford.topTwoDigitSpikes ?? [])
            .filter((t) => t.isSignificant)
            .slice(0, 8)
            .map((t) => ({
              prefix: t.prefix,
              actualCount: t.actualCount,
              actualPct: Number(t.actualPct.toFixed(2)),
              expectedPct: Number(t.expectedPct.toFixed(2)),
              zScore: Number(t.zScore.toFixed(2)),
            })),
        }
      : {
          applicable: false,
          sampleSize: analysis.benford.sampleSize,
          reason: analysis.benford.reasonIfNotApplicable,
        },
    rsfOutliers: (analysis.rsfStats ?? [])
      .filter((r) => r.flagged)
      .slice(0, 10)
      .map((r) => ({
        vendorName: r.vendorName,
        largestTxnId: r.largestTxnId,
        largestFormatted: formatCurrency(r.largestAmount, cc),
        secondLargestFormatted: formatCurrency(r.secondLargestAmount, cc),
        rsfRatio: Number(r.rsfRatio.toFixed(2)),
      })),
    splitClusters: analysis.splitClusters.slice(0, 15).map((c) => ({
      clusterId: c.clusterId,
      vendorName: c.vendorName,
      dateRange: `${c.startDate} to ${c.endDate}`,
      transactionIds: c.transactionIds,
      cumulativeFormatted: formatCurrency(c.cumulativeTotal, cc),
      thresholdFormatted: formatCurrency(c.threshold, cc),
      priority: c.priority,
      explanation: c.explanation,
    })),
    topVendorRisks: analysis.vendorRisks
      .filter((v) => v.flaggedCount > 0)
      .slice(0, 20)
      .map((v) => ({
        vendorName: v.vendorName,
        transactionCount: v.transactionCount,
        totalValueFormatted: formatCurrency(v.totalValue, cc),
        flaggedCount: v.flaggedCount,
        flaggedValueFormatted: formatCurrency(v.flaggedValue, cc),
        highCount: v.highCount,
        mediumCount: v.mediumCount,
        lowCount: v.lowCount,
        modulesTriggered: v.modulesTriggered,
      })),
    representativeFindings: orderedFindings.slice(0, 80).map((f) => {
      const disp = dispositions[f.id];
      return {
        findingId: f.id,
        transactionId: f.transactionId,
        date: f.timestamp ? `${f.dateIso} ${f.timestamp}` : f.dateIso,
        vendorName: f.vendorName,
        invoiceNumber: f.invoiceNumber,
        amountFormatted: formatCurrency(f.amount, cc),
        module: f.moduleLabel,
        subType: f.subType,
        priority: f.priority,
        dispositionStatus: disp?.status ?? 'Open',
        auditorRemark: disp?.remark || undefined,
        evidenceRef: disp?.evidenceRef || undefined,
        description: f.description,
        explanation: f.explanation,
        relatedTransactionIds: f.relatedTransactionIds,
      };
    }),
  };
}

async function startServer() {
  const app = express();
  app.use(express.json({ limit: '25mb' }));

  app.get('/api/health', (_req, res) => {
    res.json({ ok: true, timestamp: new Date().toISOString() });
  });

  app.post('/api/forensics/analyze', (req, res) => {
    try {
      const { transactions, creditReversals, masterRecords, settings, datasetName } =
        req.body as {
          transactions?: TransactionRecord[];
          creditReversals?: TransactionRecord[];
          masterRecords?: MasterEntityRecord[];
          settings?: ForensicSettings;
          datasetName?: string;
        };

      if (!Array.isArray(transactions) || transactions.length === 0) {
        return res.status(400).json({ error: 'A non-empty transactions array is required.' });
      }
      if (transactions.length > 50000) {
        return res.status(400).json({ error: 'Maximum supported ledger size is 50,000 rows.' });
      }
      if (!settings || typeof settings !== 'object') {
        return res.status(400).json({ error: 'Valid forensic threshold settings are required.' });
      }

      const result = runDeterministicForensics(
        transactions,
        settings,
        typeof datasetName === 'string' && datasetName.trim()
          ? datasetName.trim()
          : 'Uploaded Ledger',
        Array.isArray(creditReversals) ? creditReversals : [],
        Array.isArray(masterRecords) ? masterRecords : []
      );
      return res.json(result);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to analyze transactions.';
      return res.status(500).json({ error: msg });
    }
  });

  app.post('/api/forensics/investigate', async (req, res) => {
    try {
      const { analysis, settings, dispositions, evidenceChecks } = req.body as {
        analysis?: ForensicAnalysisResult;
        settings?: ForensicSettings;
        dispositions?: Record<string, FindingDisposition>;
        evidenceChecks?: InvoiceEvidenceCheck[];
      };

      if (!analysis || !Array.isArray(analysis.findings)) {
        return res
          .status(400)
          .json({ error: 'Deterministic forensic analysis results are required.' });
      }
      if (!settings || typeof settings !== 'object') {
        return res.status(400).json({ error: 'Forensic settings context is required.' });
      }

      const safeDispositions =
        dispositions && typeof dispositions === 'object' && !Array.isArray(dispositions)
          ? dispositions
          : {};
      const safeEvidenceChecks = Array.isArray(evidenceChecks) ? evidenceChecks : [];

      const ai = getGeminiClient();
      const payload = buildCompactForensicPayload(
        analysis,
        settings,
        safeDispositions,
        safeEvidenceChecks
      );

      const systemInstruction = `You are a Senior Forensic Chartered Accountant (FCA, FAFD) assisting an audit engagement team.
CRITICAL GOVERNANCE RULES:
1. Analyze ONLY the deterministic findings, population summaries, transaction IDs, vendor summaries, split clusters, RSF outliers, Benford statistics, auditor working-paper dispositions, and Vision invoice evidence checks provided in the JSON input.
2. NEVER fabricate, extrapolate, or invent transaction IDs, invoice numbers, vendor names, dates, or monetary amounts not explicitly present in the input.
3. NEVER declare fraud, embezzlement, or guilt based solely on statistical anomalies or red flags. Refer to findings strictly as "forensic indicators", "anomalies", or "risk signals" requiring corroborative audit evidence.
4. HONOR AUDITOR DISPOSITIONS & PRIMARY EVIDENCE:
   - Any finding marked "False Positive" in auditorDispositions has already been cleared by the auditor; DO NOT escalate it as an active suspicious pattern or High-priority recommendation. You may briefly note the cleared count in the executive summary and cite Net Active Exposure separately from Gross Flagged Value.
   - Any finding marked "Confirmed Exception" or "Query Raised" MUST reflect the auditor's remark and evidence reference.
   - Any invoice in invoiceEvidenceChecks with verdict "Discrepancy Found" is primary documentary evidence of a mismatch and should be prominently highlighted under Verified Facts with the specific discrepancies listed. Any check marked "Consistent" should be acknowledged as corroborative evidence.
5. For every suspicious pattern, explicitly separate:
   - FACTS: Exact verified numbers, transaction IDs, dates, rule triggers, auditor sign-offs, and Vision invoice check results from the input.
   - ASSUMPTIONS: Reasonable operational or accounting context assumed during preliminary review.
   - HYPOTHESIS: Plausible non-conclusive explanations (both benign operational causes and potential control override / irregularity scenarios) to test in fieldwork.
6. Identify specific internal control weaknesses (e.g., ERP duplicate invoice checks, approval matrix threshold circumvention, vendor-employee conflict of interest, period-end reversal controls).
7. Recommend concrete supporting audit documents and targeted forensic audit procedures focusing on active Open, Query Raised, and Confirmed Exception items.`;

      const response = await callWithRetry(() =>
        ai.models.generateContent({
          model: 'gemini-4-hydrogen',
          contents: `Perform a structured forensic accounting review of the following deterministic ledger analysis:\n\n${JSON.stringify(
            payload,
            null,
            2
          )}`,
          config: {
            systemInstruction,
            responseMimeType: 'application/json',
            responseSchema: {
              type: Type.OBJECT,
              properties: {
                executiveSummary: {
                  type: Type.STRING,
                },
                suspiciousPatterns: {
                  type: Type.ARRAY,
                  items: {
                    type: Type.OBJECT,
                    properties: {
                      title: { type: Type.STRING },
                      facts: { type: Type.STRING },
                      assumptions: { type: Type.STRING },
                      hypothesis: { type: Type.STRING },
                      priority: {
                        type: Type.STRING,
                        enum: ['High', 'Medium', 'Low'],
                      },
                    },
                    required: ['title', 'facts', 'assumptions', 'hypothesis', 'priority'],
                  },
                },
                controlWeaknesses: {
                  type: Type.ARRAY,
                  items: {
                    type: Type.OBJECT,
                    properties: {
                      controlArea: { type: Type.STRING },
                      observation: { type: Type.STRING },
                      potentialImpact: { type: Type.STRING },
                    },
                    required: ['controlArea', 'observation', 'potentialImpact'],
                  },
                },
                recommendedProcedures: {
                  type: Type.ARRAY,
                  items: {
                    type: Type.OBJECT,
                    properties: {
                      priority: {
                        type: Type.STRING,
                        enum: ['High', 'Medium', 'Low'],
                      },
                      targetArea: { type: Type.STRING },
                      procedure: { type: Type.STRING },
                      supportingDocuments: {
                        type: Type.ARRAY,
                        items: { type: Type.STRING },
                      },
                    },
                    required: ['priority', 'targetArea', 'procedure', 'supportingDocuments'],
                  },
                },
                prioritizedFindingsSummary: {
                  type: Type.ARRAY,
                  items: {
                    type: Type.OBJECT,
                    properties: {
                      findingRef: { type: Type.STRING },
                      priority: {
                        type: Type.STRING,
                        enum: ['High', 'Medium', 'Low'],
                      },
                      rationale: { type: Type.STRING },
                    },
                    required: ['findingRef', 'priority', 'rationale'],
                  },
                },
                professionalDisclaimer: {
                  type: Type.STRING,
                },
              },
              required: [
                'executiveSummary',
                'suspiciousPatterns',
                'controlWeaknesses',
                'recommendedProcedures',
                'prioritizedFindingsSummary',
                'professionalDisclaimer',
              ],
            },
          },
        })
      );

      const rawText = (response.text ?? '').trim();
      if (!rawText) {
        return res.status(502).json({ error: 'Gemini returned an empty forensic response.' });
      }

      const parsed = JSON.parse(rawText) as Omit<
        AIInvestigationReport,
        'generatedAt' | 'modelUsed'
      >;

      const report: AIInvestigationReport = {
        ...parsed,
        generatedAt: new Date().toISOString(),
        modelUsed: 'Gemini 4 Flash (Hydrogen)',
      };

      return res.json(report);
    } catch (err: unknown) {
      const { status, message } = formatGeminiError(err);
      return res.status(status).json({ error: message });
    }
  });

  // Multimodal Gemini Vision Invoice / Supporting Document Verification
  app.post('/api/forensics/verify-evidence', async (req, res) => {
    try {
      const { transaction, fileName, mimeType, base64Data, currencyCode } = req.body as {
        transaction?: TransactionRecord;
        fileName?: string;
        mimeType?: string;
        base64Data?: string;
        currencyCode?: ForensicSettings['currencyCode'];
      };

      if (!transaction || !transaction.transactionId) {
        return res.status(400).json({ error: 'Transaction record metadata is required.' });
      }
      if (!mimeType || !ALLOWED_EVIDENCE_MIMES.has(mimeType)) {
        return res
          .status(400)
          .json({ error: 'Unsupported document type. Upload PNG, JPEG, WEBP, or PDF.' });
      }
      if (!base64Data || typeof base64Data !== 'string' || base64Data.length > 14 * 1024 * 1024) {
        return res.status(400).json({ error: 'Document payload missing or exceeds 10MB limit.' });
      }

      const ai = getGeminiClient();
      const formattedAmt = formatCurrency(transaction.amount, currencyCode ?? 'INR');

      const promptText = `You are a Forensic Chartered Accountant verifying a primary supporting invoice/voucher against an ERP ledger entry.
LEDGER ENTRY RECORD:
- Transaction ID: ${transaction.transactionId}
- Date: ${transaction.dateIso}
- Vendor Name: ${transaction.vendorName}
- Invoice Number: ${transaction.invoiceNumber || 'Not recorded'}
- Amount: ${formattedAmt} (numeric ${transaction.amount})
- Description: ${transaction.description}

Inspect the attached document image/PDF carefully. Extract the visible vendor name, invoice number, total amount, and invoice date from the document, compare them to the ledger entry above, and flag any discrepancies (altered dates, differing totals, tax mismatches, missing GSTIN/signature, vague line items, or non-matching vendor names). Never fabricate fields not visible in the document.`;

      const response = await callWithRetry(() =>
        ai.models.generateContent({
          model: 'gemini-4-hydrogen',
          contents: {
            parts: [
              {
                inlineData: {
                  mimeType,
                  data: base64Data,
                },
              },
              { text: promptText },
            ],
          },
          config: {
            responseMimeType: 'application/json',
            responseSchema: {
              type: Type.OBJECT,
              properties: {
                verdict: {
                  type: Type.STRING,
                  enum: ['Consistent', 'Discrepancy Found', 'Inconclusive'],
                },
                extractedVendor: { type: Type.STRING },
                extractedInvoiceNo: { type: Type.STRING },
                extractedAmount: { type: Type.STRING },
                extractedDate: { type: Type.STRING },
                discrepancies: {
                  type: Type.ARRAY,
                  items: { type: Type.STRING },
                },
                summary: { type: Type.STRING },
              },
              required: [
                'verdict',
                'extractedVendor',
                'extractedInvoiceNo',
                'extractedAmount',
                'extractedDate',
                'discrepancies',
                'summary',
              ],
            },
          },
        })
      );

      const raw = (response.text ?? '').trim();
      if (!raw) {
        return res.status(502).json({ error: 'Gemini returned an empty verification result.' });
      }

      const parsed = JSON.parse(raw);
      return res.json({
        id: `CHK-${Date.now()}`,
        transactionId: transaction.transactionId,
        fileName: typeof fileName === 'string' && fileName ? fileName.slice(0, 200) : 'evidence',
        ...parsed,
        createdAt: new Date().toISOString(),
      });
    } catch (err: unknown) {
      const { status, message } = formatGeminiError(err);
      return res.status(status).json({ error: message });
    }
  });

  app.post('/api/forensics/chat', async (req, res) => {
    try {
      const { question, analysis, settings, history, dispositions, evidenceChecks } =
        req.body as {
          question?: string;
          analysis?: ForensicAnalysisResult;
          settings?: ForensicSettings;
          history?: Array<{ role: 'user' | 'assistant'; content: string }>;
          dispositions?: Record<string, FindingDisposition>;
          evidenceChecks?: InvoiceEvidenceCheck[];
        };

      if (!question || typeof question !== 'string' || !question.trim()) {
        return res.status(400).json({ error: 'Question cannot be empty.' });
      }
      if (!analysis || !settings) {
        return res.status(400).json({ error: 'Analysis context is required.' });
      }

      const safeDispositions =
        dispositions && typeof dispositions === 'object' && !Array.isArray(dispositions)
          ? dispositions
          : {};
      const safeEvidenceChecks = Array.isArray(evidenceChecks) ? evidenceChecks : [];

      const ai = getGeminiClient();
      const payload = buildCompactForensicPayload(
        analysis,
        settings,
        safeDispositions,
        safeEvidenceChecks
      );
      const recentHistory = Array.isArray(history) ? history.slice(-6) : [];

      const conversationContext = recentHistory
        .map((m) => `${m.role === 'user' ? 'Auditor' : 'Forensic AI'}: ${m.content}`)
        .join('\n');

      const response = await callWithRetry(() =>
        ai.models.generateContent({
          model: 'gemini-4-hydrogen',
          contents: `DETERMINISTIC LEDGER DATA (INCLUDING AUDITOR DISPOSITIONS & INVOICE EVIDENCE CHECKS):\n${JSON.stringify(
            payload
          )}\n\nPREVIOUS CONVERSATION:\n${conversationContext}\n\nAUDITOR QUESTION:\n${question.trim()}`,
          config: {
            systemInstruction: `You are a Forensic Accounting Copilot supporting a Chartered Accountant.
Answer strictly using the deterministic ledger metrics, population summaries, transaction IDs, flagged findings, auditor working-paper dispositions, and Vision invoice evidence checks provided.
Respect auditor dispositions: treat "False Positive" items as cleared, surface remarks on "Confirmed Exception" and "Query Raised" items, and highlight discrepancies found in invoiceEvidenceChecks.
If asked about a transaction or vendor not in the provided context, state clearly that it is not present in the current summary.
Always distinguish verified facts from analytical hypotheses, and never state that fraud has occurred—refer to indicators and required corroborative evidence.`,
          },
        })
      );

      return res.json({
        answer: (response.text ?? 'Unable to generate a response.').trim(),
        timestamp: new Date().toISOString(),
      });
    } catch (err: unknown) {
      const { status, message } = formatGeminiError(err);
      return res.status(status).json({ error: message });
    }
  });

  if (process.env.NODE_ENV !== 'production') {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.resolve(__dirname, 'dist');
    app.use(express.static(distPath));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distPath, 'index.html'));
    });
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`Veritas Forensics server listening on http://0.0.0.0:${PORT}`);
  });
}

startServer().catch((err) => {
  console.error('Fatal server startup error:', err);
  process.exit(1);
});
