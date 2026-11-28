import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Lock,
  RefreshCw,
  Server,
  ShieldAlert,
  ShieldCheck,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/ui";
import { useToast } from "../hooks/useToast";
import {
  fetchAdminAuditLogs,
  fetchAdminDashboard,
  fetchAdminUsers,
  updateAdminUser,
  verifyAuditLogChain,
} from "../services/workspaceApi";
import type {
  AdminAuditLogPageResponse,
  AdminDashboardResponse,
  AdminUserItem,
  AuditChainVerificationResponse,
} from "../types/workspace";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function AdminSecurityPage() {
  const { pushToast } = useToast();

  const [dashboard, setDashboard] = useState<AdminDashboardResponse | null>(
    null,
  );
  const [users, setUsers] = useState<AdminUserItem[]>([]);
  const [auditPage, setAuditPage] = useState<AdminAuditLogPageResponse | null>(
    null,
  );
  const [chainStatus, setChainStatus] =
    useState<AuditChainVerificationResponse | null>(null);

  const [userSearch, setUserSearch] = useState("");
  const [actionFilter, setActionFilter] = useState("");
  const [page, setPage] = useState(1);

  const [loading, setLoading] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [updatingUserId, setUpdatingUserId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [dash, userRows, logs] = await Promise.all([
        fetchAdminDashboard(),
        fetchAdminUsers(userSearch),
        fetchAdminAuditLogs({ action: actionFilter, page, page_size: 15 }),
      ]);
      setDashboard(dash);
      setChainStatus(dash.audit_chain);
      setUsers(userRows);
      setAuditPage(logs);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load admin security dashboard.",
      );
    } finally {
      setLoading(false);
    }
  }, [actionFilter, page, userSearch]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleVerifyChain() {
    setVerifying(true);
    try {
      const res = await verifyAuditLogChain();
      setChainStatus(res);
      pushToast({
        tone: res.valid ? "success" : "error",
        title: res.valid
          ? "Audit hash chain verified"
          : "Audit hash chain integrity alert",
        description: res.valid
          ? `${res.verified_entries} chained entries validated cleanly.`
          : (res.broken_reason ?? "Hash mismatch detected."),
      });
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Verification request failed",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setVerifying(false);
    }
  }

  async function handleUserUpdate(
    userId: string,
    payload: {
      is_active?: boolean;
      unlock_account?: boolean;
      role?: "user" | "admin";
    },
  ) {
    setUpdatingUserId(userId);
    try {
      const updated = await updateAdminUser(userId, payload);
      setUsers((prev) => prev.map((u) => (u.id === userId ? updated : u)));
      pushToast({ tone: "success", title: `Updated ${updated.email}` });
    } catch (err) {
      pushToast({
        tone: "error",
        title: "User update failed",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setUpdatingUserId(null);
    }
  }

  if (loading && !dashboard) {
    return <LoadingSkeleton lines={8} showHeader />;
  }

  if (error || !dashboard) {
    return (
      <ErrorState
        title="Admin security dashboard unavailable"
        message={error ?? "Admin access required."}
        onRetry={() => void loadAll()}
      />
    );
  }

  return (
    <div className="space-y-section">
      {/* Default Document Content Access Protection Notice */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface p-4 shadow-sm">
        <div className="flex items-start gap-3">
          <Lock
            className="mt-0.5 h-4 w-4 shrink-0 text-accent"
            aria-hidden="true"
          />
          <div className="text-xs text-ink-secondary">
            <span className="font-semibold text-ink-primary">
              Zero-Knowledge Document Privacy Policy:
            </span>{" "}
            Admin access to user document content is{" "}
            <span className="font-mono font-semibold text-ink-primary">
              {dashboard.system_health.allow_admin_break_glass_content_access
                ? "BREAK-GLASS ENABLED (AUDITED)"
                : "BLOCKED BY DEFAULT"}
            </span>
            . Every content inspection attempt writes an immutable hash-chained
            audit record.
          </div>
        </div>

        <button
          type="button"
          onClick={() => void loadAll()}
          className="inline-flex items-center gap-1.5 rounded-md border border-border bg-elevated px-3 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Refresh Telemetry
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border border-border bg-surface p-4 shadow-sm">
          <p className="text-xs text-ink-muted">Failed Logins (24h / 7d)</p>
          <p className="mt-2 font-mono text-2xl font-semibold text-risk-high">
            {dashboard.failed_logins_24h} / {dashboard.failed_logins_7d}
          </p>
          <p className="mt-1 text-xs text-ink-secondary">
            {dashboard.locked_accounts_count} account(s) currently locked
          </p>
        </div>

        <div className="rounded-lg border border-border bg-surface p-4 shadow-sm">
          <p className="text-xs text-ink-muted">Rate-Limit &amp; Lockouts (7d)</p>
          <p className="mt-2 font-mono text-2xl font-semibold text-risk-medium">
            {dashboard.rate_limit_events_7d}
          </p>
          <p className="mt-1 text-xs text-ink-secondary">
            {dashboard.injection_flags_total} prompt-injection chunk flag(s)
          </p>
        </div>

        <div className="rounded-lg border border-border bg-surface p-4 shadow-sm">
          <p className="text-xs text-ink-muted">Upload Activity (24h / 7d)</p>
          <p className="mt-2 font-mono text-2xl font-semibold text-ink-primary">
            {dashboard.uploads_24h} / {dashboard.uploads_7d}
          </p>
          <p className="mt-1 text-xs text-ink-secondary">
            {dashboard.total_documents} total docs ·{" "}
            {dashboard.failed_jobs_count} failed jobs
          </p>
        </div>

        <div className="rounded-lg border border-border bg-surface p-4 shadow-sm">
          <p className="text-xs text-ink-muted">Users &amp; Encrypted Store</p>
          <p className="mt-2 font-mono text-2xl font-semibold text-ink-primary">
            {dashboard.active_users} / {dashboard.total_users}
          </p>
          <p className="mt-1 text-xs text-ink-secondary">
            {formatBytes(dashboard.system_health.total_storage_bytes)} encrypted
            at rest
          </p>
        </div>
      </div>

      {/* System Health & Upload/Auth Trend */}
      <div className="grid gap-5 lg:grid-cols-3">
        <section className="rounded-lg border border-border bg-surface p-card shadow-sm lg:col-span-2">
          <h2 className="text-sm font-semibold text-ink-primary">
            14-Day Global Upload &amp; Failed-Login Activity
          </h2>
          <p className="mb-4 text-xs text-ink-secondary">
            Real counts across all users without exposing document contents.
          </p>
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={dashboard.upload_activity}>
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
                  name="Failed Logins"
                  fill="rgb(var(--color-risk-high))"
                  radius={[3, 3, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
          <div className="mb-3 flex items-center gap-2">
            <Server className="h-4 w-4 text-accent" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-ink-primary">
              System Health
            </h2>
          </div>
          <dl className="space-y-2.5 text-xs">
            <div className="flex justify-between">
              <dt className="text-ink-muted">Database</dt>
              <dd className="font-mono font-medium text-risk-low">
                {dashboard.system_health.database_ok ? "Healthy" : "Error"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-ink-muted">AES-256-GCM Keyring</dt>
              <dd className="font-mono text-ink-primary">
                {dashboard.system_health.encryption_key_configured
                  ? `Active (${dashboard.system_health.active_encryption_key_id})`
                  : "Unconfigured"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-ink-muted">ClamAV AV Hook</dt>
              <dd className="font-mono text-ink-primary">
                {dashboard.system_health.clamav_enabled ? "Enabled" : "Optional/Off"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-ink-muted">Default LLM</dt>
              <dd className="font-mono text-ink-primary">
                {dashboard.system_health.llm_provider} (
                {dashboard.system_health.llm_configured ? "key set" : "no env key"})
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-ink-muted">Retention Sweep</dt>
              <dd className="font-mono text-ink-primary">
                Every {dashboard.system_health.retention_cleanup_interval_seconds}s
              </dd>
            </div>
          </dl>
        </section>
      </div>

      {/* Suspicious Activity & Rate-Limit Events */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
          <div className="mb-3 flex items-center gap-2">
            <ShieldAlert
              className="h-4 w-4 text-risk-high"
              aria-hidden="true"
            />
            <h2 className="text-sm font-semibold text-ink-primary">
              Suspicious Auth Activity (24h)
            </h2>
          </div>
          {dashboard.suspicious_activity.length === 0 ? (
            <EmptyState
              icon={<ShieldCheck className="h-4 w-4" aria-hidden="true" />}
              title="No repeated failure spikes"
              description="Actors with >= 2 failed login attempts in 24h appear here."
            />
          ) : (
            <ul className="divide-y divide-border text-xs">
              {dashboard.suspicious_activity.map((item, idx) => (
                <li
                  key={`${item.email_attempted}-${idx}`}
                  className="flex items-center justify-between gap-2 py-2.5"
                >
                  <div>
                    <p className="font-medium text-ink-primary">
                      {item.email_attempted}
                    </p>
                    <p className="font-mono text-[11px] text-ink-muted">
                      IP: {item.ip_address ?? "Unknown"}
                    </p>
                  </div>
                  <div className="text-right">
                    <span className="font-mono font-semibold text-risk-high">
                      {item.failed_attempts_24h} failures
                    </span>
                    {item.locked ? (
                      <p className="text-[10px] font-medium text-risk-high">
                        LOCKED
                      </p>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
          <div className="mb-3 flex items-center gap-2">
            <AlertTriangle
              className="h-4 w-4 text-risk-medium"
              aria-hidden="true"
            />
            <h2 className="text-sm font-semibold text-ink-primary">
              Recent Rate-Limit &amp; Lockout Events
            </h2>
          </div>
          {dashboard.rate_limit_events.length === 0 ? (
            <EmptyState
              icon={<CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
              title="No rate-limit triggers"
              description="Upload rate-limit and lockout events appear here."
            />
          ) : (
            <ul className="divide-y divide-border text-xs">
              {dashboard.rate_limit_events.map((ev) => (
                <li
                  key={ev.id}
                  className="flex items-center justify-between gap-2 py-2.5"
                >
                  <div>
                    <p className="font-mono font-medium text-ink-primary">
                      {ev.action}
                    </p>
                    <p className="text-[11px] text-ink-muted">
                      User: {ev.user_id ?? "anonymous"} · IP:{" "}
                      {ev.ip_address ?? "Unknown"}
                    </p>
                  </div>
                  <span className="font-mono text-[11px] text-ink-muted">
                    {new Date(ev.created_at).toLocaleString()}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {/* User Management */}
      <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Users className="h-4 w-4 text-accent" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-ink-primary">
              User Management
            </h2>
          </div>
          <input
            type="search"
            value={userSearch}
            onChange={(e) => setUserSearch(e.target.value)}
            placeholder="Filter users by email or name..."
            aria-label="Filter users"
            className="w-64 rounded-md border border-border-strong bg-elevated px-3 py-1.5 text-xs text-ink-primary"
          />
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-elevated uppercase text-ink-muted">
              <tr>
                <th className="px-3 py-2.5">User</th>
                <th className="px-3 py-2.5">Role</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3 py-2.5">Docs / Sessions</th>
                <th className="px-3 py-2.5 text-right">Controls</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="px-3 py-2.5">
                    <p className="font-medium text-ink-primary">
                      {u.full_name}
                    </p>
                    <p className="font-mono text-[11px] text-ink-muted">
                      {u.email}
                    </p>
                  </td>
                  <td className="px-3 py-2.5 font-mono">{u.role}</td>
                  <td className="px-3 py-2.5">
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                        u.is_active
                          ? "border-risk-low-border bg-risk-low-bg/50 text-risk-low"
                          : "border-risk-high-border bg-risk-high-bg/50 text-risk-high"
                      }`}
                    >
                      {u.is_active ? "Active" : "Deactivated"}
                    </span>
                    {u.locked_until ? (
                      <span className="ml-1.5 rounded-full border border-risk-high-border bg-risk-high-bg/50 px-2 py-0.5 text-[10px] text-risk-high">
                        Locked
                      </span>
                    ) : null}
                  </td>
                  <td className="px-3 py-2.5 font-mono text-ink-secondary">
                    {u.document_count} / {u.active_session_count}
                  </td>
                  <td className="px-3 py-2.5 text-right">
                    <div className="inline-flex items-center gap-1.5">
                      {u.locked_until || u.failed_login_attempts > 0 ? (
                        <button
                          type="button"
                          disabled={updatingUserId === u.id}
                          onClick={() =>
                            void handleUserUpdate(u.id, { unlock_account: true })
                          }
                          className="rounded-sm border border-border bg-elevated px-2 py-1 text-[11px] hover:border-border-strong"
                        >
                          Unlock
                        </button>
                      ) : null}
                      <button
                        type="button"
                        disabled={updatingUserId === u.id}
                        onClick={() =>
                          void handleUserUpdate(u.id, {
                            is_active: !u.is_active,
                          })
                        }
                        className="rounded-sm border border-border bg-elevated px-2 py-1 text-[11px] hover:border-border-strong"
                      >
                        {u.is_active ? "Deactivate" : "Activate"}
                      </button>
                      <button
                        type="button"
                        disabled={updatingUserId === u.id}
                        onClick={() =>
                          void handleUserUpdate(u.id, {
                            role: u.role === "admin" ? "user" : "admin",
                          })
                        }
                        className="rounded-sm border border-border bg-elevated px-2 py-1 text-[11px] hover:border-border-strong"
                      >
                        {u.role === "admin" ? "Make User" : "Make Admin"}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Read-Only Hash-Chained Audit Log Viewer */}
      <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-ink-primary">
              Read-Only Hash-Chained Audit Log Viewer
            </h2>
            <p className="text-xs text-ink-secondary">
              Each entry stores a SHA-256 chain digest over its sequence number,
              previous hash, and canonical metadata.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {chainStatus ? (
              <span
                className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                  chainStatus.valid
                    ? "border-risk-low-border bg-risk-low-bg/50 text-risk-low"
                    : "border-risk-high-border bg-risk-high-bg/50 text-risk-high"
                }`}
              >
                {chainStatus.valid ? (
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                {chainStatus.valid
                  ? `Chain Valid (${chainStatus.verified_entries} verified)`
                  : `Tamper Alert: ${chainStatus.broken_reason ?? "Mismatch"}`}
              </span>
            ) : null}

            <button
              type="button"
              disabled={verifying}
              onClick={() => void handleVerifyChain()}
              className="rounded-md bg-accent px-3 py-1.5 text-xs font-medium text-accent-foreground hover:bg-accent-hover disabled:opacity-60"
            >
              {verifying ? "Verifying..." : "Verify Hash Chain"}
            </button>

            <input
              type="search"
              value={actionFilter}
              onChange={(e) => {
                setActionFilter(e.target.value);
                setPage(1);
              }}
              placeholder="Filter action (e.g. auth., document.)"
              aria-label="Filter audit log action"
              className="w-56 rounded-md border border-border-strong bg-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-elevated uppercase text-ink-muted">
              <tr>
                <th className="px-3 py-2">Seq</th>
                <th className="px-3 py-2">Action</th>
                <th className="px-3 py-2">Resource</th>
                <th className="px-3 py-2">Entry Hash</th>
                <th className="px-3 py-2">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border font-mono">
              {auditPage?.items.map((row) => (
                <tr key={row.id}>
                  <td className="px-3 py-2 text-ink-secondary">
                    #{row.sequence_number ?? "legacy"}
                  </td>
                  <td className="px-3 py-2 font-semibold text-ink-primary">
                    {row.action}
                  </td>
                  <td className="px-3 py-2 text-ink-secondary">
                    {row.resource_type}
                    {row.resource_id ? `:${row.resource_id.slice(0, 8)}` : ""}
                  </td>
                  <td
                    className="px-3 py-2 text-ink-muted"
                    title={row.entry_hash ?? "Pre-chain legacy entry"}
                  >
                    {row.entry_hash ? `${row.entry_hash.slice(0, 14)}...` : "—"}
                  </td>
                  <td className="px-3 py-2 text-ink-muted">
                    {new Date(row.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {auditPage && auditPage.total_pages > 1 ? (
          <div className="mt-3 flex items-center justify-between text-xs text-ink-secondary">
            <span>
              Page {auditPage.page} of {auditPage.total_pages} ({auditPage.total}{" "}
              entries)
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="rounded-sm border border-border bg-elevated px-2.5 py-1 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= auditPage.total_pages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded-sm border border-border bg-elevated px-2.5 py-1 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        ) : null}
      </section>
    </div>
  );
}
