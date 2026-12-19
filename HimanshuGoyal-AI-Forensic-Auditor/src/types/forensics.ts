export type RiskPriority = 'High' | 'Medium' | 'Low';

export type ForensicModuleId =
  | 'duplicates'
  | 'round_unusual'
  | 'weekend_date'
  | 'split_transactions'
  | 'benford'
  | 'advanced_forensics';

export type CurrencyCode = 'INR' | 'USD' | 'EUR' | 'GBP';

export type DispositionStatus =
  | 'Open'
  | 'False Positive'
  | 'Query Raised'
  | 'Confirmed Exception';

export interface FindingDisposition {
  findingId: string;
  transactionId: string;
  status: DispositionStatus;
  remark: string;
  evidenceRef: string;
  updatedByName: string;
  updatedAt: string;
}

export interface InvoiceEvidenceCheck {
  id: string;
  transactionId: string;
  fileName: string;
  verdict: 'Consistent' | 'Discrepancy Found' | 'Inconclusive';
  summary: string;
  extractedVendor: string;
  extractedInvoiceNo: string;
  extractedAmount: string;
  extractedDate: string;
  discrepancies: string[];
  createdAt: string;
}

export interface ForensicSettings {
  currencyCode: CurrencyCode;
  firmName: string;
  auditorName: string;
  engagementRef: string;
  clientEntity: string;
  duplicateDayWindow: number;
  roundMultiple: number;
  minRoundAmount: number;
  vendorOutlierMultiplier: number;
  globalZScoreThreshold: number;
  businessHoursStart: number;
  businessHoursEnd: number;
  monthEndWindowDays: number;
  splitWindowDays: number;
  approvalThreshold: number;
  nearThresholdPct: number;
  fuzzyVendorThreshold: number;
  rsfThreshold: number;
}

export const DEFAULT_FORENSIC_SETTINGS: ForensicSettings = {
  currencyCode: 'INR',
  firmName: 'Mehta & Associates, Chartered Accountants',
  auditorName: 'CA R. Kulkarni, FCA, FAFD',
  engagementRef: 'FA-2026-AICA-042',
  clientEntity: 'Apex Manufacturing & Infrastructure Pvt. Ltd.',
  duplicateDayWindow: 7,
  roundMultiple: 10000,
  minRoundAmount: 25000,
  vendorOutlierMultiplier: 3.0,
  globalZScoreThreshold: 2.5,
  businessHoursStart: 8,
  businessHoursEnd: 20,
  monthEndWindowDays: 2,
  splitWindowDays: 5,
  approvalThreshold: 100000,
  nearThresholdPct: 0.8,
  fuzzyVendorThreshold: 0.80,
  rsfThreshold: 2.5,
};

export interface ColumnMapping {
  transactionId: string;
  date: string;
  vendorName: string;
  invoiceNumber: string;
  description: string;
  amount: string;
  paymentReference: string;
  department: string;
  approvedBy: string;
}

export interface TransactionRecord {
  rowIndex: number;
  transactionId: string;
  dateIso: string; // YYYY-MM-DD
  timestamp: string | null; // HH:MM:SS if present
  rawDate: string;
  vendorName: string;
  normalizedVendor: string;
  invoiceNumber: string;
  normalizedInvoice: string;
  description: string;
  amount: number;
  paymentReference: string;
  department?: string;
  approvedBy?: string;
  extraFields: Record<string, string>;
}

export interface MasterEntityRecord {
  entityType: 'Vendor' | 'Employee';
  name: string;
  taxId?: string; // PAN / GSTIN
  bankAccount?: string;
  phone?: string;
  address?: string;
}

export interface ValidationIssue {
  rowIndex: number;
  severity: 'error' | 'warning';
  field: string;
  rawValue: string;
  message: string;
}

export interface ParsedLedgerResult {
  fileName: string;
  sheetName: string;
  sheetNames: string[];
  totalRawRows: number;
  validTransactions: TransactionRecord[];
  creditReversals: TransactionRecord[];
  validationIssues: ValidationIssue[];
  headers: string[];
  columnMapping: ColumnMapping;
  rawPreviewRows: Record<string, unknown>[];
}

export interface ForensicFinding {
  id: string;
  module: ForensicModuleId;
  moduleLabel: string;
  subType: string;
  priority: RiskPriority;
  transactionId: string;
  dateIso: string;
  timestamp: string | null;
  vendorName: string;
  invoiceNumber: string;
  amount: number;
  description: string;
  paymentReference: string;
  explanation: string;
  metricLabel: string;
  relatedTransactionIds: string[];
  clusterTotal?: number;
}

export interface SplitClusterSummary {
  clusterId: string;
  vendorName: string;
  startDate: string;
  endDate: string;
  daySpan: number;
  transactionIds: string[];
  amounts: number[];
  cumulativeTotal: number;
  threshold: number;
  nearThresholdCount: number;
  priority: RiskPriority;
  explanation: string;
}

export interface BenfordDigitStat {
  digit: number;
  actualCount: number;
  actualPct: number;
  expectedPct: number;
  expectedCount: number;
  deviationPct: number;
  zScore: number;
  isSignificant: boolean;
}

export interface BenfordTwoDigitStat {
  prefix: number; // 10..99
  actualCount: number;
  actualPct: number;
  expectedPct: number;
  zScore: number;
  isSignificant: boolean;
}

export interface BenfordAnalysisResult {
  applicable: boolean;
  sampleSize: number;
  confidenceLevel: 'Insufficient' | 'Low' | 'Moderate' | 'High';
  chiSquare: number;
  chiSquareCritical: number;
  mad: number;
  conformityVerdict: string;
  digits: BenfordDigitStat[];
  twoDigitApplicable: boolean;
  topTwoDigitSpikes: BenfordTwoDigitStat[];
  disclaimer: string;
  reasonIfNotApplicable?: string;
}

export interface RelativeSizeFactorStat {
  vendorName: string;
  transactionCount: number;
  largestAmount: number;
  largestTxnId: string;
  secondLargestAmount: number;
  rsfRatio: number;
  flagged: boolean;
}

export interface VendorRiskSummary {
  vendorName: string;
  transactionCount: number;
  totalValue: number;
  flaggedCount: number;
  flaggedValue: number;
  highCount: number;
  mediumCount: number;
  lowCount: number;
  riskScore: number;
  highestPriority: RiskPriority | 'Clear';
  modulesTriggered: string[];
}

export interface ForensicAnalysisResult {
  analyzedAt: string;
  datasetName: string;
  totalTransactions: number;
  totalValue: number;
  suspiciousTransactionCount: number;
  suspiciousValue: number;
  priorityCounts: Record<RiskPriority, number>;
  moduleCounts: Record<ForensicModuleId, number>;
  findings: ForensicFinding[];
  vendorRisks: VendorRiskSummary[];
  benford: BenfordAnalysisResult;
  splitClusters: SplitClusterSummary[];
  rsfStats: RelativeSizeFactorStat[];
  creditReversalCount: number;
}

export interface AIPatternFinding {
  title: string;
  facts: string;
  assumptions: string;
  hypothesis: string;
  priority: RiskPriority;
}

export interface AIControlWeakness {
  controlArea: string;
  observation: string;
  potentialImpact: string;
}

export interface AIProcedureRecommendation {
  priority: RiskPriority;
  targetArea: string;
  procedure: string;
  supportingDocuments: string[];
}

export interface AIPrioritizedFindingRef {
  findingRef: string;
  priority: RiskPriority;
  rationale: string;
}

export interface AIInvestigationReport {
  generatedAt: string;
  modelUsed: string;
  executiveSummary: string;
  suspiciousPatterns: AIPatternFinding[];
  controlWeaknesses: AIControlWeakness[];
  recommendedProcedures: AIProcedureRecommendation[];
  prioritizedFindingsSummary: AIPrioritizedFindingRef[];
  professionalDisclaimer: string;
}

export interface AIChatMessage {
  id?: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
}

export interface AuditTaskItem {
  id: string;
  title: string;
  txnId: string;
  status: 'pending' | 'in_review' | 'completed';
}

export interface EngagementSummaryDoc {
  id: string;
  ownerId: string;
  clientEntity: string;
  engagementRef: string;
  datasetName: string;
  firmName: string;
  auditorName: string;
  currencyCode: CurrencyCode;
  totalTransactions: number;
  totalValue: number;
  suspiciousTransactionCount: number;
  suspiciousValue: number;
  settings: ForensicSettings;
  hasAiReport: boolean;
  aiReport?: AIInvestigationReport;
  updatedAt?: string;
}
