import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Search as SearchIcon } from "lucide-react";
import { CitationCard } from "../components/chat/CitationCard";
import { PDFViewer } from "../components/chat/PDFViewer";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/ui";
import { listDocuments } from "../services/documentsApi";
import { searchDocuments } from "../services/featuresApi";
import type { CitationItem } from "../types/chat";
import type { DocumentItem } from "../types/documents";
import type { SearchMode, SearchResponse } from "../types/features";

const MODES: { value: SearchMode; label: string }[] = [
  { value: "hybrid", label: "Hybrid (RRF)" },
  { value: "semantic", label: "Semantic" },
  { value: "keyword", label: "Keyword (BM25)" },
];

export function SearchPage() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<SearchMode>("hybrid");
  const [selectedDocId, setSelectedDocId] = useState("");
  const [fileType, setFileType] = useState<"" | "pdf" | "docx">("");
  const [sectionHeading, setSectionHeading] = useState("");

  const [searching, setSearching] = useState(false);
  const [response, setResponse] = useState<SearchResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeCitation, setActiveCitation] = useState<CitationItem | null>(
    null,
  );

  const loadDocs = useCallback(async () => {
    try {
      const docsRes = await listDocuments({ status: "completed", page_size: 100 });
      setDocuments(docsRes.items);
    } catch {
      setDocuments([]);
    }
  }, []);

  useEffect(() => {
    void loadDocs();
  }, [loadDocs]);

  async function handleSearch(event: FormEvent) {
    event.preventDefault();
    if (!query.trim()) return;
    setSearching(true);
    setError(null);
    try {
      const res = await searchDocuments({
        query: query.trim(),
        mode,
        document_ids: selectedDocId ? [selectedDocId] : null,
        file_type: fileType || null,
        section_heading: sectionHeading.trim() || null,
        top_k: 12,
      });
      setResponse(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setSearching(false);
    }
  }

  return (
    <div className="space-y-section">
      <form
        onSubmit={handleSearch}
        className="space-y-4 rounded-lg border border-border bg-surface p-4 shadow-sm"
      >
        <div className="flex flex-wrap gap-2">
          <div className="relative min-w-[240px] flex-1">
            <SearchIcon
              className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted"
              aria-hidden="true"
            />
            <input
              type="search"
              required
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search clauses, legal obligations, governing law, or defined terms..."
              aria-label="Search legal documents"
              className="w-full rounded-md border border-border-strong bg-elevated py-2 pl-9 pr-3 text-sm text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={searching || !query.trim()}
            className="rounded-md bg-accent px-5 py-2 text-xs font-medium text-accent-foreground shadow-sm hover:bg-accent-hover disabled:opacity-50"
          >
            {searching ? "Searching..." : "Search"}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-3 border-t border-border pt-3">
          <div className="inline-flex rounded-md border border-border bg-elevated p-0.5">
            {MODES.map((m) => (
              <button
                key={m.value}
                type="button"
                onClick={() => setMode(m.value)}
                className={`rounded-sm px-2.5 py-1 text-xs font-medium transition-colors ${
                  mode === m.value
                    ? "bg-surface text-accent shadow-sm"
                    : "text-ink-secondary hover:text-ink-primary"
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>

          <select
            aria-label="Filter by document"
            value={selectedDocId}
            onChange={(e) => setSelectedDocId(e.target.value)}
            className="rounded-md border border-border-strong bg-elevated px-2.5 py-1.5 text-xs text-ink-primary"
          >
            <option value="">All documents</option>
            {documents.map((doc) => (
              <option key={doc.id} value={doc.id}>
                {doc.original_filename}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by file type"
            value={fileType}
            onChange={(e) =>
              setFileType(e.target.value as "" | "pdf" | "docx")
            }
            className="rounded-md border border-border-strong bg-elevated px-2.5 py-1.5 text-xs text-ink-primary"
          >
            <option value="">All formats</option>
            <option value="pdf">PDF</option>
            <option value="docx">DOCX</option>
          </select>

          <input
            type="text"
            value={sectionHeading}
            onChange={(e) => setSectionHeading(e.target.value)}
            placeholder="Section heading filter..."
            aria-label="Filter by section heading"
            className="w-48 rounded-md border border-border-strong bg-elevated px-2.5 py-1.5 text-xs text-ink-primary placeholder:text-ink-muted"
          />
        </div>
      </form>

      {error ? (
        <ErrorState title="Search error" message={error} />
      ) : null}

      {searching ? (
        <div className="space-y-3">
          <LoadingSkeleton lines={3} />
          <LoadingSkeleton lines={3} />
        </div>
      ) : response ? (
        response.results.length === 0 ? (
          <EmptyState
            icon={<SearchIcon className="h-6 w-6" aria-hidden="true" />}
            title="No matching snippets found"
            description="Try broader legal terms, switch to Hybrid or Keyword mode, or clear section/document filters."
          />
        ) : (
          <div className="space-y-3">
            <p className="text-xs text-ink-secondary">
              Found <span className="font-semibold text-ink-primary">{response.total}</span>{" "}
              owner-scoped match{response.total === 1 ? "" : "es"} in{" "}
              <span className="font-mono">{response.mode}</span> mode.
            </p>

            {response.results.map((item, idx) => (
              <div
                key={item.chunk_id}
                className="space-y-2 rounded-lg border border-border bg-surface p-4 shadow-sm"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-ink-primary">
                    {item.document_name}
                    {item.section_heading ? ` · ${item.section_heading}` : ""}
                  </span>
                  <span className="rounded-full border border-border bg-elevated px-2.5 py-0.5 font-mono text-[11px] font-medium text-accent">
                    Score {Math.round(item.relevance_score * 100)}%
                  </span>
                </div>

                <p className="font-serif text-xs leading-relaxed text-ink-secondary">
                  {item.snippet}
                </p>

                <CitationCard
                  citation={item.citation}
                  index={idx}
                  onSelect={setActiveCitation}
                />
              </div>
            ))}
          </div>
        )
      ) : (
        <EmptyState
          icon={<SearchIcon className="h-6 w-6" aria-hidden="true" />}
          title="Search your encrypted document index"
          description="Supports semantic vector search (FAISS), exact legal keyword search (BM25), or hybrid Reciprocal Rank Fusion."
        />
      )}

      <PDFViewer
        citation={activeCitation}
        onClose={() => setActiveCitation(null)}
      />

      <p className="text-center text-xs text-ink-muted">
        Informational research assistant only — not legal advice.
      </p>
    </div>
  );
}
