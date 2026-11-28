import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Eye, EyeOff, ShieldAlert, X } from "lucide-react";
import { EmptyState, ErrorState, LoadingSkeleton } from "../ui";
import { useToast } from "../../hooks/useToast";
import { detectDocumentPII, redactDocumentCopy } from "../../services/workspaceApi";
import type { DocumentItem } from "../../types/documents";
import type { PIIDetectResponse } from "../../types/workspace";

export interface PIIRedactionModalProps {
  document: DocumentItem | null;
  onClose: () => void;
  onRedactedCreated: () => void;
}

const CATEGORY_LABELS: Record<string, string> = {
  email: "Email",
  phone: "Phone",
  government_id: "Gov ID",
  financial: "Financial",
};

export function PIIRedactionModal({
  document,
  onClose,
  onRedactedCreated,
}: PIIRedactionModalProps) {
  const { pushToast } = useToast();

  const [scanning, setScanning] = useState(false);
  const [scanResult, setScanResult] = useState<PIIDetectResponse | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [revealValues, setRevealValues] = useState(false);
  const [redacting, setRedacting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runScan = useCallback(async () => {
    if (!document) return;
    setScanning(true);
    setError(null);
    setScanResult(null);
    try {
      const res = await detectDocumentPII(document.id);
      setScanResult(res);
      setSelectedIds(
        new Set(
          res.findings
            .filter((f) => f.selected_by_default)
            .map((f) => f.finding_id),
        ),
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to scan document for PII.",
      );
    } finally {
      setScanning(false);
    }
  }, [document]);

  useEffect(() => {
    if (document) {
      void runScan();
    }
  }, [document, runScan]);

  if (!document) return null;

  function toggleFinding(findingId: string) {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(findingId)) next.delete(findingId);
      else next.add(findingId);
      return next;
    });
  }

  async function handleCreateRedactedCopy() {
    if (!document || !scanResult) return;
    const approved = scanResult.findings
      .filter((f) => selectedIds.has(f.finding_id))
      .map((f) => ({
        category: f.category,
        exact_text: f.matched_text,
      }));
    if (approved.length === 0) return;

    setRedacting(true);
    setError(null);
    try {
      const res = await redactDocumentCopy(document.id, approved);
      pushToast({
        tone: "success",
        title: "Redacted copy created",
        description: `Created "${res.redacted_document.original_filename}" (${res.applied_redactions_count} redactions). Original untouched.`,
      });
      onRedactedCreated();
      onClose();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create redacted copy.",
      );
    } finally {
      setRedacting(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`PII Detection and Redaction for ${document.original_filename}`}
      className="fixed inset-0 z-50 flex items-center justify-center bg-canvas/80 p-4 backdrop-blur-sm"
    >
      <div className="flex max-h-[85vh] w-full max-w-2xl flex-col rounded-lg border border-border bg-surface shadow-lg">
        <div className="flex items-center justify-between border-b border-border px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-ink-primary">
              Optional PII Detection &amp; Redaction Review
            </h2>
            <p className="mt-0.5 truncate text-xs text-ink-secondary">
              {document.original_filename} · Produces a separate redacted copy;
              original file stays unchanged.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close PII modal"
            className="rounded-md p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {error ? (
            <ErrorState
              title="PII operation failed"
              message={error}
              onRetry={() => void runScan()}
            />
          ) : null}

          {scanning ? (
            <LoadingSkeleton lines={5} showHeader />
          ) : scanResult ? (
            scanResult.findings.length === 0 ? (
              <EmptyState
                icon={
                  <CheckCircle2
                    className="h-6 w-6 text-risk-low"
                    aria-hidden="true"
                  />
                }
                title="No candidate PII detected"
                description="No email addresses, phone numbers, government IDs, or financial identifiers matched."
              />
            ) : (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-risk-medium-border bg-risk-medium-bg/40 p-3 text-xs text-ink-primary">
                  <div className="flex items-center gap-2">
                    <ShieldAlert
                      className="h-4 w-4 shrink-0 text-risk-medium"
                      aria-hidden="true"
                    />
                    <span>{scanResult.disclaimer}</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setRevealValues((v) => !v)}
                    className="inline-flex items-center gap-1 rounded-sm border border-border bg-surface px-2 py-1 text-[11px] font-medium text-ink-primary"
                  >
                    {revealValues ? (
                      <>
                        <EyeOff className="h-3 w-3" aria-hidden="true" />
                        Mask Values
                      </>
                    ) : (
                      <>
                        <Eye className="h-3 w-3" aria-hidden="true" />
                        Reveal Matched Values
                      </>
                    )}
                  </button>
                </div>

                <div className="flex items-center justify-between text-xs text-ink-secondary">
                  <span>
                    {selectedIds.size} of {scanResult.findings.length} finding(s)
                    selected for redaction
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        setSelectedIds(
                          new Set(scanResult.findings.map((f) => f.finding_id)),
                        )
                      }
                      className="text-accent hover:underline"
                    >
                      Select all
                    </button>
                    <button
                      type="button"
                      onClick={() => setSelectedIds(new Set())}
                      className="text-ink-muted hover:underline"
                    >
                      Clear
                    </button>
                  </div>
                </div>

                <ul className="divide-y divide-border rounded-md border border-border">
                  {scanResult.findings.map((finding) => {
                    const checked = selectedIds.has(finding.finding_id);
                    return (
                      <li
                        key={finding.finding_id}
                        className="flex items-center justify-between gap-3 px-3 py-2.5 text-xs"
                      >
                        <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2.5">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => toggleFinding(finding.finding_id)}
                            className="h-4 w-4 rounded-sm border-border-strong accent-accent"
                          />
                          <span className="shrink-0 rounded-full border border-border bg-elevated px-2 py-0.5 text-[10px] font-medium text-ink-secondary">
                            {CATEGORY_LABELS[finding.category] ??
                              finding.category}
                          </span>
                          <span className="truncate font-mono text-ink-primary">
                            {revealValues
                              ? finding.matched_text
                              : finding.masked_preview}
                          </span>
                        </label>
                        <span className="shrink-0 font-mono text-[11px] text-ink-muted">
                          p.{finding.page_number} · {finding.occurrences}x
                        </span>
                      </li>
                    );
                  })}
                </ul>
              </>
            )
          ) : null}
        </div>

        <div className="flex items-center justify-between border-t border-border px-5 py-3.5">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md border border-border bg-elevated px-3.5 py-2 text-xs font-medium text-ink-primary hover:border-border-strong"
          >
            Cancel
          </button>

          <button
            type="button"
            disabled={redacting || scanning || selectedIds.size === 0}
            onClick={() => void handleCreateRedactedCopy()}
            className="rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground shadow-sm hover:bg-accent-hover disabled:opacity-50"
          >
            {redacting
              ? "Creating Redacted Copy..."
              : `Create Redacted Copy (${selectedIds.size})`}
          </button>
        </div>
      </div>
    </div>
  );
}
