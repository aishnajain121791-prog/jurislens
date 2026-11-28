export type SummaryLength = "short" | "detailed" | "executive";

export interface SectionSummaryItem {
  section_heading: string;
  summary: string;
  page_start: number;
  page_end: number;
}

export interface DocumentSummaryData {
  overview: string;
  section_summaries: SectionSummaryItem[];
  key_obligations: string[];
  important_dates: string[];
  parties: string[];
  termination: string;
  payment: string;
  penalties: string;
  confidentiality: string;
}

export interface DocumentSummaryResponse {
  document_id: string;
  document_name: string;
  length: SummaryLength;
  cached: boolean;
  model_name: string;
  data: DocumentSummaryData;
  created_at: string;
  updated_at: string;
}

export interface ExtractedClauseItem {
  id: string;
  document_id: string;
  chunk_id: string | null;
  clause_type: string;
  title: string;
  excerpt: string;
  summary: string | null;
  section_heading: string | null;
  page_number: number | null;
  confidence: number | null;
  is_verified: boolean;
  verification_note: string | null;
  created_at: string;
}

export interface ClauseExtractionResponse {
  document_id: string;
  document_name: string;
  cached: boolean;
  total: number;
  verified_count: number;
  unverified_count: number;
  clauses: ExtractedClauseItem[];
}

export const CLAUSE_TYPE_LABELS: Record<string, string> = {
  parties_and_roles: "Parties & Roles",
  effective_expiry_dates: "Effective & Expiry Dates",
  payment: "Payment",
  termination: "Termination",
  confidentiality: "Confidentiality",
  indemnity: "Indemnity",
  liability: "Liability",
  dispute_resolution: "Dispute Resolution",
  governing_law: "Governing Law",
  jurisdiction: "Jurisdiction",
  renewal: "Renewal",
  penalty: "Penalty",
  ip: "Intellectual Property",
  force_majeure: "Force Majeure",
};
