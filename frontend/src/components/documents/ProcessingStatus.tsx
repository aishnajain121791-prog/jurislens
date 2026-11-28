import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  RefreshCw,
} from "lucide-react";
import {
  getDocumentStatus,
  reprocessDocument,
} from "../../services/documentsApi";
import type {
  DocumentStatusResponse,
  ProcessingStage,
} from "../../types/documents";

const ACTIVE_STAGES = new Set<ProcessingStage>([
  "uploaded",
  "extracting",
  "processing",
  "embedding",
  "indexing",
]);

const STAGE_LABELS: Record<ProcessingStage, string> = {
  uploaded: "Queued",
  extracting: "Extracting text",
  processing: "Cleaning & chunking",
  embedding: "Generating embeddings",
  indexing: "Building FAISS & BM25",
  completed: "Indexed",
  failed: "Failed",
};

const PIPELINE_STEPS: ProcessingStage[] = [
  "extracting",
  "processing",
  "embedding",
  "indexing",
  "completed",
];

export interface ProcessingStatusProps {
  documentId: string;
  initialStatus?: string;
  refreshNonce?: number;
  compact?: boolean;
  pollIntervalMs?: number;
  onStatusChange?: (status: DocumentStatusResponse) => void;
}

export function ProcessingStatus({
  documentId,
  initialStatus = "uploaded",
  refreshNonce = 0,
  compact = false,
  pollIntervalMs = 1500,
  onStatusChange,
}: ProcessingStatusProps) {
  const [data, setData] = useState<DocumentStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reprocessing, setReprocessing] = useState(false);

  const onStatusChangeRef = useRef(onStatusChange);
  onStatusChangeRef.current = onStatusChange;
  const lastEmittedRef = useRef<string>("");

  const stage = (data?.document_status ?? initialStatus) as ProcessingStage;
  const isActive = ACTIVE_STAGES.has(stage);
  const progressPct =
    data?.job?.progress_pct ??
    (stage === "completed" ? 100 : stage === "failed" ? 0 : 10);

  const emitIfChanged = useCallback((next: DocumentStatusResponse) => {
    const key = `${next.document_status}:${next.chunk_count}:${next.job?.progress_pct ?? ""}`;
    if (lastEmittedRef.current !== key) {
      lastEmittedRef.current = key;
      onStatusChangeRef.current?.(next);
    }
  }, []);

  const fetchStatus = useCallback(async () => {
    try {
      const next = await getDocumentStatus(documentId);
      setData(next);
      setError(null);
      emitIfChanged(next);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to check job status.",
      );
    }
  }, [documentId, emitIfChanged]);

  useEffect(() => {
    setData(null);
    void fetchStatus();
  }, [fetchStatus, refreshNonce]);

  useEffect(() => {
    if (!isActive) return;
    const timer = window.setInterval(() => {
      void fetchStatus();
    }, pollIntervalMs);
    return () => window.clearInterval(timer);
  }, [fetchStatus, isActive, pollIntervalMs]);

  async function handleReprocess() {
    setReprocessing(true);
    setError(null);
    try {
      const next = await reprocessDocument(documentId);
      setData(next);
      emitIfChanged(next);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to start reprocessing.",
      );
    } finally {
      setReprocessing(false);
    }
  }

  if (compact) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        {stage === "completed" ? (
          <span className="inline-flex items-center gap-1 rounded-full border border-risk-low-border bg-risk-low-bg/60 px-2 py-0.5 text-[11px] font-medium text-risk-low">
            <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
            Indexed
            {data ? ` (${data.chunk_count} chunks)` : ""}
          </span>
        ) : stage === "failed" ? (
          <span
            title={data?.job?.error_message ?? error ?? "Processing failed"}
            className="inline-flex items-center gap-1 rounded-full border border-risk-high-border bg-risk-high-bg/60 px-2 py-0.5 text-[11px] font-medium text-risk-high"
          >
            <AlertTriangle className="h-3 w-3" aria-hidden="true" />
            Failed
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 rounded-full border border-border bg-accent-subtle px-2 py-0.5 text-[11px] font-medium text-accent">
            <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
            {STAGE_LABELS[stage] ?? stage} ({progressPct}%)
          </span>
        )}
      </div>
    );
  }

  return (
    <div className="mt-2.5 rounded-md border border-border bg-surface p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {stage === "completed" ? (
            <CheckCircle2
              className="h-4 w-4 text-risk-low"
              aria-hidden="true"
            />
          ) : stage === "failed" ? (
            <AlertTriangle
              className="h-4 w-4 text-risk-high"
              aria-hidden="true"
            />
          ) : (
            <Loader2
              className="h-4 w-4 animate-spin text-accent"
              aria-hidden="true"
            />
          )}
          <span className="text-xs font-semibold text-ink-primary">
            {STAGE_LABELS[stage] ?? stage}
          </span>
          {stage === "completed" && data ? (
            <span className="font-mono text-[11px] text-ink-secondary">
              {data.chunk_count} chunks indexed
            </span>
          ) : null}
        </div>

        <div className="flex items-center gap-2">
          <span className="font-mono text-[11px] text-ink-muted">
            {progressPct}%
          </span>
          {!isActive ? (
            <button
              type="button"
              disabled={reprocessing}
              onClick={() => void handleReprocess()}
              className="inline-flex items-center gap-1 rounded-sm border border-border bg-elevated px-2 py-0.5 text-[11px] font-medium text-ink-secondary hover:border-border-strong hover:text-ink-primary disabled:opacity-50"
            >
              <RefreshCw
                className={`h-3 w-3 ${reprocessing ? "animate-spin" : ""}`}
                aria-hidden="true"
              />
              Reprocess
            </button>
          ) : null}
        </div>
      </div>

      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-subtle">
        <div
          className={`h-full transition-all duration-200 ${
            stage === "failed"
              ? "bg-risk-high"
              : stage === "completed"
                ? "bg-risk-low"
                : "bg-accent"
          }`}
          style={{ width: `${progressPct}%` }}
        />
      </div>

      <div className="mt-2 flex flex-wrap gap-1.5">
        {PIPELINE_STEPS.map((step) => {
          const stepIdx = PIPELINE_STEPS.indexOf(step);
          const currentIdx = PIPELINE_STEPS.indexOf(stage);
          const reached =
            stage === "completed" || (currentIdx >= 0 && stepIdx <= currentIdx);
          return (
            <span
              key={step}
              className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                reached
                  ? "border-accent/40 bg-accent-subtle text-accent"
                  : "border-border bg-elevated text-ink-muted"
              }`}
            >
              {step}
            </span>
          );
        })}
      </div>

      {data?.job?.error_message || error ? (
        <p className="mt-2 text-xs text-risk-high">
          {data?.job?.error_message ?? error}
        </p>
      ) : null}
    </div>
  );
}
