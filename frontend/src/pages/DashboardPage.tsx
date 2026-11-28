import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  CheckCircle2,
  Database,
  FileText,
  Info,
  MessageSquareText,
  Scale,
  Server,
  ShieldAlert,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/ui";
import type { UseBackendHealthResult } from "../hooks/useBackendHealth";
import { fetchDashboard } from "../services/workspaceApi";
import type { DashboardResponse } from "../types/workspace";

export interface DashboardPageProps {
  health: UseBackendHealthResult;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function DashboardPage({ health }: DashboardPageProps) {
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchDashboard();
      setData(res);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load dashboard.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  return (
    <div className="space-y-section">
      {/* Legal Research Disclaimer */}
      <div className="flex items-start gap-3 rounded-lg border border-border bg-surface p-4 shadow-sm">
        <Info
          className="mt-0.5 h-4 w-4 shrink-0 text-accent"
          aria-hidden="true"
        />
        <div className="text-sm text-ink-secondary">
          <span className="font-semibold text-ink-primary">
            Informational Research Assistant:
          </span>{" "}
          This system assists with legal document analysis and research
          workflows. Outputs do not constitute legal advice or establish an
          attorney-client relationship.
        </div>
      </div>

      {/* Live Backend Connection Card */}
      <section aria-labelledby="backend-health-heading" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2
            id="backend-health-heading"
            className="text-sm font-semibold uppercase tracking-wider text-ink-muted"
          >
            System Connection
          </h2>
          <span className="font-mono text-xs text-ink-muted">
            GET /api/health
          </span>
        </div>

        {health.state === "checking" && !health.data ? (
          <LoadingSkeleton lines={3} showHeader />
        ) : health.state === "disconnected" ? (
          <ErrorState
            title="Backend API Disconnected"
            message={
              health.error ??
              "Could not connect to the FastAPI backend. Ensure uvicorn is running on port 8000."
            }
            onRetry={() => void health.refresh()}
            retryLabel="Retry connection"
          />
        ) : health.data ? (
          <div className="rounded-lg border border-border bg-surface p-card shadow-sm">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-md border border-risk-low-border bg-risk-low-bg/60 text-risk-low">
                  <Server className="h-5 w-5" aria-hidden="true" />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-base font-semibold text-ink-primary">
                      {health.data.service}
                    </h3>
                    <span className="inline-flex items-center gap-1 rounded-full border border-risk-low-border bg-risk-low-bg/60 px-2 py-0.5 text-xs font-medium text-risk-low">
                      <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                      Connected
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-ink-secondary">
                    Live telemetry reported directly by the FastAPI service (v
                    {health.data.version} · {health.data.environment}
                    {health.latencyMs !== null
                      ? ` · ${health.latencyMs} ms`
                      : ""}
                    ).
                  </p>
                </div>
              </div>

              <button
                type="button"
                onClick={() => void health.refresh()}
                className="rounded-md border border-border bg-elevated px-3 py-1.5 text-xs font-medium text-ink-primary transition-colors hover:border-border-strong"
              >
                Re-check Health
              </button>
            </div>
          </div>
        ) : null}
      </section>

      {/* Real Database Aggregates */}
      {loading ? (
        <div className="space-y-4">
          <LoadingSkeleton lines={3} showHeader />
          <LoadingSkeleton lines={5} showHeader />
        </div>
      ) : error ? (
        <ErrorState
          title="Unable to load workspace aggregates"
          message={error}
          onRetry={() => void loadDashboard()}
        />
      ) : data ? (
        <>
          {/* KPI Totals */}
          <section
            aria-labelledby="dashboard-totals-heading"
            className="space-y-3"
          >
            <h2
              id="dashboard-totals-heading"
              className="text-sm font-semibold uppercase tracking-wider text-ink-muted"
            >
              Workspace Totals (Database Aggregates)
            </h2>

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-lg border border-border bg-surface p-4 shadow-sm">
                <div className="flex items-center justify-between text-xs text-ink-muted">
                  <span>Documents</span>
                  <FileText className="h-4 w-4 text-accent" aria-hidden="true" />
                </div>
                <p className="mt-2 font-mono text-2xl font-semibold text-ink-primary">
                  {data.totals.documents}
                </p>
                <p className="mt-1 text-xs text-ink-secondary">
                  {data.totals.completed_documents} indexed ·{" "}
                  {formatBytes(data.totals.storage_bytes)}
                </p>
              </div>

              <div className="rounded-lg border border-border bg-surface p-4 shadow-sm">
                <div className="flex items-center justify-between text-xs text-ink-muted">
                  <span>Indexed Chunks</span>
                  <Database className="h-4 w-4 text-accent" aria-hidden="true" />
                </div>
                <p className="mt-2 font-mono text-2xl font-semibold text-ink-primary">
                  {data.totals.chunks}
                </p>
                <p className="mt-1 text-xs text-ink-secondary">
                  Across FAISS &amp; BM25 stores
                </p>
              </div>

              <div className="rounded-lg border border-border bg-surface p-4 shadow-sm">
                <div className="flex items-center justify-between text-xs text-ink-muted">
                  <span>Conversations &amp; Summaries</span>
                  <MessageSquareText
                    className="h-4 w-4 text-accent"
                    aria-hidden="true"
                  />
                </div>
                <p className="mt-2 font-mono text-2xl font-semibold text-ink-primary">
                  {data.totals.conversations} / {data.totals.summaries}
                </p>
                <p className="mt-1 text-xs text-ink-secondary">
                  {data.totals.extracted_clauses} verified clauses extracted
                </p>
              </div>

              <div className="rounded-lg border border-border bg-surface p-4 shadow-sm">
                <div className="flex items-center justify-between text-xs text-ink-muted">
                  <span>Risk Indicators</span>
                  <ShieldAlert
                    className="h-4 w-4 text-risk-medium"
                    aria-hidden="true"
                  />
                </div>
                <p className="mt-2 font-mono text-2xl font-semibold text-ink-primary">
                  {data.totals.risk_assessments}
                </p>
                <p className="mt-1 text-xs text-risk-high">
                  {data.totals.high_risks} high-severity indicator
                  {data.totals.high_risks === 1 ? "" : "s"}
                </p>
              </div>
            </div>
          </section>

          {/* Charts: Activity Trends + Status Breakdown */}
          <div className="grid gap-5 lg:grid-cols-3">
            <section className="rounded-lg border border-border bg-surface p-card shadow-sm lg:col-span-2">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-ink-primary">
                    14-Day Workspace Activity
                  </h2>
                  <p className="text-xs text-ink-secondary">
                    Real daily counts of uploaded documents, Q&amp;A messages,
                    and summaries.
                  </p>
                </div>
              </div>

              {data.totals.documents === 0 &&
              data.totals.conversations === 0 &&
              data.totals.summaries === 0 ? (
                <EmptyState
                  icon={
                    <UploadCloud className="h-5 w-5" aria-hidden="true" />
                  }
                  title="No workspace activity yet"
                  description="Upload a contract or start a grounded Q&A session to see daily DB activity trends."
                  action={
                    <Link
                      to="/upload"
                      className="rounded-md bg-accent px-3.5 py-1.5 text-xs font-medium text-accent-foreground hover:bg-accent-hover"
                    >
                      Upload Document
                    </Link>
                  }
                />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.activity_trends}>
                      <CartesianGrid
                        stroke="rgb(var(--color-border))"
                        strokeDasharray="3 3"
                        vertical={false}
                      />
                      <XAxis
                        dataKey="date"
                        tick={{ fontSize: 11, fill: "rgb(var(--color-ink-muted))" }}
                        tickFormatter={(val: string) => val.slice(5)}
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{ fontSize: 11, fill: "rgb(var(--color-ink-muted))" }}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "rgb(var(--color-surface))",
                          borderColor: "rgb(var(--color-border))",
                          borderRadius: "0.5rem",
                          fontSize: "12px",
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: "12px" }} />
                      <Bar
                        dataKey="uploads"
                        name="Uploads"
                        fill="rgb(var(--color-accent))"
                        radius={[3, 3, 0, 0]}
                      />
                      <Bar
                        dataKey="messages"
                        name="Chat Messages"
                        fill="rgb(var(--color-risk-low))"
                        radius={[3, 3, 0, 0]}
                      />
                      <Bar
                        dataKey="summaries"
                        name="Summaries"
                        fill="rgb(var(--color-risk-medium))"
                        radius={[3, 3, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </section>

            <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
              <div className="mb-4">
                <h2 className="text-sm font-semibold text-ink-primary">
                  Document Status Breakdown
                </h2>
                <p className="text-xs text-ink-secondary">
                  Current pipeline state across uploaded files.
                </p>
              </div>

              {data.status_breakdown.length === 0 ? (
                <EmptyState
                  icon={<Scale className="h-5 w-5" aria-hidden="true" />}
                  title="No documents uploaded"
                  description="Upload PDF or DOCX files to view processing status counts."
                />
              ) : (
                <div className="space-y-4">
                  <div className="h-44 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={data.status_breakdown}>
                        <XAxis
                          dataKey="status"
                          tick={{
                            fontSize: 11,
                            fill: "rgb(var(--color-ink-muted))",
                          }}
                        />
                        <YAxis
                          allowDecimals={false}
                          tick={{
                            fontSize: 11,
                            fill: "rgb(var(--color-ink-muted))",
                          }}
                        />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "rgb(var(--color-surface))",
                            borderColor: "rgb(var(--color-border))",
                            borderRadius: "0.5rem",
                            fontSize: "12px",
                          }}
                        />
                        <Bar dataKey="count" name="Documents" radius={[3, 3, 0, 0]}>
                          {data.status_breakdown.map((entry) => {
                            const fill =
                              entry.status === "completed"
                                ? "rgb(var(--color-risk-low))"
                                : entry.status === "failed"
                                  ? "rgb(var(--color-risk-high))"
                                  : "rgb(var(--color-risk-medium))";
                            return <Cell key={entry.status} fill={fill} />;
                          })}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>

                  <ul className="space-y-1.5 border-t border-border pt-3 text-xs">
                    {data.status_breakdown.map((item) => (
                      <li
                        key={item.status}
                        className="flex items-center justify-between"
                      >
                        <span className="capitalize text-ink-secondary">
                          {item.status}
                        </span>
                        <span className="font-mono font-semibold text-ink-primary">
                          {item.count}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          </div>

          {/* Recent Lists: Documents, Conversations, Summaries */}
          <div className="grid gap-5 lg:grid-cols-3">
            <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink-primary">
                  Recent Documents
                </h2>
                <Link
                  to="/library"
                  className="text-xs font-medium text-accent hover:underline"
                >
                  View library
                </Link>
              </div>
              {data.recent_documents.length === 0 ? (
                <EmptyState
                  icon={<FileText className="h-4 w-4" aria-hidden="true" />}
                  title="No documents"
                  description="Uploaded files appear here."
                />
              ) : (
                <ul className="divide-y divide-border text-xs">
                  {data.recent_documents.map((doc) => (
                    <li
                      key={doc.id}
                      className="flex items-center justify-between gap-2 py-2.5"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium text-ink-primary">
                          {doc.original_filename}
                        </p>
                        <p className="text-[11px] text-ink-muted">
                          {doc.page_count ? `${doc.page_count} pages · ` : ""}
                          {new Date(doc.created_at).toLocaleDateString()}
                        </p>
                      </div>
                      <span className="shrink-0 rounded-full border border-border bg-elevated px-2 py-0.5 font-mono text-[10px] text-ink-secondary">
                        {doc.status}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink-primary">
                  Recent Conversations
                </h2>
                <Link
                  to="/chat"
                  className="text-xs font-medium text-accent hover:underline"
                >
                  Open chat
                </Link>
              </div>
              {data.recent_conversations.length === 0 ? (
                <EmptyState
                  icon={
                    <MessageSquareText className="h-4 w-4" aria-hidden="true" />
                  }
                  title="No conversations"
                  description="Grounded Q&A threads appear here."
                />
              ) : (
                <ul className="divide-y divide-border text-xs">
                  {data.recent_conversations.map((conv) => (
                    <li
                      key={conv.id}
                      className="flex items-center justify-between gap-2 py-2.5"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium text-ink-primary">
                          {conv.title}
                        </p>
                        <p className="text-[11px] text-ink-muted">
                          {new Date(conv.updated_at).toLocaleDateString()}
                        </p>
                      </div>
                      <span className="shrink-0 font-mono text-[11px] text-ink-secondary">
                        {conv.message_count} msgs
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink-primary">
                  Recent Summaries
                </h2>
                <Link
                  to="/summarize"
                  className="text-xs font-medium text-accent hover:underline"
                >
                  Summarize
                </Link>
              </div>
              {data.recent_summaries.length === 0 ? (
                <EmptyState
                  icon={<Sparkles className="h-4 w-4" aria-hidden="true" />}
                  title="No summaries"
                  description="Generated executive & section summaries appear here."
                />
              ) : (
                <ul className="divide-y divide-border text-xs">
                  {data.recent_summaries.map((sum) => (
                    <li
                      key={sum.id}
                      className="flex items-center justify-between gap-2 py-2.5"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium text-ink-primary">
                          {sum.document_name}
                        </p>
                        <p className="text-[11px] text-ink-muted">
                          {new Date(sum.created_at).toLocaleDateString()}
                        </p>
                      </div>
                      <span className="shrink-0 rounded-full border border-border bg-elevated px-2 py-0.5 text-[10px] capitalize text-ink-secondary">
                        {sum.summary_length}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </>
      ) : null}
    </div>
  );
}
