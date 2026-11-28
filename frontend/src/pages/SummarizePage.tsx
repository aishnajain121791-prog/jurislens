import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FileText, KeyRound, RefreshCw, Sparkles } from "lucide-react";
import { SummaryCard } from "../components/analysis/SummaryCard";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/ui";
import { useToast } from "../hooks/useToast";
import {
  exportDocumentSummary,
  summarizeDocument,
} from "../services/analysisApi";
import { getChatConfig } from "../services/chatApi";
import { listDocuments } from "../services/documentsApi";
import type {
  DocumentSummaryResponse,
  SummaryLength,
} from "../types/analysis";
import type { ChatConfig } from "../types/chat";
import type { DocumentItem } from "../types/documents";

const LENGTH_OPTIONS: { value: SummaryLength; label: string }[] = [
  { value: "short", label: "Short" },
  { value: "executive", label: "Executive" },
  { value: "detailed", label: "Detailed" },
];

export function SummarizePage() {
  const { pushToast } = useToast();

  const [config, setConfig] = useState<ChatConfig | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocId, setSelectedDocId] = useState("");
  const [length, setLength] = useState<SummaryLength>("executive");

  const [loadingDocs, setLoadingDocs] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [exportingFormat, setExportingFormat] = useState<
    "pdf" | "docx" | null
  >(null);
  const [summary, setSummary] = useState<DocumentSummaryResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    setLoadingDocs(true);
    setError(null);
    try {
      const [cfg, docsRes] = await Promise.all([
        getChatConfig(),
        listDocuments({ status: "completed", page_size: 100 }),
      ]);
      setConfig(cfg);
      setDocuments(docsRes.items);
      if (docsRes.items.length > 0) {
        setSelectedDocId((prev) => prev || docsRes.items[0].id);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load indexed documents.",
      );
    } finally {
      setLoadingDocs(false);
    }
  }, []);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  async function handleSummarize(forceRefresh = false) {
    if (!selectedDocId) return;
    setGenerating(true);
    setError(null);
    try {
      const res = await summarizeDocument(selectedDocId, length, forceRefresh);
      setSummary(res);
      pushToast({
        tone: "success",
        title: res.cached ? "Loaded cached summary" : "Summary generated",
        description: `${res.document_name} (${res.length})`,
      });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to summarize document.",
      );
    } finally {
      setGenerating(false);
    }
  }

  async function handleExport(format: "pdf" | "docx") {
    if (!summary) return;
    setExportingFormat(format);
    try {
      await exportDocumentSummary(
        summary.document_id,
        summary.document_name,
        summary.length,
        format,
      );
      pushToast({
        tone: "success",
        title: `Exported ${format.toUpperCase()}`,
        description: summary.document_name,
      });
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Export failed",
        description: err instanceof Error ? err.message : "Unable to export.",
      });
    } finally {
      setExportingFormat(null);
    }
  }

  if (loadingDocs) {
    return <LoadingSkeleton lines={4} showHeader />;
  }

  return (
    <div className="space-y-section">
      {config && !config.llm_configured ? (
        <div
          role="status"
          className="flex items-start gap-3 rounded-lg border border-risk-medium-border bg-risk-medium-bg/50 p-4 shadow-sm"
        >
          <KeyRound
            className="mt-0.5 h-4 w-4 shrink-0 text-risk-medium"
            aria-hidden="true"
          />
          <p className="text-xs leading-relaxed text-ink-secondary">
            <span className="font-semibold text-ink-primary">
              LLM API Key Setup Required:
            </span>{" "}
            Configure <span className="font-mono">GEMINI_API_KEY</span> or{" "}
            <span className="font-mono">OPENAI_API_KEY</span> in{" "}
            <span className="font-mono">.env</span> to generate new summaries.
            Cached summaries remain viewable.
          </p>
        </div>
      ) : null}

      {documents.length === 0 ? (
        <EmptyState
          icon={<FileText className="h-6 w-6" aria-hidden="true" />}
          title="No indexed documents ready"
          description="Upload and complete background indexing on a PDF or DOCX contract before generating structured legal summaries."
          action={
            <Link
              to="/upload"
              className="rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground hover:bg-accent-hover"
            >
              Upload document
            </Link>
          }
        />
      ) : (
        <>
          <div className="flex flex-wrap items-end justify-between gap-4 rounded-lg border border-border bg-surface p-4 shadow-sm">
            <div className="flex min-w-[240px] flex-1 flex-wrap items-end gap-3">
              <div className="min-w-[220px] flex-1">
                <label
                  htmlFor="summarize-doc-select"
                  className="mb-1.5 block text-xs font-medium text-ink-secondary"
                >
                  Indexed Document
                </label>
                <select
                  id="summarize-doc-select"
                  value={selectedDocId}
                  onChange={(e) => {
                    setSelectedDocId(e.target.value);
                    setSummary(null);
                  }}
                  className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 text-xs font-medium text-ink-primary focus:border-accent focus:outline-none"
                >
                  {documents.map((doc) => (
                    <option key={doc.id} value={doc.id}>
                      {doc.original_filename}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <span className="mb-1.5 block text-xs font-medium text-ink-secondary">
                  Summary Length
                </span>
                <div className="inline-flex rounded-md border border-border bg-elevated p-0.5">
                  {LENGTH_OPTIONS.map((opt) => (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => {
                        setLength(opt.value);
                        setSummary(null);
                      }}
                      className={`rounded-sm px-3 py-1.5 text-xs font-medium transition-colors ${
                        length === opt.value
                          ? "bg-surface text-accent shadow-sm"
                          : "text-ink-secondary hover:text-ink-primary"
                      }`}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={generating || !selectedDocId}
                onClick={() => void handleSummarize(false)}
                className="inline-flex items-center gap-1.5 rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground shadow-sm hover:bg-accent-hover disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{generating ? "Summarizing..." : "Summarize"}</span>
              </button>

              {summary ? (
                <button
                  type="button"
                  disabled={generating}
                  onClick={() => void handleSummarize(true)}
                  title="Force regenerate summary"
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
              title="Summarization failed"
              message={error}
              onRetry={() => void handleSummarize(false)}
            />
          ) : null}

          {generating ? (
            <LoadingSkeleton lines={6} showHeader />
          ) : summary ? (
            <SummaryCard
              summary={summary}
              exportingFormat={exportingFormat}
              onExport={(fmt) => void handleExport(fmt)}
            />
          ) : (
            <EmptyState
              icon={<FileText className="h-6 w-6" aria-hidden="true" />}
              title="Select length and summarize"
              description="Produces a cached map-reduce summary covering section breakdowns, obligations, dates, parties, termination, payment, penalties, and confidentiality."
            />
          )}
        </>
      )}
    </div>
  );
}
