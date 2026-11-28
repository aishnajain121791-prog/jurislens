import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { GitCompareArrows, RefreshCw, Sparkles } from "lucide-react";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/ui";
import { useToast } from "../hooks/useToast";
import { listDocuments } from "../services/documentsApi";
import { compareDocuments } from "../services/featuresApi";
import type { DocumentItem } from "../types/documents";
import type {
  ClauseComparisonItem,
  DocumentComparisonResponse,
} from "../types/features";

const STATUS_BADGE: Record<ClauseComparisonItem["change_status"], string> = {
  unchanged: "border-border bg-elevated text-ink-secondary",
  modified:
    "border-risk-medium-border bg-risk-medium-bg/50 text-risk-medium",
  added_in_target:
    "border-risk-low-border bg-risk-low-bg/50 text-risk-low",
  removed_from_target:
    "border-risk-high-border bg-risk-high-bg/50 text-risk-high",
};

export function ComparePage() {
  const { pushToast } = useToast();

  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [baseDocId, setBaseDocId] = useState("");
  const [targetDocId, setTargetDocId] = useState("");

  const [loadingDocs, setLoadingDocs] = useState(true);
  const [comparing, setComparing] = useState(false);
  const [comparison, setComparison] =
    useState<DocumentComparisonResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    setLoadingDocs(true);
    setError(null);
    try {
      const res = await listDocuments({ status: "completed", page_size: 100 });
      setDocuments(res.items);
      if (res.items.length >= 2) {
        setBaseDocId((prev) => prev || res.items[0].id);
        setTargetDocId((prev) => prev || res.items[1].id);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load documents.",
      );
    } finally {
      setLoadingDocs(false);
    }
  }, []);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  async function handleCompare(forceRefresh = false) {
    if (!baseDocId || !targetDocId) return;
    setComparing(true);
    setError(null);
    try {
      const res = await compareDocuments(baseDocId, targetDocId, forceRefresh);
      setComparison(res);
      pushToast({
        tone: "success",
        title: "Comparison complete",
        description: `${res.items.length} clause sections compared.`,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comparison failed.");
    } finally {
      setComparing(false);
    }
  }

  if (loadingDocs) {
    return <LoadingSkeleton lines={4} showHeader />;
  }

  return (
    <div className="space-y-section">
      {documents.length < 2 ? (
        <EmptyState
          icon={<GitCompareArrows className="h-6 w-6" aria-hidden="true" />}
          title="Upload at least two indexed documents"
          description="Select two contracts or contract revisions to inspect side-by-side difflib text diffs separated from AI interpretation."
          action={
            <Link
              to="/upload"
              className="rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground hover:bg-accent-hover"
            >
              Upload documents
            </Link>
          }
        />
      ) : (
        <>
          <div className="grid gap-4 rounded-lg border border-border bg-surface p-4 shadow-sm md:grid-cols-[1fr_1fr_auto] md:items-end">
            <div>
              <label
                htmlFor="compare-base-select"
                className="mb-1.5 block text-xs font-medium text-ink-secondary"
              >
                Base Document
              </label>
              <select
                id="compare-base-select"
                value={baseDocId}
                onChange={(e) => {
                  setBaseDocId(e.target.value);
                  setComparison(null);
                }}
                className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 text-xs font-medium text-ink-primary"
              >
                {documents.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.original_filename}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="compare-target-select"
                className="mb-1.5 block text-xs font-medium text-ink-secondary"
              >
                Target Document
              </label>
              <select
                id="compare-target-select"
                value={targetDocId}
                onChange={(e) => {
                  setTargetDocId(e.target.value);
                  setComparison(null);
                }}
                className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 text-xs font-medium text-ink-primary"
              >
                {documents.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.original_filename}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={comparing || !baseDocId || !targetDocId}
                onClick={() => void handleCompare(false)}
                className="inline-flex items-center gap-1.5 rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground shadow-sm hover:bg-accent-hover disabled:opacity-50"
              >
                <GitCompareArrows className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{comparing ? "Comparing..." : "Compare"}</span>
              </button>

              {comparison ? (
                <button
                  type="button"
                  disabled={comparing}
                  onClick={() => void handleCompare(true)}
                  className="inline-flex items-center gap-1.5 rounded-md border border-border bg-elevated px-3 py-2 text-xs font-medium text-ink-primary hover:border-border-strong disabled:opacity-50"
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Refresh</span>
                </button>
              ) : null}
            </div>
          </div>

          {error ? (
            <ErrorState
              title="Comparison error"
              message={error}
              onRetry={() => void handleCompare(false)}
            />
          ) : null}

          {comparing ? (
            <LoadingSkeleton lines={6} showHeader />
          ) : comparison ? (
            <div className="space-y-5">
              {/* Overall AI Interpretation Banner */}
              <section className="rounded-lg border border-accent/30 bg-accent-subtle/40 p-4 shadow-sm">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-accent">
                  <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>AI-Generated Comparison Overview</span>
                </div>
                <p className="mt-1.5 text-sm leading-relaxed text-ink-primary">
                  {comparison.overall_summary}
                </p>
                <p className="mt-2 text-[11px] text-ink-muted">
                  {comparison.disclaimer}
                </p>
              </section>

              {comparison.items.map((item) => (
                <article
                  key={item.clause_type}
                  className="space-y-4 rounded-xl border border-border bg-surface p-5 shadow-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
                    <h3 className="text-sm font-semibold text-ink-primary">
                      {item.label}
                    </h3>
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${STATUS_BADGE[item.change_status]}`}
                    >
                      {item.change_status.replace(/_/g, " ")}
                    </span>
                  </div>

                  {/* Side-by-Side Source Panels */}
                  <div className="grid gap-3 md:grid-cols-2">
                    <div className="rounded-md border border-border bg-elevated p-3.5">
                      <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                        Base: {comparison.base_document_name}
                        {item.base_page ? ` (p. ${item.base_page})` : ""}
                      </p>
                      <p className="whitespace-pre-wrap font-serif text-xs leading-relaxed text-ink-primary">
                        {item.base_text || "Not present in base document."}
                      </p>
                    </div>

                    <div className="rounded-md border border-border bg-elevated p-3.5">
                      <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                        Target: {comparison.target_document_name}
                        {item.target_page ? ` (p. ${item.target_page})` : ""}
                      </p>
                      <p className="whitespace-pre-wrap font-serif text-xs leading-relaxed text-ink-primary">
                        {item.target_text || "Not present in target document."}
                      </p>
                    </div>
                  </div>

                  {/* Deterministic Text Diff (difflib) */}
                  <div className="rounded-md border border-border bg-canvas p-3">
                    <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                      Actual Text Diff (difflib)
                    </p>
                    <pre className="max-h-48 overflow-auto font-mono text-[11px] leading-relaxed">
                      {item.text_diff_lines.map((diff, idx) => (
                        <div
                          key={idx}
                          className={
                            diff.tag === "delete"
                              ? "bg-risk-high-bg/50 px-1.5 text-risk-high"
                              : diff.tag === "insert"
                                ? "bg-risk-low-bg/50 px-1.5 text-risk-low"
                                : diff.tag === "header"
                                  ? "px-1.5 text-ink-muted"
                                  : "px-1.5 text-ink-secondary"
                          }
                        >
                          {diff.line}
                        </div>
                      ))}
                    </pre>
                  </div>

                  {/* Visually Separated AI Interpretation */}
                  <div className="rounded-md border border-accent/30 bg-accent-subtle/30 p-3.5">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-accent">
                      AI Interpretation
                    </p>
                    <p className="mt-1 text-xs leading-relaxed text-ink-primary">
                      {item.ai_interpretation}
                    </p>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <EmptyState
              icon={<GitCompareArrows className="h-6 w-6" aria-hidden="true" />}
              title="Ready to compare contracts"
              description="Displays side-by-side clauses, deterministic difflib diffs, and separated AI interpretation."
            />
          )}
        </>
      )}
    </div>
  );
}
