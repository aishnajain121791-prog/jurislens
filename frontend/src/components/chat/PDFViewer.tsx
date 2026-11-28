import { Download, ExternalLink, FileText, X } from "lucide-react";
import { downloadDocument } from "../../services/documentsApi";
import { getApiUrl } from "../../services/healthApi";
import type { CitationItem } from "../../types/chat";

export interface PDFViewerProps {
  citation: CitationItem | null;
  onClose: () => void;
}

export function PDFViewer({ citation, onClose }: PDFViewerProps) {
  if (!citation) return null;

  const isPdf = citation.document_name.toLowerCase().endsWith(".pdf");
  const inlineUrl = getApiUrl(
    `/api/documents/${citation.document_id}/download?inline=true#page=${citation.page_start}`,
  );

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Document viewer for ${citation.document_name}`}
      className="fixed inset-0 z-50 flex items-center justify-end bg-canvas/75 backdrop-blur-sm"
    >
      <div className="flex h-full w-full max-w-3xl flex-col border-l border-border bg-surface shadow-lg">
        <header className="flex items-center justify-between gap-3 border-b border-border px-5 py-3.5">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <FileText
                className="h-4 w-4 shrink-0 text-accent"
                aria-hidden="true"
              />
              <h2 className="truncate text-sm font-semibold text-ink-primary">
                {citation.document_name}
              </h2>
              <span className="shrink-0 rounded-full border border-border bg-elevated px-2 py-0.5 font-mono text-[11px] font-medium text-ink-secondary">
                Page {citation.page_start}
              </span>
            </div>
            {citation.section_heading ? (
              <p className="mt-0.5 truncate text-xs text-ink-secondary">
                {citation.section_heading}
              </p>
            ) : null}
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <a
              href={inlineUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 rounded-md border border-border bg-elevated px-2.5 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong"
            >
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              Open tab
            </a>
            <button
              type="button"
              onClick={() =>
                void downloadDocument(
                  citation.document_id,
                  citation.document_name,
                )
              }
              className="inline-flex items-center gap-1 rounded-md border border-border bg-elevated px-2.5 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Download
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close document viewer"
              className="rounded-md p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </header>

        <div className="border-b border-border bg-elevated px-5 py-3">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            Cited Excerpt (Page {citation.page_start})
          </p>
          <p className="mt-1 font-serif text-xs leading-relaxed text-ink-primary">
            {citation.excerpt}
          </p>
        </div>

        <div className="flex-1 bg-canvas">
          {isPdf ? (
            <iframe
              key={inlineUrl}
              title={`${citation.document_name} page ${citation.page_start}`}
              src={inlineUrl}
              className="h-full w-full border-0"
            />
          ) : (
            <div className="flex h-full flex-col items-center justify-center p-8 text-center">
              <p className="text-sm font-medium text-ink-primary">
                Inline page preview is available for PDF documents.
              </p>
              <p className="mt-1 text-xs text-ink-secondary">
                Use the Download button above to inspect the full DOCX file.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
