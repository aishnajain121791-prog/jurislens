import type {
  DocumentItem,
  DocumentListResponse,
  DocumentStatusResponse,
  ListDocumentsParams,
} from "../types/documents";
import { ApiError } from "./authApi";
import { getCsrfTokenFromCookie, withCsrfHeaders } from "./csrf";
import { getApiUrl } from "./healthApi";

export function uploadDocumentWithProgress(
  file: File,
  options: {
    onProgress?: (percent: number) => void;
    signal?: AbortSignal;
  } = {},
): Promise<DocumentItem> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", getApiUrl("/api/documents/upload"));
    xhr.withCredentials = true;
    const csrfToken = getCsrfTokenFromCookie();
    if (csrfToken) {
      xhr.setRequestHeader("X-CSRF-Token", csrfToken);
    }

    const handleAbort = () => {
      xhr.abort();
    };

    if (options.signal) {
      if (options.signal.aborted) {
        reject(new ApiError("Upload cancelled.", 0));
        return;
      }
      options.signal.addEventListener("abort", handleAbort, { once: true });
    }

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && options.onProgress) {
        const pct = Math.min(100, Math.round((event.loaded / event.total) * 100));
        options.onProgress(pct);
      }
    };

    xhr.onload = () => {
      options.signal?.removeEventListener("abort", handleAbort);
      let payload: unknown = null;
      try {
        payload = JSON.parse(xhr.responseText);
      } catch {
        payload = null;
      }

      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(payload as DocumentItem);
        return;
      }

      const detail =
        payload &&
        typeof payload === "object" &&
        "detail" in payload &&
        typeof (payload as { detail: unknown }).detail === "string"
          ? (payload as { detail: string }).detail
          : `Upload failed with status ${xhr.status}`;
      reject(new ApiError(detail, xhr.status));
    };

    xhr.onerror = () => {
      options.signal?.removeEventListener("abort", handleAbort);
      reject(new ApiError("Network error while uploading file.", 0));
    };

    xhr.onabort = () => {
      options.signal?.removeEventListener("abort", handleAbort);
      reject(new ApiError("Upload cancelled.", 0));
    };

    const formData = new FormData();
    formData.append("file", file);
    xhr.send(formData);
  });
}

export async function listDocuments(
  params: ListDocumentsParams = {},
): Promise<DocumentListResponse> {
  const query = new URLSearchParams();
  if (params.search) query.set("search", params.search);
  if (params.file_type) query.set("file_type", params.file_type);
  if (params.status) query.set("status", params.status);
  if (params.sort_by) query.set("sort_by", params.sort_by);
  if (params.sort_order) query.set("sort_order", params.sort_order);
  if (params.page) query.set("page", String(params.page));
  if (params.page_size) query.set("page_size", String(params.page_size));

  const qs = query.toString();
  const response = await fetch(
    getApiUrl(`/api/documents${qs ? `?${qs}` : ""}`),
    {
      method: "GET",
      credentials: "include",
      headers: { Accept: "application/json" },
    },
  );

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      payload && typeof payload.detail === "string"
        ? payload.detail
        : `Failed to fetch documents (${response.status})`;
    throw new ApiError(detail, response.status);
  }
  return payload as DocumentListResponse;
}

export async function renameDocument(
  documentId: string,
  originalFilename: string,
): Promise<DocumentItem> {
  const response = await fetch(getApiUrl(`/api/documents/${documentId}`), {
    method: "PATCH",
    credentials: "include",
    headers: withCsrfHeaders("PATCH", {
      Accept: "application/json",
      "Content-Type": "application/json",
    }),
    body: JSON.stringify({ original_filename: originalFilename }),
  });

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      payload && typeof payload.detail === "string"
        ? payload.detail
        : `Rename failed (${response.status})`;
    throw new ApiError(detail, response.status);
  }
  return payload as DocumentItem;
}

export async function deleteDocument(documentId: string): Promise<void> {
  const response = await fetch(getApiUrl(`/api/documents/${documentId}`), {
    method: "DELETE",
    credentials: "include",
    headers: withCsrfHeaders("DELETE", { Accept: "application/json" }),
  });

  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail =
      payload && typeof payload.detail === "string"
        ? payload.detail
        : `Delete failed (${response.status})`;
    throw new ApiError(detail, response.status);
  }
}

export async function downloadDocument(
  documentId: string,
  filename: string,
): Promise<void> {
  const response = await fetch(
    getApiUrl(`/api/documents/${documentId}/download`),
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
        : `Download failed (${response.status})`;
    throw new ApiError(detail, response.status);
  }

  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(objectUrl);
}

export async function getDocumentStatus(
  documentId: string,
): Promise<DocumentStatusResponse> {
  const response = await fetch(
    getApiUrl(`/api/documents/${documentId}/status`),
    {
      method: "GET",
      credentials: "include",
      headers: { Accept: "application/json" },
    },
  );
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      payload && typeof payload.detail === "string"
        ? payload.detail
        : `Status check failed (${response.status})`;
    throw new ApiError(detail, response.status);
  }
  return payload as DocumentStatusResponse;
}

export async function reprocessDocument(
  documentId: string,
): Promise<DocumentStatusResponse> {
  const response = await fetch(
    getApiUrl(`/api/documents/${documentId}/reprocess`),
    {
      method: "POST",
      credentials: "include",
      headers: withCsrfHeaders("POST", { Accept: "application/json" }),
    },
  );
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      payload && typeof payload.detail === "string"
        ? payload.detail
        : `Reprocess failed (${response.status})`;
    throw new ApiError(detail, response.status);
  }
  return payload as DocumentStatusResponse;
}
