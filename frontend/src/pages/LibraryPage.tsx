import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  FolderOpen,
  LayoutGrid,
  List,
  Pencil,
  RefreshCw,
  Search,
  ShieldCheck,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import { PIIRedactionModal } from "../components/documents/PIIRedactionModal";
import { ProcessingStatus } from "../components/documents/ProcessingStatus";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/ui";
import { useToast } from "../hooks/useToast";
import {
  deleteDocument,
  downloadDocument,
  listDocuments,
  renameDocument,
  reprocessDocument,
} from "../services/documentsApi";
import type {
  DocumentFileTypeFilter,
  DocumentItem,
  DocumentSortField,
  SortOrder,
} from "../types/documents";

const PAGE_SIZE = 9;

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getFileTypeBadge(contentType: string): "PDF" | "DOCX" {
  return contentType === "application/pdf" ? "PDF" : "DOCX";
}

export function LibraryPage() {
  const { pushToast } = useToast();

  const [viewMode, setViewMode] = useState<"grid" | "list">("grid");
  const [searchInput, setSearchInput] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [fileType, setFileType] = useState<DocumentFileTypeFilter>("");
  const [sortBy, setSortBy] = useState<DocumentSortField>("created_at");
  const [sortOrder, setSortOrder] = useState<SortOrder>("desc");
  const [page, setPage] = useState(1);

  const [items, setItems] = useState<DocumentItem[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [piiDoc, setPiiDoc] = useState<DocumentItem | null>(null);
  const [reprocessCounts, setReprocessCounts] = useState<Record<string, number>>(
    {},
  );

  const loadDocuments = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listDocuments({
        search: searchQuery || undefined,
        file_type: fileType || undefined,
        sort_by: sortBy,
        sort_order: sortOrder,
        page,
        page_size: PAGE_SIZE,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load documents.",
      );
    } finally {
      setLoading(false);
    }
  }, [fileType, page, searchQuery, sortBy, sortOrder]);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  function handleSearchSubmit(event: FormEvent) {
    event.preventDefault();
    setPage(1);
    setSearchQuery(searchInput.trim());
  }

  function handleSortSelect(value: string) {
    const [field, order] = value.split(":") as [DocumentSortField, SortOrder];
    setSortBy(field);
    setSortOrder(order);
    setPage(1);
  }

  async function handleRenameSubmit(doc: DocumentItem) {
    if (!renameValue.trim()) return;
    setBusyId(doc.id);
    try {
      const updated = await renameDocument(doc.id, renameValue.trim());
      setItems((prev) =>
        prev.map((item) => (item.id === doc.id ? updated : item)),
      );
      setEditingId(null);
      pushToast({
        tone: "success",
        title: "Document renamed",
        description: updated.original_filename,
      });
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Rename failed",
        description: err instanceof Error ? err.message : "Could not rename.",
      });
    } finally {
      setBusyId(null);
    }
  }

  async function handleDelete(doc: DocumentItem) {
    setBusyId(doc.id);
    try {
      await deleteDocument(doc.id);
      setConfirmDeleteId(null);
      pushToast({
        tone: "info",
        title: "Document deleted",
        description: `${doc.original_filename} and its encrypted storage were removed.`,
      });
      if (items.length === 1 && page > 1) {
        setPage((p) => p - 1);
      } else {
        await loadDocuments();
      }
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Delete failed",
        description: err instanceof Error ? err.message : "Could not delete.",
      });
    } finally {
      setBusyId(null);
    }
  }

  async function handleDownload(doc: DocumentItem) {
    setBusyId(doc.id);
    try {
      await downloadDocument(doc.id, doc.original_filename);
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Download failed",
        description: err instanceof Error ? err.message : "Could not download.",
      });
    } finally {
      setBusyId(null);
    }
  }

  async function handleReprocess(doc: DocumentItem) {
    setBusyId(doc.id);
    try {
      const next = await reprocessDocument(doc.id);
      setItems((prev) =>
        prev.map((item) =>
          item.id === doc.id ? { ...item, status: next.document_status } : item,
        ),
      );
      setReprocessCounts((prev) => ({
        ...prev,
        [doc.id]: (prev[doc.id] ?? 0) + 1,
      }));
      pushToast({
        tone: "info",
        title: "Reprocessing started",
        description: `${doc.original_filename} queued for re-indexing.`,
      });
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Reprocess failed",
        description: err instanceof Error ? err.message : "Could not reprocess.",
      });
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="space-y-section">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface p-4 shadow-sm">
        <form
          onSubmit={handleSearchSubmit}
          className="flex min-w-[220px] flex-1 items-center gap-2"
        >
          <div className="relative flex-1">
            <Search
              className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchInput}
              onChange={(e) => {
                setSearchInput(e.target.value);
                if (!e.target.value.trim() && searchQuery) {
                  setPage(1);
                  setSearchQuery("");
                }
              }}
              placeholder="Search documents by filename..."
              className="w-full rounded-md border border-border-strong bg-elevated py-2 pl-9 pr-3 text-sm text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="rounded-md border border-border bg-elevated px-3 py-2 text-xs font-medium text-ink-primary hover:border-border-strong"
          >
            Search
          </button>
        </form>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by file type"
            value={fileType}
            onChange={(e) => {
              setFileType(e.target.value as DocumentFileTypeFilter);
              setPage(1);
            }}
            className="rounded-md border border-border-strong bg-elevated px-2.5 py-2 text-xs font-medium text-ink-primary focus:border-accent focus:outline-none"
          >
            <option value="">All types</option>
            <option value="pdf">PDF only</option>
            <option value="docx">DOCX only</option>
          </select>

          <select
            aria-label="Sort documents"
            value={`${sortBy}:${sortOrder}`}
            onChange={(e) => handleSortSelect(e.target.value)}
            className="rounded-md border border-border-strong bg-elevated px-2.5 py-2 text-xs font-medium text-ink-primary focus:border-accent focus:outline-none"
          >
            <option value="created_at:desc">Newest first</option>
            <option value="created_at:asc">Oldest first</option>
            <option value="original_filename:asc">Name (A–Z)</option>
            <option value="original_filename:desc">Name (Z–A)</option>
            <option value="file_size_bytes:desc">Largest first</option>
            <option value="file_size_bytes:asc">Smallest first</option>
          </select>

          <div className="inline-flex rounded-md border border-border bg-elevated p-0.5">
            <button
              type="button"
              onClick={() => setViewMode("grid")}
              aria-label="Grid view"
              className={`rounded-sm p-1.5 transition-colors ${
                viewMode === "grid"
                  ? "bg-surface text-accent shadow-sm"
                  : "text-ink-secondary hover:text-ink-primary"
              }`}
            >
              <LayoutGrid className="h-4 w-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={() => setViewMode("list")}
              aria-label="List view"
              className={`rounded-sm p-1.5 transition-colors ${
                viewMode === "list"
                  ? "bg-surface text-accent shadow-sm"
                  : "text-ink-secondary hover:text-ink-primary"
              }`}
            >
              <List className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          <Link
            to="/upload"
            className="inline-flex items-center gap-1.5 rounded-md bg-accent px-3 py-2 text-xs font-medium text-accent-foreground shadow-sm hover:bg-accent-hover"
          >
            <UploadCloud className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Upload</span>
          </Link>
        </div>
      </div>

      {/* Content */}
      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <LoadingSkeleton lines={3} />
          <LoadingSkeleton lines={3} />
          <LoadingSkeleton lines={3} />
        </div>
      ) : error ? (
        <ErrorState
          title="Could not load library"
          message={error}
          onRetry={() => void loadDocuments()}
        />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<FolderOpen className="h-6 w-6" aria-hidden="true" />}
          title={
            searchQuery || fileType
              ? "No matching documents"
              : "Your legal library is empty"
          }
          description={
            searchQuery || fileType
              ? "Try clearing your search query or file type filter."
              : "Upload PDF or DOCX contracts to store them encrypted at rest and prepare them for analysis."
          }
          action={
            searchQuery || fileType ? (
              <button
                type="button"
                onClick={() => {
                  setSearchInput("");
                  setSearchQuery("");
                  setFileType("");
                  setPage(1);
                }}
                className="rounded-md border border-border-strong bg-elevated px-4 py-2 text-xs font-medium text-ink-primary"
              >
                Clear filters
              </button>
            ) : (
              <Link
                to="/upload"
                className="inline-flex items-center gap-1.5 rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground shadow-sm hover:bg-accent-hover"
              >
                <UploadCloud className="h-3.5 w-3.5" aria-hidden="true" />
                Upload documents
              </Link>
            )
          }
        />
      ) : viewMode === "grid" ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((doc) => {
            const isEditing = editingId === doc.id;
            const isConfirmingDelete = confirmDeleteId === doc.id;
            return (
              <div
                key={doc.id}
                className="flex flex-col justify-between rounded-lg border border-border bg-surface p-card shadow-sm"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent-subtle text-accent">
                      <FileText className="h-4 w-4" aria-hidden="true" />
                    </div>
                    <span className="rounded-full border border-border bg-elevated px-2 py-0.5 font-mono text-[11px] font-medium text-ink-secondary">
                      {getFileTypeBadge(doc.content_type)}
                    </span>
                  </div>

                  {isEditing ? (
                    <div className="mt-3 flex items-center gap-1.5">
                      <input
                        type="text"
                        value={renameValue}
                        onChange={(e) => setRenameValue(e.target.value)}
                        aria-label="New document filename"
                        className="min-w-0 flex-1 rounded-sm border border-border-strong bg-elevated px-2 py-1 text-xs text-ink-primary focus:border-accent focus:outline-none"
                      />
                      <button
                        type="button"
                        disabled={busyId === doc.id}
                        onClick={() => void handleRenameSubmit(doc)}
                        aria-label="Save filename"
                        className="rounded-sm bg-accent p-1 text-accent-foreground"
                      >
                        <Check className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        aria-label="Cancel rename"
                        className="rounded-sm border border-border p-1 text-ink-secondary"
                      >
                        <X className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    </div>
                  ) : (
                    <h3 className="mt-3 truncate text-sm font-semibold text-ink-primary">
                      {doc.original_filename}
                    </h3>
                  )}

                  <p className="mt-1 text-xs text-ink-secondary">
                    {formatBytes(doc.file_size_bytes)}
                    {doc.page_count ? ` · ${doc.page_count} pages` : ""}
                  </p>
                  <div className="mt-2">
                    <ProcessingStatus
                      documentId={doc.id}
                      initialStatus={doc.status}
                      refreshNonce={reprocessCounts[doc.id] ?? 0}
                      compact
                      onStatusChange={(next) => {
                        setItems((prev) =>
                          prev.map((item) =>
                            item.id === doc.id
                              ? { ...item, status: next.document_status }
                              : item,
                          ),
                        );
                      }}
                    />
                  </div>
                  <p className="mt-1.5 font-mono text-[11px] text-ink-muted">
                    {new Date(doc.created_at).toLocaleDateString()}
                  </p>
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-border pt-3">
                  {isConfirmingDelete ? (
                    <div className="flex w-full items-center justify-between gap-2">
                      <span className="text-xs font-medium text-risk-high">
                        Delete permanently?
                      </span>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          disabled={busyId === doc.id}
                          onClick={() => void handleDelete(doc)}
                          className="rounded-sm border border-risk-high-border bg-risk-high-bg/60 px-2 py-1 text-xs font-medium text-risk-high"
                        >
                          Confirm
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(null)}
                          className="rounded-sm border border-border px-2 py-1 text-xs text-ink-secondary"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <>
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingId(doc.id);
                            setRenameValue(doc.original_filename);
                          }}
                          aria-label={`Rename ${doc.original_filename}`}
                          className="rounded-sm p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary"
                        >
                          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          disabled={busyId === doc.id}
                          onClick={() => void handleDownload(doc)}
                          aria-label={`Download ${doc.original_filename}`}
                          className="rounded-sm p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary"
                        >
                          <Download className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          disabled={busyId === doc.id}
                          onClick={() => void handleReprocess(doc)}
                          aria-label={`Reprocess ${doc.original_filename}`}
                          title="Reprocess document"
                          className="rounded-sm p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary"
                        >
                          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setPiiDoc(doc)}
                          aria-label={`Scan PII for ${doc.original_filename}`}
                          title="PII detection & redaction copy"
                          className="rounded-sm p-1.5 text-ink-secondary hover:bg-elevated hover:text-accent"
                        >
                          <ShieldCheck
                            className="h-3.5 w-3.5"
                            aria-hidden="true"
                          />
                        </button>
                      </div>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(doc.id)}
                        aria-label={`Delete ${doc.original_filename}`}
                        className="rounded-sm p-1.5 text-ink-muted hover:bg-risk-high-bg/40 hover:text-risk-high"
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    </>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-border bg-surface shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-border bg-elevated text-xs uppercase text-ink-muted">
              <tr>
                <th className="px-4 py-3 font-medium">Document</th>
                <th className="px-4 py-3 font-medium">Type</th>
                <th className="px-4 py-3 font-medium">Size</th>
                <th className="px-4 py-3 font-medium">Pages</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Uploaded</th>
                <th className="px-4 py-3 text-right font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {items.map((doc) => (
                <tr key={doc.id} className="hover:bg-elevated/40">
                  <td className="max-w-xs px-4 py-3 font-medium text-ink-primary">
                    {editingId === doc.id ? (
                      <div className="flex items-center gap-1.5">
                        <input
                          type="text"
                          value={renameValue}
                          onChange={(e) => setRenameValue(e.target.value)}
                          className="w-full rounded-sm border border-border-strong bg-elevated px-2 py-1 text-xs text-ink-primary"
                        />
                        <button
                          type="button"
                          onClick={() => void handleRenameSubmit(doc)}
                          className="rounded-sm bg-accent p-1 text-accent-foreground"
                        >
                          <Check className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingId(null)}
                          className="rounded-sm border border-border p-1 text-ink-secondary"
                        >
                          <X className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </div>
                    ) : (
                      <span className="block truncate">
                        {doc.original_filename}
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-ink-secondary">
                    {getFileTypeBadge(doc.content_type)}
                  </td>
                  <td className="px-4 py-3 text-xs text-ink-secondary">
                    {formatBytes(doc.file_size_bytes)}
                  </td>
                  <td className="px-4 py-3 text-xs text-ink-secondary">
                    {doc.page_count ?? "—"}
                  </td>
                  <td className="px-4 py-3">
                    <ProcessingStatus
                      documentId={doc.id}
                      initialStatus={doc.status}
                      refreshNonce={reprocessCounts[doc.id] ?? 0}
                      compact
                    />
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-ink-muted">
                    {new Date(doc.created_at).toLocaleDateString()}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => {
                          setEditingId(doc.id);
                          setRenameValue(doc.original_filename);
                        }}
                        aria-label={`Rename ${doc.original_filename}`}
                        className="rounded-sm p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary"
                      >
                        <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDownload(doc)}
                        aria-label={`Download ${doc.original_filename}`}
                        className="rounded-sm p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary"
                      >
                        <Download className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleReprocess(doc)}
                        aria-label={`Reprocess ${doc.original_filename}`}
                        className="rounded-sm p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary"
                      >
                        <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setPiiDoc(doc)}
                        aria-label={`Scan PII for ${doc.original_filename}`}
                        title="PII detection & redaction copy"
                        className="rounded-sm p-1.5 text-ink-secondary hover:bg-elevated hover:text-accent"
                      >
                        <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDelete(doc)}
                        aria-label={`Delete ${doc.original_filename}`}
                        className="rounded-sm p-1.5 text-ink-muted hover:bg-risk-high-bg/40 hover:text-risk-high"
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
      {total > 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface px-4 py-3 text-xs text-ink-secondary">
          <span>
            Showing {items.length} of {total} documents
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="inline-flex items-center gap-1 rounded-md border border-border bg-elevated px-2.5 py-1 font-medium text-ink-primary disabled:opacity-50"
            >
              <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
              Previous
            </button>
            <span className="font-mono">
              Page {page} / {totalPages}
            </span>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="inline-flex items-center gap-1 rounded-md border border-border bg-elevated px-2.5 py-1 font-medium text-ink-primary disabled:opacity-50"
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      ) : null}

      <p className="text-center text-xs text-ink-muted">
        Informational research assistant only — not legal advice.
      </p>

      <PIIRedactionModal
        document={piiDoc}
        onClose={() => setPiiDoc(null)}
        onRedactedCreated={() => void loadDocuments()}
      />
    </div>
  );
}
