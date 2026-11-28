import { useCallback, useRef, useState, type DragEvent } from "react";
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  RotateCcw,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import { uploadDocumentWithProgress } from "../../services/documentsApi";
import type { DocumentItem } from "../../types/documents";
import { ProcessingStatus } from "./ProcessingStatus";

const MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024;
const ALLOWED_EXTENSIONS = [".pdf", ".docx"];

type UploadItemStatus =
  | "queued"
  | "uploading"
  | "uploaded"
  | "cancelled"
  | "error";

interface UploadQueueItem {
  localId: string;
  file: File;
  status: UploadItemStatus;
  progress: number;
  error?: string;
  document?: DocumentItem;
}

export interface UploadDropzoneProps {
  onDocumentUploaded?: (doc: DocumentItem) => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function validateFileClientSide(file: File): string | null {
  const lower = file.name.toLowerCase();
  const hasAllowedExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
  if (!hasAllowedExt) {
    return "Unsupported file type. Only .pdf and .docx files are allowed.";
  }
  if (file.size === 0) {
    return "File is empty.";
  }
  if (file.size > MAX_FILE_SIZE_BYTES) {
    return "File exceeds the 25 MB upload limit.";
  }
  return null;
}

export function UploadDropzone({ onDocumentUploaded }: UploadDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const controllersRef = useRef<Record<string, AbortController>>({});

  const [isDragging, setIsDragging] = useState(false);
  const [queue, setQueue] = useState<UploadQueueItem[]>([]);

  const updateItem = useCallback(
    (localId: string, patch: Partial<UploadQueueItem>) => {
      setQueue((prev) =>
        prev.map((item) =>
          item.localId === localId ? { ...item, ...patch } : item,
        ),
      );
    },
    [],
  );

  const startUpload = useCallback(
    async (item: UploadQueueItem) => {
      const validationError = validateFileClientSide(item.file);
      if (validationError) {
        updateItem(item.localId, {
          status: "error",
          progress: 0,
          error: validationError,
        });
        return;
      }

      const controller = new AbortController();
      controllersRef.current[item.localId] = controller;

      updateItem(item.localId, {
        status: "uploading",
        progress: 0,
        error: undefined,
      });

      try {
        const uploaded = await uploadDocumentWithProgress(item.file, {
          signal: controller.signal,
          onProgress: (percent) => {
            updateItem(item.localId, { progress: percent });
          },
        });
        updateItem(item.localId, {
          status: "uploaded",
          progress: 100,
          document: uploaded,
        });
        onDocumentUploaded?.(uploaded);
      } catch (err) {
        if (controller.signal.aborted) {
          updateItem(item.localId, {
            status: "cancelled",
            error: "Upload cancelled.",
          });
        } else {
          updateItem(item.localId, {
            status: "error",
            error: err instanceof Error ? err.message : "Upload failed.",
          });
        }
      } finally {
        delete controllersRef.current[item.localId];
      }
    },
    [onDocumentUploaded, updateItem],
  );

  const enqueueFiles = useCallback(
    (fileList: FileList | File[]) => {
      const files = Array.from(fileList);
      if (files.length === 0) return;

      const newItems: UploadQueueItem[] = files.map((file) => {
        const validationError = validateFileClientSide(file);
        return {
          localId: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          file,
          status: validationError ? "error" : "queued",
          progress: 0,
          error: validationError ?? undefined,
        };
      });

      setQueue((prev) => [...newItems, ...prev]);

      for (const item of newItems) {
        if (item.status === "queued") {
          void startUpload(item);
        }
      }
    },
    [startUpload],
  );

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    enqueueFiles(event.dataTransfer.files);
  }

  function handleCancel(localId: string) {
    controllersRef.current[localId]?.abort();
  }

  function handleRemove(localId: string) {
    controllersRef.current[localId]?.abort();
    setQueue((prev) => prev.filter((item) => item.localId !== localId));
  }

  function handleClearFinished() {
    setQueue((prev) => prev.filter((item) => item.status === "uploading"));
  }

  const hasClearable = queue.some((item) => item.status !== "uploading");

  return (
    <div className="space-y-4">
      <div
        role="button"
        tabIndex={0}
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
          isDragging
            ? "border-accent bg-accent-subtle/40"
            : "border-border-strong bg-surface hover:border-accent hover:bg-elevated/40"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          onChange={(e) => {
            if (e.target.files) {
              enqueueFiles(e.target.files);
              e.target.value = "";
            }
          }}
          className="sr-only"
          aria-label="Choose PDF or DOCX files"
        />

        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-lg bg-accent-subtle text-accent">
          <UploadCloud className="h-6 w-6" aria-hidden="true" />
        </div>
        <p className="text-sm font-semibold text-ink-primary">
          Drop PDF or DOCX files here, or click to browse
        </p>
        <p className="mt-1 text-xs text-ink-secondary">
          Supports multi-file upload up to 25 MB per file. Encrypted at rest
          with AES-256-GCM.
        </p>
      </div>

      {queue.length > 0 ? (
        <div className="rounded-lg border border-border bg-surface p-4 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
              Upload Queue ({queue.length})
            </h2>
            {hasClearable ? (
              <button
                type="button"
                onClick={handleClearFinished}
                className="text-xs font-medium text-ink-secondary hover:text-ink-primary"
              >
                Clear finished
              </button>
            ) : null}
          </div>

          <ul className="space-y-2.5">
            {queue.map((item) => (
              <li
                key={item.localId}
                className="rounded-md border border-border bg-elevated p-3"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex min-w-0 items-start gap-2.5">
                    <FileText
                      className="mt-0.5 h-4 w-4 shrink-0 text-accent"
                      aria-hidden="true"
                    />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-ink-primary">
                        {item.file.name}
                      </p>
                      <p className="text-xs text-ink-muted">
                        {formatBytes(item.file.size)}
                        {item.document?.page_count
                          ? ` · ${item.document.page_count} pages`
                          : ""}
                      </p>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-1.5">
                    {item.status === "uploading" ? (
                      <button
                        type="button"
                        onClick={() => handleCancel(item.localId)}
                        aria-label={`Cancel upload for ${item.file.name}`}
                        className="inline-flex items-center gap-1 rounded-sm border border-border bg-surface px-2 py-1 text-xs font-medium text-ink-secondary hover:text-ink-primary"
                      >
                        <X className="h-3 w-3" aria-hidden="true" />
                        Cancel
                      </button>
                    ) : null}

                    {(item.status === "error" || item.status === "cancelled") ? (
                      <button
                        type="button"
                        onClick={() => void startUpload(item)}
                        aria-label={`Retry upload for ${item.file.name}`}
                        className="inline-flex items-center gap-1 rounded-sm border border-border bg-surface px-2 py-1 text-xs font-medium text-accent hover:border-border-strong"
                      >
                        <RotateCcw className="h-3 w-3" aria-hidden="true" />
                        Retry
                      </button>
                    ) : null}

                    {item.status !== "uploading" ? (
                      <button
                        type="button"
                        onClick={() => handleRemove(item.localId)}
                        aria-label={`Remove ${item.file.name} from queue`}
                        className="rounded-sm p-1 text-ink-muted hover:bg-surface hover:text-ink-primary"
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    ) : null}
                  </div>
                </div>

                {item.status === "uploading" ? (
                  <div className="mt-2.5">
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-subtle">
                      <div
                        className="h-full bg-accent transition-all duration-150"
                        style={{ width: `${item.progress}%` }}
                      />
                    </div>
                    <p className="mt-1 text-right font-mono text-[11px] text-ink-secondary">
                      {item.progress}%
                    </p>
                  </div>
                ) : null}

                {item.status === "uploaded" && item.document ? (
                  <div className="mt-2">
                    <p className="inline-flex items-center gap-1 text-xs font-medium text-risk-low">
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Encrypted and queued for indexing
                    </p>
                    <ProcessingStatus
                      documentId={item.document.id}
                      initialStatus={item.document.status}
                    />
                  </div>
                ) : null}

                {item.error ? (
                  <p className="mt-2 flex items-start gap-1.5 text-xs text-risk-high">
                    <AlertCircle
                      className="mt-0.5 h-3.5 w-3.5 shrink-0"
                      aria-hidden="true"
                    />
                    <span>{item.error}</span>
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
