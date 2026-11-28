import type { CitationItem } from "./chat";

export type RiskLevel = "low" | "medium" | "high";

export interface RiskAssessmentItem {
  id: string;
  document_id: string;
  chunk_id: string | null;
  clause_name: string;
  category: string;
  risk_level: RiskLevel;
  explanation: string;
  source_text: string;
  page: number | null;
  suggested_questions_for_lawyer: string[];
  is_verified: boolean;
  created_at: string;
}

export interface RiskAnalysisResponse {
  document_id: string;
  document_name: string;
  cached: boolean;
  disclaimer: string;
  total: number;
  high_count: number;
  medium_count: number;
  low_count: number;
  risks: RiskAssessmentItem[];
}

export const RISK_CATEGORY_LABELS: Record<string, string> = {
  broad_indemnity: "Broad Indemnity",
  unlimited_liability: "Unlimited Liability",
  unclear_termination: "Unclear Termination",
  missing_confidentiality: "Missing Confidentiality",
  ambiguous_payment: "Ambiguous Payment",
  unusual_penalties: "Unusual Penalties",
  one_sided_obligations: "One-Sided Obligations",
  missing_dispute_resolution: "Missing Dispute Resolution",
  unfavorable_renewal: "Unfavorable Renewal",
};

export interface DiffLineItem {
  tag: "equal" | "insert" | "delete" | "replace" | "header";
  line: string;
}

export interface ClauseComparisonItem {
  clause_type: string;
  label: string;
  base_title: string | null;
  target_title: string | null;
  base_text: string;
  target_text: string;
  base_page: number | null;
  target_page: number | null;
  change_status:
    | "unchanged"
    | "modified"
    | "added_in_target"
    | "removed_from_target";
  text_diff_lines: DiffLineItem[];
  ai_interpretation: string;
}

export interface DocumentComparisonResponse {
  id: string;
  base_document_id: string;
  base_document_name: string;
  target_document_id: string;
  target_document_name: string;
  overall_summary: string;
  disclaimer: string;
  items: ClauseComparisonItem[];
  created_at: string;
}

export type SearchMode = "semantic" | "keyword" | "hybrid";

export interface SearchResultItem {
  chunk_id: string;
  document_id: string;
  document_name: string;
  page_start: number;
  page_end: number;
  section_heading: string | null;
  clause_number: string | null;
  snippet: string;
  relevance_score: number;
  citation: CitationItem;
}

export interface SearchResponse {
  query: string;
  mode: SearchMode;
  total: number;
  results: SearchResultItem[];
}

export type AssistantAction =
  | "explain_clause"
  | "define_terms"
  | "list_dates"
  | "obligations_checklist"
  | "find_missing_info"
  | "lawyer_questions";

export interface AssistantResponse {
  action: AssistantAction;
  title: string;
  summary: string;
  items: string[];
  insufficient_information: boolean;
  citations: CitationItem[];
  model_name: string;
  disclaimer: string;
}

export const ASSISTANT_ACTIONS: {
  id: AssistantAction;
  label: string;
  description: string;
}[] = [
  {
    id: "explain_clause",
    label: "Explain Clause",
    description: "Translate a specific contract clause into plain English.",
  },
  {
    id: "define_terms",
    label: "Define Terms",
    description: "Summarize key defined terms and commercial terminology.",
  },
  {
    id: "list_dates",
    label: "List Dates",
    description: "Extract effective dates, notice windows, and deadlines.",
  },
  {
    id: "obligations_checklist",
    label: "Obligations Checklist",
    description: "Build a structured checklist of contractual obligations.",
  },
  {
    id: "find_missing_info",
    label: "Find Missing Info",
    description: "Spot absent or unspecified standard legal protections.",
  },
  {
    id: "lawyer_questions",
    label: "Lawyer Questions",
    description: "Generate focused review questions for legal counsel.",
  },
];
