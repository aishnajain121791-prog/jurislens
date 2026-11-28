import type {
  AssistantAction,
  AssistantResponse,
  DocumentComparisonResponse,
  RiskAnalysisResponse,
  SearchMode,
  SearchResponse,
} from "../types/features";
import { ApiError } from "./authApi";
import { withCsrfHeaders } from "./csrf";
import { getApiUrl } from "./healthApi";

async function fetchFeaturesJson<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = withCsrfHeaders(init.method, {
    Accept: "application/json",
    ...(init.body ? { "Content-Type": "application/json" } : {}),
    ...init.headers,
  });
  const response = await fetch(getApiUrl(path), {
    ...init,
    credentials: "include",
    headers,
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      payload && typeof payload.detail === "string"
        ? payload.detail
        : `Request failed (${response.status})`;
    throw new ApiError(detail, response.status);
  }
  return payload as T;
}

export function analyzeDocumentRisks(
  documentId: string,
  forceRefresh = false,
): Promise<RiskAnalysisResponse> {
  return fetchFeaturesJson<RiskAnalysisResponse>(
    `/api/documents/${documentId}/analyze-risks`,
    {
      method: "POST",
      body: JSON.stringify({ force_refresh: forceRefresh }),
    },
  );
}

export function getDocumentRisks(
  documentId: string,
): Promise<RiskAnalysisResponse> {
  return fetchFeaturesJson<RiskAnalysisResponse>(
    `/api/documents/${documentId}/risks`,
    { method: "GET" },
  );
}

export function compareDocuments(
  baseDocumentId: string,
  targetDocumentId: string,
  forceRefresh = false,
): Promise<DocumentComparisonResponse> {
  return fetchFeaturesJson<DocumentComparisonResponse>(
    "/api/documents/compare",
    {
      method: "POST",
      body: JSON.stringify({
        base_document_id: baseDocumentId,
        target_document_id: targetDocumentId,
        force_refresh: forceRefresh,
      }),
    },
  );
}

export function searchDocuments(params: {
  query: string;
  mode: SearchMode;
  document_ids?: string[] | null;
  file_type?: "pdf" | "docx" | null;
  section_heading?: string | null;
  top_k?: number;
}): Promise<SearchResponse> {
  return fetchFeaturesJson<SearchResponse>("/api/search", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export function runAssistant(params: {
  action: AssistantAction;
  document_ids?: string[] | null;
  prompt?: string;
}): Promise<AssistantResponse> {
  return fetchFeaturesJson<AssistantResponse>("/api/assistant/run", {
    method: "POST",
    body: JSON.stringify(params),
  });
}
