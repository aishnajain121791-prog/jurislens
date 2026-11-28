import { ExternalLink, FileText, ShieldAlert } from "lucide-react";
import type { CitationItem } from "../../types/chat";

export interface CitationCardProps {
  citation: CitationItem;
  index: number;
  onSelect: (citation: CitationItem) => void;
}

export function CitationCard({ citation, index, onSelect }: CitationCardProps) {
  const pageLabel =
    citation.page_start === citation.page_end
      ? `Page ${citation.page_start}`
      : `Pages ${citation.page_start}–${citation.page_end}`;

  return (
    <button
      type="button"
      onClick={() => onSelect(citation)}
      className="group flex w-full flex-col rounded-md border border-border bg-elevated p-3 text-left transition-colors hover:border-accent hover:bg-surface"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-accent-subtle font-mono text-[11px] font-semibold text-accent">
            {index + 1}
          </span>
          <FileText
            className="h-3.5 w-3.5 shrink-0 text-ink-secondary"
            aria-hidden="true"
          />
          <span className="truncate text-xs font-semibold text-ink-primary">
            {citation.document_name}
          </span>
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          <span className="rounded-full border border-border bg-surface px-2 py-0.5 font-mono text-[10px] font-medium text-ink-secondary">
            {pageLabel}
          </span>
          <ExternalLink
            className="h-3 w-3 text-ink-muted transition-colors group-hover:text-accent"
            aria-hidden="true"
          />
        </div>
      </div>

      {citation.section_heading ? (
        <p className="mt-1.5 truncate text-[11px] font-medium text-accent">
          {citation.section_heading}
        </p>
      ) : null}

      <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-ink-secondary">
        {citation.excerpt}
      </p>

      {citation.injection_flagged ? (
        <span className="mt-2 inline-flex items-center gap-1 self-start rounded-full border border-risk-medium-border bg-risk-medium-bg/50 px-2 py-0.5 text-[10px] font-medium text-risk-medium">
          <ShieldAlert className="h-3 w-3" aria-hidden="true" />
          Untrusted directive neutralized
        </span>
      ) : null}
    </button>
  );
}
