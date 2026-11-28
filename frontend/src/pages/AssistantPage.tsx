import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Check, Copy, KeyRound, Sparkles } from "lucide-react";
import { CitationCard } from "../components/chat/CitationCard";
import { PDFViewer } from "../components/chat/PDFViewer";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/ui";
import { getChatConfig } from "../services/chatApi";
import { listDocuments } from "../services/documentsApi";
import { runAssistant } from "../services/featuresApi";
import type { ChatConfig, CitationItem } from "../types/chat";
import type { DocumentItem } from "../types/documents";
import {
  ASSISTANT_ACTIONS,
  type AssistantAction,
  type AssistantResponse,
} from "../types/features";

export function AssistantPage() {
  const [config, setConfig] = useState<ChatConfig | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocId, setSelectedDocId] = useState("");
  const [action, setAction] = useState<AssistantAction>("explain_clause");
  const [prompt, setPrompt] = useState("");

  const [loadingInit, setLoadingInit] = useState(true);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<AssistantResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [activeCitation, setActiveCitation] = useState<CitationItem | null>(
    null,
  );

  const loadWorkspace = useCallback(async () => {
    setLoadingInit(true);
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
        err instanceof Error ? err.message : "Failed to initialize assistant.",
      );
    } finally {
      setLoadingInit(false);
    }
  }, []);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  async function handleRun() {
    setRunning(true);
    setError(null);
    try {
      const res = await runAssistant({
        action,
        document_ids: selectedDocId ? [selectedDocId] : null,
        prompt: prompt.trim(),
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Assistant run failed.");
    } finally {
      setRunning(false);
    }
  }

  async function handleCopy() {
    if (!result) return;
    const text = [
      result.title,
      result.summary,
      ...result.items.map((item) => `- ${item}`),
    ].join("\n\n");
    await navigator.clipboard.writeText(text);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  }

  if (loadingInit) {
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
            <span className="font-mono">.env</span> to run AI assistant
            workflows.
          </p>
        </div>
      ) : null}

      {documents.length === 0 ? (
        <EmptyState
          icon={<Sparkles className="h-6 w-6" aria-hidden="true" />}
          title="No indexed documents ready"
          description="Upload and index a legal document first so the assistant can ground every answer in retrieved context."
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
          {/* Action Selector Cards */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {ASSISTANT_ACTIONS.map((item) => {
              const selected = action === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setAction(item.id)}
                  className={`rounded-lg border p-3.5 text-left transition-colors ${
                    selected
                      ? "border-accent bg-accent-subtle/60"
                      : "border-border bg-surface hover:border-border-strong"
                  }`}
                >
                  <p className="text-xs font-semibold text-ink-primary">
                    {item.label}
                  </p>
                  <p className="mt-1 text-[11px] leading-relaxed text-ink-secondary">
                    {item.description}
                  </p>
                </button>
              );
            })}
          </div>

          {/* Scope & Prompt Controls */}
          <div className="space-y-3 rounded-lg border border-border bg-surface p-4 shadow-sm">
            <div className="grid gap-3 md:grid-cols-[260px_1fr]">
              <div>
                <label
                  htmlFor="assistant-doc-select"
                  className="mb-1.5 block text-xs font-medium text-ink-secondary"
                >
                  Document Scope
                </label>
                <select
                  id="assistant-doc-select"
                  value={selectedDocId}
                  onChange={(e) => setSelectedDocId(e.target.value)}
                  className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 text-xs font-medium text-ink-primary"
                >
                  <option value="">All indexed documents</option>
                  {documents.map((doc) => (
                    <option key={doc.id} value={doc.id}>
                      {doc.original_filename}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="assistant-focus-input"
                  className="mb-1.5 block text-xs font-medium text-ink-secondary"
                >
                  Specific Clause or Focus (optional)
                </label>
                <input
                  id="assistant-focus-input"
                  type="text"
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  placeholder="e.g., Indemnification cap, notice period, or paste clause topic..."
                  className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 text-xs text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
                />
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="button"
                disabled={running}
                onClick={() => void handleRun()}
                className="inline-flex items-center gap-1.5 rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground shadow-sm hover:bg-accent-hover disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{running ? "Running..." : "Run Assistant"}</span>
              </button>
            </div>
          </div>

          {error ? (
            <ErrorState
              title="Assistant error"
              message={error}
              onRetry={() => void handleRun()}
            />
          ) : null}

          {running ? (
            <LoadingSkeleton lines={5} showHeader />
          ) : result ? (
            <article className="space-y-4 rounded-xl border border-border bg-surface p-6 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-border pb-3">
                <div>
                  <h2 className="text-base font-semibold text-ink-primary">
                    {result.title}
                  </h2>
                  <p className="mt-0.5 font-mono text-[11px] text-ink-muted">
                    Model: {result.model_name}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => void handleCopy()}
                  className="inline-flex items-center gap-1 rounded-md border border-border bg-elevated px-2.5 py-1 text-xs font-medium text-ink-primary"
                >
                  {copied ? (
                    <Check
                      className="h-3.5 w-3.5 text-risk-low"
                      aria-hidden="true"
                    />
                  ) : (
                    <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  <span>{copied ? "Copied" : "Copy"}</span>
                </button>
              </div>

              <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink-primary">
                {result.summary}
              </p>

              {result.items.length > 0 ? (
                <ul className="list-disc space-y-1.5 rounded-lg border border-border bg-elevated p-4 pl-8 text-xs leading-relaxed text-ink-primary">
                  {result.items.map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              ) : null}

              {result.citations.length > 0 ? (
                <div className="border-t border-border pt-3">
                  <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                    Retrieved Context Sources ({result.citations.length})
                  </p>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {result.citations.map((cit, idx) => (
                      <CitationCard
                        key={cit.chunk_id}
                        citation={cit}
                        index={idx}
                        onSelect={setActiveCitation}
                      />
                    ))}
                  </div>
                </div>
              ) : null}

              <p className="border-t border-border pt-2.5 text-xs text-ink-muted">
                {result.disclaimer}
              </p>
            </article>
          ) : (
            <EmptyState
              icon={<Sparkles className="h-6 w-6" aria-hidden="true" />}
              title="Choose a workflow and run"
              description="Every assistant output retrieves relevant document chunks first and attaches verifiable source citations."
            />
          )}
        </>
      )}

      <PDFViewer
        citation={activeCitation}
        onClose={() => setActiveCitation(null)}
      />
    </div>
  );
}
