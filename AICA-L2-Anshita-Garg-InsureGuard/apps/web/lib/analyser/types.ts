/** Response shapes of the FastAPI AI service (services/ai-api). */

export type ProvenanceCheck = "verified" | "page_corrected" | "not_found";

export type Sourced = {
  source_clause: string;
  page: number;
  clause_ref: string | null;
  provenance_check?: ProvenanceCheck;
};

export type TextItem = Sourced & { value: string };
export type SumInsured = Sourced & { amount_inr: number | null; text: string; basis: string | null };
export type Period = Sourced & { start_date: string | null; end_date: string | null; text: string };
export type Deductible = Sourced & { applies_to: string; amount_inr: number | null; text: string };
export type SubLimit = Sourced & { name: string; amount_inr: number | null; limit_text: string };
export type Term = Sourced & { title: string; summary: string };
export type NotificationPeriod = Sourced & { days: number | null; text: string };

export type Analysis = {
  policy_number: TextItem | null;
  insured: TextItem | null;
  insurer: TextItem | null;
  sum_insured: SumInsured | null;
  period: Period | null;
  deductibles: Deductible[];
  sub_limits: SubLimit[];
  exclusions: Term[];
  warranties: Term[];
  conditions: Term[];
  claim_notification_period: NotificationPeriod | null;
};

export type SaveInfo = { saved: boolean; analysis_id: string | null; policy_id: string | null; reason: string | null };

export type Usage = { input_tokens: number; output_tokens: number; cache_read_input_tokens: number };

export type DocumentMeta = { filename: string; pages: number; size_bytes: number; sha256: string };

export type AnalyseResult = {
  document: DocumentMeta;
  analysis: Analysis;
  warnings: string[];
  model: string;
  request_id: string | null;
  usage: Usage;
  saved: SaveInfo;
  analysed_at?: string;
};

export type Rating = "High" | "Medium" | "Low";
export type Direction = "broader" | "narrower";

export type Change = {
  field: string;
  old: string | null;
  new: string | null;
  direction: Direction;
  rating: Rating;
  reason: string;
  old_source_clause: string | null;
  old_page: number | null;
  new_source_clause: string | null;
  new_page: number | null;
  old_provenance_check: ProvenanceCheck | null;
  new_provenance_check: ProvenanceCheck | null;
};

export type CompareResult = {
  old: AnalyseResult;
  new: AnalyseResult;
  changes: Change[];
  summary: { total: number; high: number; medium: number; low: number; narrower: number; broader: number };
  warnings: string[];
  model: string;
  request_id: string | null;
  usage: Usage;
  compared_at: string;
};

export type Health = {
  status: string;
  model: string;
  effort: string;
  anthropic_key_set: boolean;
  supabase_configured: boolean;
  max_upload_mb: number;
};

export type PolicyOption = { id: string; policyNo: string; className: string; insured: string };

export type ReviewState = { verified: boolean; verifiedBy: string | null; verifiedAt: string | null };
