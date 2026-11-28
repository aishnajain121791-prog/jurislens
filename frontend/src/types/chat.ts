export interface ChatConfig {
  llm_configured: boolean;
  provider: string;
  model: string;
}

export interface CitationItem {
  chunk_id: string;
  document_id: string;
  document_name: string;
  page_start: number;
  page_end: number;
  section_heading: string | null;
  clause_number: string | null;
  excerpt: string;
  confidence_score: number;
  injection_flagged: boolean;
}

export interface StructuredAnswer {
  direct_answer: string;
  explanation: string;
  relevant_clause_text: string;
  clause_verified: boolean;
  clause_verification_note: string | null;
  insufficient_information: boolean;
  confidence_score: number;
  injection_flagged: boolean;
}

export type MessageFeedback = "up" | "down" | null;

export interface ChatMessageItem {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | string;
  content: string;
  structured_json: StructuredAnswer | null;
  citations_json: CitationItem[] | null;
  feedback: MessageFeedback;
  model_name: string | null;
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  document_id: string | null;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail {
  id: string;
  title: string;
  document_id: string | null;
  created_at: string;
  updated_at: string;
  messages: ChatMessageItem[];
}
