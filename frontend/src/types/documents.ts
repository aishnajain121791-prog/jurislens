export type ProcessingStage =
  | "uploaded"
  | "extracting"
  | "processing"
  | "embedding"
  | "indexing"
  | "completed"
  | "failed";

export interface DocumentItem {
  id: string;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  sha256_hash: string;
  status: string;
  page_count: number | null;
  language: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentListResponse {
  items: DocumentItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ProcessingJobItem {
  id: string;
  document_id: string | null;
  job_type: string;
  status: ProcessingStage;
  progress_pct: number;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentStatusResponse {
  document_id: string;
  document_status: ProcessingStage;
  chunk_count: number;
  job: ProcessingJobItem | null;
}

export type DocumentFileTypeFilter = "" | "pdf" | "docx";
export type DocumentSortField =
  | "created_at"
  | "original_filename"
  | "file_size_bytes"
  | "page_count";
export type SortOrder = "asc" | "desc";

export interface ListDocumentsParams {
  search?: string;
  file_type?: DocumentFileTypeFilter;
  status?: string;
  sort_by?: DocumentSortField;
  sort_order?: SortOrder;
  page?: number;
  page_size?: number;
}
