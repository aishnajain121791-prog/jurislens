import { useState } from "react";
import { AlertTriangle, Check, CheckCircle2, Copy } from "lucide-react";
import {
  CLAUSE_TYPE_LABELS,
  type ExtractedClauseItem,
} from "../../types/analysis";

export interface ClauseCardProps {
  clause: ExtractedClauseItem;
}

export function ClauseCard({ clause }: ClauseCardProps) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    const text = [
      `[${CLAUSE_TYPE_LABELS[clause.clause_type] ?? clause.clause_type}] ${clause.title}`,
      clause.summary ? `Summary: ${clause.summary}` : "",
      `Quote (Page ${clause.page_number ?? "?"}, Chunk ${clause.chunk_id ?? "N/A"}): "${clause.excerpt}"`,
    ]
      .filter(Boolean)
      .join("\n");
    await navigator.clipboard.writeText(text);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  }

  return (
    <article className="flex flex-col justify-between rounded-lg border border-border bg-surface p-5 shadow-sm">
      <div>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-accent-subtle px-2.5 py-0.5 text-[11px] font-semibold text-accent">
              {CLAUSE_TYPE_LABELS[clause.clause_type] ?? clause.clause_type}
            </span>

            {clause.is_verified ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-risk-low-border bg-risk-low-bg/50 px-2 py-0.5 text-[10px] font-medium text-risk-low">
                <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                Verified quote
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full border border-risk-high-border bg-risk-high-bg/50 px-2 py-0.5 text-[10px] font-medium text-risk-high">
                <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                Flagged: Unverifiable
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={() => void handleCopy()}
            aria-label={`Copy clause ${clause.title}`}
            className="inline-flex items-center gap-1 rounded-sm border border-border bg-elevated px-2 py-1 text-[11px] font-medium text-ink-secondary hover:text-ink-primary"
          >
            {copied ? (
              <Check className="h-3 w-3 text-risk-low" aria-hidden="true" />
            ) : (
              <Copy className="h-3 w-3" aria-hidden="true" />
            )}
            <span>{copied ? "Copied" : "Copy"}</span>
          </button>
        </div>

        <h3 className="mt-3 text-sm font-semibold text-ink-primary">
          {clause.title}
        </h3>

        {clause.summary ? (
          <p className="mt-1 text-xs leading-relaxed text-ink-secondary">
            {clause.summary}
          </p>
        ) : null}

        <blockquote className="mt-3 rounded-md border border-border bg-elevated p-3 font-serif text-xs leading-relaxed text-ink-primary">
          "{clause.excerpt}"
        </blockquote>

        {!clause.is_verified && clause.verification_note ? (
          <p className="mt-2 text-xs text-risk-high">
            {clause.verification_note}
          </p>
        ) : null}
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2.5 font-mono text-[10px] text-ink-muted">
        <span>
          Page {clause.page_number ?? "—"}
          {clause.section_heading ? ` · ${clause.section_heading}` : ""}
        </span>
        <span>
          Chunk: {clause.chunk_id ? clause.chunk_id.slice(0, 8) : "N/A"}
          {clause.confidence !== null
            ? ` · ${Math.round(clause.confidence * 100)}%`
            : ""}
        </span>
      </div>
    </article>
  );
}
