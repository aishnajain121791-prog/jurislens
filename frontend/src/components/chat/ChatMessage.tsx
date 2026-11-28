import {
  AlertTriangle,
  Check,
  Copy,
  RefreshCw,
  ShieldAlert,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import { useState } from "react";
import type {
  ChatMessageItem,
  CitationItem,
  MessageFeedback,
} from "../../types/chat";
import { CitationCard } from "./CitationCard";

export interface ChatMessageProps {
  message: ChatMessageItem;
  isStreaming?: boolean;
  onSelectCitation: (citation: CitationItem) => void;
  onRegenerate?: (messageId: string) => void;
  onFeedback?: (messageId: string, feedback: MessageFeedback) => void;
}

export function ChatMessage({
  message,
  isStreaming = false,
  onSelectCitation,
  onRegenerate,
  onFeedback,
}: ChatMessageProps) {
  const [copied, setCopied] = useState(false);

  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-2xl rounded-xl rounded-br-xs bg-accent px-4 py-3 text-sm text-accent-foreground shadow-sm">
          <p className="whitespace-pre-wrap leading-relaxed">
            {message.content}
          </p>
        </div>
      </div>
    );
  }

  const structured = message.structured_json;
  const citations = message.citations_json ?? [];

  async function handleCopy() {
    await navigator.clipboard.writeText(message.content);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  }

  function handleFeedbackClick(next: "up" | "down") {
    if (!onFeedback) return;
    const toggled = message.feedback === next ? null : next;
    onFeedback(message.id, toggled);
  }

  return (
    <article className="rounded-xl border border-border bg-surface p-5 shadow-sm">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-accent">
            JurisLens Research
          </span>
          {structured ? (
            <span className="rounded-full border border-border bg-elevated px-2 py-0.5 font-mono text-[10px] text-ink-secondary">
              Confidence {Math.round(structured.confidence_score * 100)}%
            </span>
          ) : null}
          {structured?.injection_flagged ? (
            <span className="inline-flex items-center gap-1 rounded-full border border-risk-medium-border bg-risk-medium-bg/50 px-2 py-0.5 text-[10px] font-medium text-risk-medium">
              <ShieldAlert className="h-3 w-3" aria-hidden="true" />
              Untrusted directive neutralized
            </span>
          ) : null}
        </div>

        {!isStreaming ? (
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => void handleCopy()}
              aria-label="Copy answer"
              title="Copy answer"
              className="rounded-sm p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary"
            >
              {copied ? (
                <Check className="h-3.5 w-3.5 text-risk-low" aria-hidden="true" />
              ) : (
                <Copy className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </button>

            {onRegenerate ? (
              <button
                type="button"
                onClick={() => onRegenerate(message.id)}
                aria-label="Regenerate answer"
                title="Regenerate answer"
                className="rounded-sm p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            ) : null}

            {onFeedback ? (
              <>
                <button
                  type="button"
                  onClick={() => handleFeedbackClick("up")}
                  aria-label="Thumbs up"
                  aria-pressed={message.feedback === "up"}
                  className={`rounded-sm p-1.5 transition-colors ${
                    message.feedback === "up"
                      ? "bg-risk-low-bg/60 text-risk-low"
                      : "text-ink-secondary hover:bg-elevated hover:text-ink-primary"
                  }`}
                >
                  <ThumbsUp className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  onClick={() => handleFeedbackClick("down")}
                  aria-label="Thumbs down"
                  aria-pressed={message.feedback === "down"}
                  className={`rounded-sm p-1.5 transition-colors ${
                    message.feedback === "down"
                      ? "bg-risk-high-bg/60 text-risk-high"
                      : "text-ink-secondary hover:bg-elevated hover:text-ink-primary"
                  }`}
                >
                  <ThumbsDown className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </>
            ) : null}
          </div>
        ) : null}
      </div>

      {structured ? (
        <div className="space-y-4">
          <div>
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
              Direct Answer
            </h3>
            <p className="mt-1 whitespace-pre-wrap text-sm font-medium leading-relaxed text-ink-primary">
              {structured.direct_answer}
            </p>
          </div>

          {structured.explanation ? (
            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                Explanation
              </h3>
              <p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-ink-secondary">
                {structured.explanation}
              </p>
            </div>
          ) : null}

          {structured.relevant_clause_text ? (
            <div className="rounded-md border border-border bg-elevated p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Relevant Clause Text
                </h3>
                {structured.clause_verified ? (
                  <span className="rounded-full border border-risk-low-border bg-risk-low-bg/50 px-2 py-0.5 text-[10px] font-medium text-risk-low">
                    Verbatim verified
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-full border border-risk-high-border bg-risk-high-bg/50 px-2 py-0.5 text-[10px] font-medium text-risk-high">
                    <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                    Unverified quote
                  </span>
                )}
              </div>
              <blockquote className="mt-2 border-l-2 border-accent pl-3 font-serif text-xs leading-relaxed text-ink-primary">
                {structured.relevant_clause_text}
              </blockquote>
              {!structured.clause_verified &&
              structured.clause_verification_note ? (
                <p className="mt-2 text-xs text-risk-high">
                  {structured.clause_verification_note}
                </p>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : (
        <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink-primary">
          {message.content}
          {isStreaming ? (
            <span className="ml-1 inline-block h-4 w-1.5 animate-pulse bg-accent align-middle" />
          ) : null}
        </p>
      )}

      {citations.length > 0 ? (
        <div className="mt-4 border-t border-border pt-3">
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            Sources ({citations.length})
          </p>
          <div className="grid gap-2 sm:grid-cols-2">
            {citations.map((citation, idx) => (
              <CitationCard
                key={citation.chunk_id}
                citation={citation}
                index={idx}
                onSelect={onSelectCitation}
              />
            ))}
          </div>
        </div>
      ) : null}

      <p className="mt-4 border-t border-border pt-2.5 text-[11px] text-ink-muted">
        Informational research assistant only — not legal advice.
      </p>
    </article>
  );
}
