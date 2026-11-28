import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Check,
  Copy,
  Download,
  KeyRound,
  LayoutGrid,
  List,
  RefreshCw,
  Scale,
  Search,
} from "lucide-react";
import { ClauseCard } from "../components/analysis/ClauseCard";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/ui";
import { useToast } from "../hooks/useToast";
import {
  extractDocumentClauses,
  getDocumentClauses,
} from "../services/analysisApi";
import { getChatConfig } from "../services/chatApi";
import { listDocuments } from "../services/documentsApi";
import {
  CLAUSE_TYPE_LABELS,
  type ClauseExtractionResponse,
} from "../types/analysis";
import type { ChatConfig } from "../types/chat";
import type { DocumentItem } from "../types/documents";

function escapeCsvCell(value: string | number | boolean | null): string {
  const raw = value === null || value === undefined ? "" : String(value);
  return `"${raw.replace(/"/g, '""')}"`;
}

function triggerDownload(content: string, filename: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function ClausesPage() {
  const { pushToast } = useToast();

  const [config, setConfig] = useState<ChatConfig | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocId, setSelectedDocId] = useState("");

  const [loadingDocs, setLoadingDocs] = useState(true);
  const [extracting, setExtracting] = useState(false);
  const [result, setResult] = useState<ClauseExtractionResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [verifiedFilter, setVerifiedFilter] = useState<
    "all" | "verified" | "flagged"
  >("all");
  const [viewMode, setViewMode] = useState<"cards" | "table">("cards");
  const [copiedAll, setCopiedAll] = useState(false);

  const loadCachedClauses = useCallback(async (docId: string) => {
    try {
      const existing = await getDocumentClauses(docId);
      if (existing.total > 0) {
        setResult(existing);
      } else {
        setResult(null);
      }
    } catch {
      setResult(null);
    }
  }, []);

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
        const initialId = docsRes.items[0].id;
        setSelectedDocId((prev) => prev || initialId);
        await loadCachedClauses(initialId);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load indexed documents.",
      );
    } finally {
      setLoadingDocs(false);
    }
  }, [loadCachedClauses]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  async function handleExtract(forceRefresh = false) {
    if (!selectedDocId) return;
    setExtracting(true);
    setError(null);
    try {
      const res = await extractDocumentClauses(selectedDocId, forceRefresh);
      setResult(res);
      pushToast({
        tone: res.unverified_count > 0 ? "warning" : "success",
        title: res.cached ? "Loaded cached clauses" : "Clauses extracted",
        description: `${res.verified_count} verified, ${res.unverified_count} flagged.`,
      });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Clause extraction failed.",
      );
    } finally {
      setExtracting(false);
    }
  }

  const filteredClauses = useMemo(() => {
    const list = result?.clauses ?? [];
    const q = searchQuery.trim().toLowerCase();
    return list.filter((clause) => {
      if (typeFilter && clause.clause_type !== typeFilter) return false;
      if (verifiedFilter === "verified" && !clause.is_verified) return false;
      if (verifiedFilter === "flagged" && clause.is_verified) return false;
      if (!q) return true;
      return (
        clause.title.toLowerCase().includes(q) ||
        clause.excerpt.toLowerCase().includes(q) ||
        (clause.summary ?? "").toLowerCase().includes(q) ||
        (clause.section_heading ?? "").toLowerCase().includes(q)
      );
    });
  }, [result, searchQuery, typeFilter, verifiedFilter]);

  async function handleCopyAll() {
    if (filteredClauses.length === 0) return;
    const text = filteredClauses
      .map(
        (c) =>
          `[${CLAUSE_TYPE_LABELS[c.clause_type] ?? c.clause_type}] ${c.title} (Page ${c.page_number ?? "?"}, Chunk ${c.chunk_id ?? "N/A"}, ${c.is_verified ? "Verified" : "Flagged"})\n"${c.excerpt}"`,
      )
      .join("\n\n");
    await navigator.clipboard.writeText(text);
    setCopiedAll(true);
    window.setTimeout(() => setCopiedAll(false), 1800);
  }

  function handleExportCsv() {
    if (!result || filteredClauses.length === 0) return;
    const headers = [
      "clause_type",
      "title",
      "summary",
      "source_quote",
      "page_number",
      "chunk_id",
      "section_heading",
      "confidence",
      "is_verified",
      "verification_note",
    ];
    const rows = filteredClauses.map((c) =>
      [
        c.clause_type,
        c.title,
        c.summary,
        c.excerpt,
        c.page_number,
        c.chunk_id,
        c.section_heading,
        c.confidence,
        c.is_verified,
        c.verification_note,
      ]
        .map(escapeCsvCell)
        .join(","),
    );
    const csv = [headers.join(","), ...rows].join("\n");
    const stem = result.document_name.replace(/\.[^.]+$/, "");
    triggerDownload(csv, `${stem}_clauses.csv`, "text/csv;charset=utf-8");
  }

  function handleExportJson() {
    if (!result) return;
    const stem = result.document_name.replace(/\.[^.]+$/, "");
    triggerDownload(
      JSON.stringify(
        {
          document_id: result.document_id,
          document_name: result.document_name,
          total: filteredClauses.length,
          clauses: filteredClauses,
        },
        null,
        2,
      ),
      `${stem}_clauses.json`,
      "application/json;charset=utf-8",
    );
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
            <span className="font-mono">.env</span> to run clause extraction.
          </p>
        </div>
      ) : null}

      {documents.length === 0 ? (
        <EmptyState
          icon={<Scale className="h-6 w-6" aria-hidden="true" />}
          title="No indexed documents ready"
          description="Upload and complete background indexing on a PDF or DOCX contract to extract and verify legal clauses."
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
            <div className="min-w-[240px] flex-1">
              <label
                htmlFor="clauses-doc-select"
                className="mb-1.5 block text-xs font-medium text-ink-secondary"
              >
                Indexed Document
              </label>
              <select
                id="clauses-doc-select"
                value={selectedDocId}
                onChange={(e) => {
                  const id = e.target.value;
                  setSelectedDocId(id);
                  void loadCachedClauses(id);
                }}
                className="w-full max-w-md rounded-md border border-border-strong bg-elevated px-3 py-2 text-xs font-medium text-ink-primary focus:border-accent focus:outline-none"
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
                disabled={extracting || !selectedDocId}
                onClick={() => void handleExtract(false)}
                className="inline-flex items-center gap-1.5 rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground shadow-sm hover:bg-accent-hover disabled:opacity-50"
              >
                <Scale className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{extracting ? "Extracting..." : "Extract Clauses"}</span>
              </button>

              {result ? (
                <button
                  type="button"
                  disabled={extracting}
                  onClick={() => void handleExtract(true)}
                  className="inline-flex items-center gap-1.5 rounded-md border border-border bg-elevated px-3 py-2 text-xs font-medium text-ink-primary hover:border-border-strong disabled:opacity-50"
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Re-extract</span>
                </button>
              ) : null}
            </div>
          </div>

          {error ? (
            <ErrorState
              title="Clause extraction failed"
              message={error}
              onRetry={() => void handleExtract(false)}
            />
          ) : null}

          {extracting ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <LoadingSkeleton lines={4} />
              <LoadingSkeleton lines={4} />
            </div>
          ) : result ? (
            <>
              {/* Filter & Export Toolbar */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface p-4 shadow-sm">
                <div className="flex min-w-[220px] flex-1 flex-wrap items-center gap-2">
                  <div className="relative min-w-[180px] flex-1">
                    <Search
                      className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-ink-muted"
                      aria-hidden="true"
                    />
                    <input
                      type="search"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder="Search clauses or quotes..."
                      aria-label="Search extracted clauses"
                      className="w-full rounded-md border border-border-strong bg-elevated py-1.5 pl-8 pr-3 text-xs text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
                    />
                  </div>

                  <select
                    aria-label="Filter by clause category"
                    value={typeFilter}
                    onChange={(e) => setTypeFilter(e.target.value)}
                    className="rounded-md border border-border-strong bg-elevated px-2.5 py-1.5 text-xs font-medium text-ink-primary"
                  >
                    <option value="">All categories</option>
                    {Object.entries(CLAUSE_TYPE_LABELS).map(([key, label]) => (
                      <option key={key} value={key}>
                        {label}
                      </option>
                    ))}
                  </select>

                  <select
                    aria-label="Filter by quote verification"
                    value={verifiedFilter}
                    onChange={(e) =>
                      setVerifiedFilter(
                        e.target.value as "all" | "verified" | "flagged",
                      )
                    }
                    className="rounded-md border border-border-strong bg-elevated px-2.5 py-1.5 text-xs font-medium text-ink-primary"
                  >
                    <option value="all">
                      All ({result.total})
                    </option>
                    <option value="verified">
                      Verified ({result.verified_count})
                    </option>
                    <option value="flagged">
                      Flagged ({result.unverified_count})
                    </option>
                  </select>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={filteredClauses.length === 0}
                    onClick={() => void handleCopyAll()}
                    className="inline-flex items-center gap-1 rounded-md border border-border bg-elevated px-2.5 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong disabled:opacity-50"
                  >
                    {copiedAll ? (
                      <Check
                        className="h-3.5 w-3.5 text-risk-low"
                        aria-hidden="true"
                      />
                    ) : (
                      <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    <span>{copiedAll ? "Copied" : "Copy"}</span>
                  </button>

                  <button
                    type="button"
                    disabled={filteredClauses.length === 0}
                    onClick={handleExportCsv}
                    className="inline-flex items-center gap-1 rounded-md border border-border bg-elevated px-2.5 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong disabled:opacity-50"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>CSV</span>
                  </button>

                  <button
                    type="button"
                    disabled={filteredClauses.length === 0}
                    onClick={handleExportJson}
                    className="inline-flex items-center gap-1 rounded-md border border-border bg-elevated px-2.5 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong disabled:opacity-50"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>JSON</span>
                  </button>

                  <div className="inline-flex rounded-md border border-border bg-elevated p-0.5">
                    <button
                      type="button"
                      onClick={() => setViewMode("cards")}
                      aria-label="Card view"
                      className={`rounded-sm p-1 ${
                        viewMode === "cards"
                          ? "bg-surface text-accent shadow-sm"
                          : "text-ink-secondary"
                      }`}
                    >
                      <LayoutGrid className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setViewMode("table")}
                      aria-label="Table view"
                      className={`rounded-sm p-1 ${
                        viewMode === "table"
                          ? "bg-surface text-accent shadow-sm"
                          : "text-ink-secondary"
                      }`}
                    >
                      <List className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </div>
                </div>
              </div>

              {filteredClauses.length === 0 ? (
                <EmptyState
                  icon={<Scale className="h-6 w-6" aria-hidden="true" />}
                  title="No clauses match the active filters"
                  description="Clear search or category filters to inspect all extracted clauses."
                />
              ) : viewMode === "cards" ? (
                <div className="grid gap-4 md:grid-cols-2">
                  {filteredClauses.map((clause) => (
                    <ClauseCard key={clause.id} clause={clause} />
                  ))}
                </div>
              ) : (
                <div className="overflow-x-auto rounded-lg border border-border bg-surface shadow-sm">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-border bg-elevated uppercase text-ink-muted">
                      <tr>
                        <th className="px-4 py-3 font-medium">Category</th>
                        <th className="px-4 py-3 font-medium">Title</th>
                        <th className="px-4 py-3 font-medium">Source Quote</th>
                        <th className="px-4 py-3 font-medium">Page</th>
                        <th className="px-4 py-3 font-medium">Chunk ID</th>
                        <th className="px-4 py-3 font-medium">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {filteredClauses.map((clause) => (
                        <tr key={clause.id} className="hover:bg-elevated/40">
                          <td className="px-4 py-3 font-medium text-accent">
                            {CLAUSE_TYPE_LABELS[clause.clause_type] ??
                              clause.clause_type}
                          </td>
                          <td className="px-4 py-3 font-semibold text-ink-primary">
                            {clause.title}
                          </td>
                          <td className="max-w-md px-4 py-3 font-serif text-ink-secondary">
                            "{clause.excerpt}"
                          </td>
                          <td className="px-4 py-3 font-mono">
                            {clause.page_number ?? "—"}
                          </td>
                          <td className="px-4 py-3 font-mono text-ink-muted">
                            {clause.chunk_id
                              ? clause.chunk_id.slice(0, 8)
                              : "N/A"}
                          </td>
                          <td className="px-4 py-3">
                            <span
                              className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                                clause.is_verified
                                  ? "border-risk-low-border bg-risk-low-bg/50 text-risk-low"
                                  : "border-risk-high-border bg-risk-high-bg/50 text-risk-high"
                              }`}
                            >
                              {clause.is_verified ? "Verified" : "Flagged"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <p className="text-center text-xs text-ink-muted">
                Informational research assistant only — not legal advice.
              </p>
            </>
          ) : (
            <EmptyState
              icon={<Scale className="h-6 w-6" aria-hidden="true" />}
              title="Ready to extract clauses"
              description="Extracts 14 structured legal clause categories with verbatim source-quote verification, page numbers, and chunk IDs."
            />
          )}
        </>
      )}
    </div>
  );
}
