import type {
  ClauseExtractionResponse,
  DocumentSummaryResponse,
  SummaryLength,
} from "../types/analysis";
import { ApiError } from "./authApi";
import { withCsrfHeaders } from "./csrf";
import { getApiUrl } from "./healthApi";

async function fetchAnalysisJson<T>(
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

export function summarizeDocument(
  documentId: string,
  length: SummaryLength,
  forceRefresh = false,
): Promise<DocumentSummaryResponse> {
  return fetchAnalysisJson<DocumentSummaryResponse>(
    `/api/documents/${documentId}/summarize`,
    {
      method: "POST",
      body: JSON.stringify({ length, force_refresh: forceRefresh }),
    },
  );
}

export async function exportDocumentSummary(
  documentId: string,
  documentName: string,
  length: SummaryLength,
  format: "pdf" | "docx",
): Promise<void> {
  const response = await fetch(
    getApiUrl(
      `/api/documents/${documentId}/summarize/export?length=${length}&format=${format}`,
    ),
    {
      method: "GET",
      credentials: "include",
    },
  );
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail =
      payload && typeof payload.detail === "string"
        ? payload.detail
        : `Export failed (${response.status})`;
    throw new ApiError(detail, response.status);
  }

  const blob = await response.blob();
  const stem = documentName.replace(/\.[^.]+$/, "");
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = `${stem}_${length}_summary.${format}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(objectUrl);
}

export function extractDocumentClauses(
  documentId: string,
  forceRefresh = false,
): Promise<ClauseExtractionResponse> {
  return fetchAnalysisJson<ClauseExtractionResponse>(
    `/api/documents/${documentId}/extract-clauses`,
    {
      method: "POST",
      body: JSON.stringify({ force_refresh: forceRefresh }),
    },
  );
}

export function getDocumentClauses(
  documentId: string,
): Promise<ClauseExtractionResponse> {
  return fetchAnalysisJson<ClauseExtractionResponse>(
    `/api/documents/${documentId}/clauses`,
    { method: "GET" },
  );
}
