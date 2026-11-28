import { useState } from "react";
import { Check, Copy, Download, FileText } from "lucide-react";
import type { DocumentSummaryResponse } from "../../types/analysis";

export interface SummaryCardProps {
  summary: DocumentSummaryResponse;
  exportingFormat: "pdf" | "docx" | null;
  onExport: (format: "pdf" | "docx") => void;
}

export function SummaryCard({
  summary,
  exportingFormat,
  onExport,
}: SummaryCardProps) {
  const [copied, setCopied] = useState(false);
  const { data } = summary;

  async function handleCopy() {
    const lines = [
      `Legal Summary: ${summary.document_name} (${summary.length})`,
      "",
      `Overview:\n${data.overview}`,
      "",
      `Parties:\n${data.parties.join("; ") || "Not specified"}`,
      `Important Dates:\n${data.important_dates.join("; ") || "Not specified"}`,
      `Key Obligations:\n${data.key_obligations.map((o) => `- ${o}`).join("\n") || "Not specified"}`,
      `Termination: ${data.termination}`,
      `Payment: ${data.payment}`,
      `Penalties: ${data.penalties}`,
      `Confidentiality: ${data.confidentiality}`,
    ].join("\n");
    await navigator.clipboard.writeText(lines);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  }

  return (
    <article className="space-y-5 rounded-xl border border-border bg-surface p-6 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-4">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-accent-subtle text-accent">
            <FileText className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-semibold text-ink-primary">
                {summary.document_name}
              </h2>
              <span className="rounded-full border border-border bg-elevated px-2.5 py-0.5 text-[11px] font-medium capitalize text-ink-secondary">
                {summary.length}
              </span>
              {summary.cached ? (
                <span className="rounded-full border border-risk-low-border bg-risk-low-bg/50 px-2 py-0.5 text-[11px] font-medium text-risk-low">
                  Cached
                </span>
              ) : null}
            </div>
            <p className="mt-0.5 font-mono text-[11px] text-ink-muted">
              Model: {summary.model_name} · Updated{" "}
              {new Date(summary.updated_at).toLocaleString()}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleCopy()}
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-elevated px-3 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong"
          >
            {copied ? (
              <Check className="h-3.5 w-3.5 text-risk-low" aria-hidden="true" />
            ) : (
              <Copy className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>{copied ? "Copied" : "Copy"}</span>
          </button>

          <button
            type="button"
            disabled={exportingFormat !== null}
            onClick={() => onExport("pdf")}
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-elevated px-3 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            <span>
              {exportingFormat === "pdf" ? "Exporting..." : "Export PDF"}
            </span>
          </button>

          <button
            type="button"
            disabled={exportingFormat !== null}
            onClick={() => onExport("docx")}
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-elevated px-3 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            <span>
              {exportingFormat === "docx" ? "Exporting..." : "Export DOCX"}
            </span>
          </button>
        </div>
      </div>

      {/* Overview */}
      <section>
        <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
          Overview
        </h3>
        <p className="mt-1.5 whitespace-pre-wrap text-sm leading-relaxed text-ink-primary">
          {data.overview}
        </p>
      </section>

      {/* Parties, Dates & Obligations */}
      <div className="grid gap-4 md:grid-cols-3">
        <section className="rounded-lg border border-border bg-elevated p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
            Parties
          </h3>
          {data.parties.length > 0 ? (
            <ul className="mt-2 list-disc space-y-1 pl-4 text-xs leading-relaxed text-ink-primary">
              {data.parties.map((party, idx) => (
                <li key={idx}>{party}</li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-xs text-ink-muted">Not specified.</p>
          )}
        </section>

        <section className="rounded-lg border border-border bg-elevated p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
            Important Dates
          </h3>
          {data.important_dates.length > 0 ? (
            <ul className="mt-2 list-disc space-y-1 pl-4 text-xs leading-relaxed text-ink-primary">
              {data.important_dates.map((dt, idx) => (
                <li key={idx}>{dt}</li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-xs text-ink-muted">Not specified.</p>
          )}
        </section>

        <section className="rounded-lg border border-border bg-elevated p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
            Key Obligations
          </h3>
          {data.key_obligations.length > 0 ? (
            <ul className="mt-2 list-disc space-y-1 pl-4 text-xs leading-relaxed text-ink-primary">
              {data.key_obligations.map((obl, idx) => (
                <li key={idx}>{obl}</li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-xs text-ink-muted">Not specified.</p>
          )}
        </section>
      </div>

      {/* Commercial & Legal Terms */}
      <div className="grid gap-4 sm:grid-cols-2">
        {[
          { label: "Termination", value: data.termination },
          { label: "Payment", value: data.payment },
          { label: "Penalties", value: data.penalties },
          { label: "Confidentiality", value: data.confidentiality },
        ].map((term) => (
          <section
            key={term.label}
            className="rounded-lg border border-border bg-elevated p-4"
          >
            <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
              {term.label}
            </h3>
            <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">
              {term.value || "Not specified in document."}
            </p>
          </section>
        ))}
      </div>

      {/* Section-wise Summary */}
      {data.section_summaries.length > 0 ? (
        <section>
          <h3 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-ink-muted">
            Section-by-Section Summary
          </h3>
          <div className="space-y-2.5">
            {data.section_summaries.map((sec, idx) => (
              <div
                key={`${sec.section_heading}-${idx}`}
                className="rounded-lg border border-border bg-elevated p-3.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-semibold text-ink-primary">
                    {sec.section_heading}
                  </p>
                  <span className="rounded-full border border-border bg-surface px-2 py-0.5 font-mono text-[10px] text-ink-secondary">
                    pp. {sec.page_start}–{sec.page_end}
                  </span>
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">
                  {sec.summary}
                </p>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      <p className="border-t border-border pt-3 text-xs text-ink-muted">
        Informational research assistant only — not legal advice.
      </p>
    </article>
  );
}
