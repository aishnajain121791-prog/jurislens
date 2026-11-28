import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  HelpCircle,
  KeyRound,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import {
  Bar,
  BarChart,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/ui";
import { useToast } from "../hooks/useToast";
import { getChatConfig } from "../services/chatApi";
import { listDocuments } from "../services/documentsApi";
import { analyzeDocumentRisks, getDocumentRisks } from "../services/featuresApi";
import type { ChatConfig } from "../types/chat";
import type { DocumentItem } from "../types/documents";
import {
  RISK_CATEGORY_LABELS,
  type RiskAnalysisResponse,
  type RiskLevel,
} from "../types/features";

const LEVEL_STYLES: Record<RiskLevel, { badge: string; label: string }> = {
  high: {
    badge:
      "border-risk-high-border bg-risk-high-bg/60 text-risk-high",
    label: "High",
  },
  medium: {
    badge:
      "border-risk-medium-border bg-risk-medium-bg/60 text-risk-medium",
    label: "Medium",
  },
  low: {
    badge:
      "border-risk-low-border bg-risk-low-bg/60 text-risk-low",
    label: "Low",
  },
};

export function RiskPage() {
  const { pushToast } = useToast();

  const [config, setConfig] = useState<ChatConfig | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocId, setSelectedDocId] = useState("");

  const [loadingDocs, setLoadingDocs] = useState(true);
  const [analyzing, setAnalyzing] = useState(false);
  const [report, setReport] = useState<RiskAnalysisResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [levelFilter, setLevelFilter] = useState<"" | RiskLevel>("");
  const [categoryFilter, setCategoryFilter] = useState("");

  const loadCached = useCallback(async (docId: string) => {
    try {
      const existing = await getDocumentRisks(docId);
      setReport(existing.total > 0 ? existing : null);
    } catch {
      setReport(null);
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
        await loadCached(initialId);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load documents.",
      );
    } finally {
      setLoadingDocs(false);
    }
  }, [loadCached]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  async function handleAnalyze(forceRefresh = false) {
    if (!selectedDocId) return;
    setAnalyzing(true);
    setError(null);
    try {
      const res = await analyzeDocumentRisks(selectedDocId, forceRefresh);
      setReport(res);
      pushToast({
        tone: res.high_count > 0 ? "warning" : "success",
        title: res.cached ? "Loaded cached risk report" : "Risk scan complete",
        description: `${res.total} indicators (${res.high_count} high, ${res.medium_count} medium, ${res.low_count} low).`,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Risk analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  }

  const filteredRisks = useMemo(() => {
    if (!report) return [];
    return report.risks.filter((r) => {
      if (levelFilter && r.risk_level !== levelFilter) return false;
      if (categoryFilter && r.category !== categoryFilter) return false;
      return true;
    });
  }, [report, levelFilter, categoryFilter]);

  const chartData = useMemo(() => {
    if (!report) return [];
    return [
      {
        name: "High",
        count: report.high_count,
        fill: "rgb(var(--color-risk-high))",
      },
      {
        name: "Medium",
        count: report.medium_count,
        fill: "rgb(var(--color-risk-medium))",
      },
      {
        name: "Low",
        count: report.low_count,
        fill: "rgb(var(--color-risk-low))",
      },
    ];
  }, [report]);

  if (loadingDocs) {
    return <LoadingSkeleton lines={4} showHeader />;
  }

  return (
    <div className="space-y-section">
      {/* Permanent Risk Disclaimer */}
      <div
        role="note"
        className="flex items-start gap-3 rounded-lg border border-risk-medium-border bg-risk-medium-bg/40 p-4 shadow-sm"
      >
        <AlertTriangle
          className="mt-0.5 h-4 w-4 shrink-0 text-risk-medium"
          aria-hidden="true"
        />
        <p className="text-xs leading-relaxed text-ink-primary">
          <span className="font-semibold">
            AI-Generated Risk Indicators Only:
          </span>{" "}
          These indicators highlight drafting patterns for review and are not
          legal conclusions, legal validity determinations, or legal advice.
          Consult a qualified lawyer before acting on any finding.
        </p>
      </div>

      {config && !config.llm_configured ? (
        <div
          role="status"
          className="flex items-start gap-3 rounded-lg border border-border bg-surface p-4 shadow-sm"
        >
          <KeyRound
            className="mt-0.5 h-4 w-4 shrink-0 text-accent"
            aria-hidden="true"
          />
          <p className="text-xs text-ink-secondary">
            <span className="font-semibold text-ink-primary">
              LLM API Key Setup Required:
            </span>{" "}
            Configure <span className="font-mono">GEMINI_API_KEY</span> or{" "}
            <span className="font-mono">OPENAI_API_KEY</span> in{" "}
            <span className="font-mono">.env</span> to run risk analysis.
          </p>
        </div>
      ) : null}

      {documents.length === 0 ? (
        <EmptyState
          icon={<ShieldAlert className="h-6 w-6" aria-hidden="true" />}
          title="No indexed documents ready"
          description="Upload and index a legal document before running risk indicator analysis."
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
                htmlFor="risk-doc-select"
                className="mb-1.5 block text-xs font-medium text-ink-secondary"
              >
                Indexed Document
              </label>
              <select
                id="risk-doc-select"
                value={selectedDocId}
                onChange={(e) => {
                  const id = e.target.value;
                  setSelectedDocId(id);
                  void loadCached(id);
                }}
                className="w-full max-w-md rounded-md border border-border-strong bg-elevated px-3 py-2 text-xs font-medium text-ink-primary"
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
                disabled={analyzing || !selectedDocId}
                onClick={() => void handleAnalyze(false)}
                className="inline-flex items-center gap-1.5 rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground shadow-sm hover:bg-accent-hover disabled:opacity-50"
              >
                <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{analyzing ? "Analyzing..." : "Analyze Risks"}</span>
              </button>

              {report ? (
                <button
                  type="button"
                  disabled={analyzing}
                  onClick={() => void handleAnalyze(true)}
                  className="inline-flex items-center gap-1.5 rounded-md border border-border bg-elevated px-3 py-2 text-xs font-medium text-ink-primary hover:border-border-strong disabled:opacity-50"
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Re-analyze</span>
                </button>
              ) : null}
            </div>
          </div>

          {error ? (
            <ErrorState
              title="Risk analysis failed"
              message={error}
              onRetry={() => void handleAnalyze(false)}
            />
          ) : null}

          {analyzing ? (
            <LoadingSkeleton lines={5} showHeader />
          ) : report ? (
            <>
              {/* Real severity counts & Recharts summary */}
              <div className="grid gap-4 lg:grid-cols-3">
                <div className="grid grid-cols-3 gap-3 lg:col-span-2">
                  {(
                    [
                      { level: "high", count: report.high_count },
                      { level: "medium", count: report.medium_count },
                      { level: "low", count: report.low_count },
                    ] as const
                  ).map((bucket) => (
                    <div
                      key={bucket.level}
                      className="rounded-lg border border-border bg-surface p-4 shadow-sm"
                    >
                      <span
                        className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${LEVEL_STYLES[bucket.level].badge}`}
                      >
                        {LEVEL_STYLES[bucket.level].label} Risk
                      </span>
                      <p className="mt-3 font-mono text-2xl font-semibold text-ink-primary">
                        {bucket.count}
                      </p>
                    </div>
                  ))}
                </div>

                <div className="h-36 rounded-lg border border-border bg-surface p-3 shadow-sm">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <XAxis
                        dataKey="name"
                        tick={{ fontSize: 11, fill: "rgb(var(--color-text-secondary))" }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <YAxis allowDecimals={false} hide />
                      <Tooltip />
                      <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                        {chartData.map((entry) => (
                          <Cell key={entry.name} fill={entry.fill} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Filters */}
              <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface p-3 shadow-sm">
                <select
                  aria-label="Filter by risk level"
                  value={levelFilter}
                  onChange={(e) =>
                    setLevelFilter(e.target.value as "" | RiskLevel)
                  }
                  className="rounded-md border border-border-strong bg-elevated px-2.5 py-1.5 text-xs font-medium text-ink-primary"
                >
                  <option value="">All severities ({report.total})</option>
                  <option value="high">High ({report.high_count})</option>
                  <option value="medium">Medium ({report.medium_count})</option>
                  <option value="low">Low ({report.low_count})</option>
                </select>

                <select
                  aria-label="Filter by risk category"
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                  className="rounded-md border border-border-strong bg-elevated px-2.5 py-1.5 text-xs font-medium text-ink-primary"
                >
                  <option value="">All risk categories</option>
                  {Object.entries(RISK_CATEGORY_LABELS).map(([k, label]) => (
                    <option key={k} value={k}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>

              {filteredRisks.length === 0 ? (
                <EmptyState
                  icon={<ShieldAlert className="h-6 w-6" aria-hidden="true" />}
                  title="No risk indicators match filters"
                  description="Clear filters or re-analyze the document."
                />
              ) : (
                <div className="space-y-4">
                  {filteredRisks.map((item) => {
                    const style = LEVEL_STYLES[item.risk_level];
                    return (
                      <article
                        key={item.id}
                        className="rounded-lg border border-border bg-surface p-5 shadow-sm"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <span
                                className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${style.badge}`}
                              >
                                {style.label} Risk
                              </span>
                              <span className="rounded-full bg-accent-subtle px-2.5 py-0.5 text-[11px] font-medium text-accent">
                                {RISK_CATEGORY_LABELS[item.category] ??
                                  item.category}
                              </span>
                            </div>
                            <h3 className="mt-2.5 text-sm font-semibold text-ink-primary">
                              {item.clause_name}
                            </h3>
                          </div>

                          <span className="font-mono text-xs text-ink-muted">
                            Page {item.page ?? "—"}
                          </span>
                        </div>

                        <p className="mt-2 text-xs leading-relaxed text-ink-secondary">
                          {item.explanation}
                        </p>

                        {item.source_text ? (
                          <blockquote className="mt-3 rounded-md border border-border bg-elevated p-3 font-serif text-xs leading-relaxed text-ink-primary">
                            "{item.source_text}"
                          </blockquote>
                        ) : null}

                        {item.suggested_questions_for_lawyer.length > 0 ? (
                          <div className="mt-3 rounded-md border border-border bg-elevated/60 p-3">
                            <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                              <HelpCircle
                                className="h-3.5 w-3.5 text-accent"
                                aria-hidden="true"
                              />
                              Suggested Questions for a Lawyer
                            </p>
                            <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-ink-primary">
                              {item.suggested_questions_for_lawyer.map(
                                (q, idx) => (
                                  <li key={idx}>{q}</li>
                                ),
                              )}
                            </ul>
                          </div>
                        ) : null}
                      </article>
                    );
                  })}
                </div>
              )}
            </>
          ) : (
            <EmptyState
              icon={<ShieldAlert className="h-6 w-6" aria-hidden="true" />}
              title="Ready for risk indicator scan"
              description="Detects broad indemnity, unlimited liability, unclear termination, missing confidentiality, ambiguous payment, unusual penalties, one-sided obligations, missing dispute resolution, and unfavorable renewal."
            />
          )}
        </>
      )}
    </div>
  );
}
