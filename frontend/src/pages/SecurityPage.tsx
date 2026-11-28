import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  Activity,
  History,
  KeyRound,
  Lock,
  MonitorSmartphone,
  Shield,
  ShieldOff,
} from "lucide-react";
import { PasswordChecklist } from "../components/auth/PasswordChecklist";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useToast } from "../hooks/useToast";
import {
  disableTwoFactor,
  enableTwoFactor,
  setupTwoFactor,
} from "../services/authApi";
import {
  changePassword,
  fetchActiveSessions,
  fetchLoginHistory,
  fetchSecurityEvents,
  revokeOtherSessions,
  revokeSession,
} from "../services/workspaceApi";
import type { TwoFactorSetupResponse } from "../types/auth";
import type {
  ActiveSessionItem,
  LoginHistoryItem,
  SecurityEventItem,
} from "../types/workspace";

export function SecurityPage() {
  const { user, setUser } = useAuth();
  const { pushToast } = useToast();

  const [sessions, setSessions] = useState<ActiveSessionItem[]>([]);
  const [loginHistory, setLoginHistory] = useState<LoginHistoryItem[]>([]);
  const [events, setEvents] = useState<SecurityEventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [changingPwd, setChangingPwd] = useState(false);

  const [setupData, setSetupData] = useState<TwoFactorSetupResponse | null>(
    null,
  );
  const [totpCode, setTotpCode] = useState("");
  const [disablePassword, setDisablePassword] = useState("");
  const [disableCode, setDisableCode] = useState("");
  const [busy2fa, setBusy2fa] = useState(false);

  const loadSecurity = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sess, logins, audit] = await Promise.all([
        fetchActiveSessions(),
        fetchLoginHistory(),
        fetchSecurityEvents(),
      ]);
      setSessions(sess);
      setLoginHistory(logins);
      setEvents(audit);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load security center.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSecurity();
  }, [loadSecurity]);

  async function handleRevokeSession(sessionId: string) {
    try {
      await revokeSession(sessionId);
      pushToast({ tone: "info", title: "Session revoked" });
      await loadSecurity();
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Failed to revoke session",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    }
  }

  async function handleRevokeOthers() {
    try {
      const res = await revokeOtherSessions();
      pushToast({ tone: "success", title: res.message });
      await loadSecurity();
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Failed to revoke sessions",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    }
  }

  async function handleChangePassword(e: FormEvent) {
    e.preventDefault();
    setChangingPwd(true);
    try {
      const res = await changePassword(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      pushToast({ tone: "success", title: res.message });
      await loadSecurity();
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Password change failed",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setChangingPwd(false);
    }
  }

  async function handleInit2fa() {
    setBusy2fa(true);
    try {
      const data = await setupTwoFactor();
      setSetupData(data);
    } catch (err) {
      pushToast({
        tone: "error",
        title: "2FA initialization failed",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setBusy2fa(false);
    }
  }

  async function handleEnable2fa(e: FormEvent) {
    e.preventDefault();
    setBusy2fa(true);
    try {
      const updated = await enableTwoFactor(totpCode.trim());
      setUser(updated);
      setSetupData(null);
      setTotpCode("");
      pushToast({ tone: "success", title: "2FA enabled" });
      await loadSecurity();
    } catch (err) {
      pushToast({
        tone: "error",
        title: "2FA verification failed",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setBusy2fa(false);
    }
  }

  async function handleDisable2fa(e: FormEvent) {
    e.preventDefault();
    setBusy2fa(true);
    try {
      const updated = await disableTwoFactor(
        disablePassword,
        disableCode.trim(),
      );
      setUser(updated);
      setDisablePassword("");
      setDisableCode("");
      pushToast({ tone: "info", title: "2FA disabled" });
      await loadSecurity();
    } catch (err) {
      pushToast({
        tone: "error",
        title: "2FA disable failed",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setBusy2fa(false);
    }
  }

  if (loading) {
    return <LoadingSkeleton lines={6} showHeader />;
  }

  if (error || !user) {
    return (
      <ErrorState
        title="Security center unavailable"
        message={error ?? "Sign in required."}
        onRetry={() => void loadSecurity()}
      />
    );
  }

  return (
    <div className="space-y-section">
      {/* Active Sessions */}
      <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent-subtle text-accent">
              <MonitorSmartphone className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-ink-primary">
                Active Sessions
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Server-side HttpOnly sessions currently authorized for your
                account.
              </p>
            </div>
          </div>

          {sessions.length > 1 ? (
            <button
              type="button"
              onClick={() => void handleRevokeOthers()}
              className="inline-flex items-center gap-1.5 rounded-md border border-risk-high-border bg-risk-high-bg/50 px-3 py-1.5 text-xs font-medium text-risk-high hover:bg-risk-high-bg"
            >
              <ShieldOff className="h-3.5 w-3.5" aria-hidden="true" />
              Revoke Other Sessions
            </button>
          ) : null}
        </div>

        <div className="mt-4 divide-y divide-border border-t border-border">
          {sessions.map((sess) => (
            <div
              key={sess.id}
              className="flex flex-wrap items-center justify-between gap-3 py-3 text-xs"
            >
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <span className="font-mono font-semibold text-ink-primary">
                    {sess.ip_address ?? "Unknown IP"}
                  </span>
                  {sess.is_current ? (
                    <span className="rounded-full border border-risk-low-border bg-risk-low-bg/60 px-2 py-0.5 text-[10px] font-medium text-risk-low">
                      Current Session
                    </span>
                  ) : null}
                </div>
                <p className="max-w-xl truncate text-[11px] text-ink-muted">
                  {sess.user_agent ?? "No user-agent reported"}
                </p>
                <p className="text-[11px] text-ink-secondary">
                  Last active: {new Date(sess.last_seen_at).toLocaleString()} ·
                  Expires: {new Date(sess.expires_at).toLocaleDateString()}
                </p>
              </div>

              {!sess.is_current ? (
                <button
                  type="button"
                  onClick={() => void handleRevokeSession(sess.id)}
                  className="rounded-md border border-border bg-elevated px-3 py-1.5 text-xs font-medium text-risk-high hover:border-risk-high-border"
                >
                  Revoke
                </button>
              ) : null}
            </div>
          ))}
        </div>
      </section>

      {/* Password Change + TOTP 2FA */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent-subtle text-accent">
              <Lock className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-ink-primary">
                Change Password
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Uses Argon2id hashing and revokes all other active sessions.
              </p>
            </div>
          </div>

          <form
            onSubmit={handleChangePassword}
            className="mt-4 space-y-3 border-t border-border pt-4"
          >
            <div>
              <label
                htmlFor="sec-current-pwd"
                className="mb-1 block text-xs font-medium text-ink-secondary"
              >
                Current Password
              </label>
              <input
                id="sec-current-pwd"
                type="password"
                required
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 text-sm text-ink-primary focus:border-accent focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="sec-new-pwd"
                className="mb-1 block text-xs font-medium text-ink-secondary"
              >
                New Password
              </label>
              <input
                id="sec-new-pwd"
                type="password"
                required
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 text-sm text-ink-primary focus:border-accent focus:outline-none"
              />
            </div>

            <PasswordChecklist password={newPassword} email={user.email} />

            <button
              type="submit"
              disabled={changingPwd}
              className="rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground shadow-sm hover:bg-accent-hover disabled:opacity-60"
            >
              {changingPwd ? "Updating..." : "Update Password"}
            </button>
          </form>
        </section>

        <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-start gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent-subtle text-accent">
                <Shield className="h-4 w-4" aria-hidden="true" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-ink-primary">
                  Two-Factor Authentication (TOTP)
                </h2>
                <p className="mt-0.5 text-xs text-ink-secondary">
                  RFC 6238 authenticator-app protection for logins and account
                  deletion.
                </p>
              </div>
            </div>
            <span
              className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                user.is_2fa_enabled
                  ? "border-risk-low-border bg-risk-low-bg/50 text-risk-low"
                  : "border-border bg-elevated text-ink-secondary"
              }`}
            >
              {user.is_2fa_enabled ? "Enabled" : "Not enabled"}
            </span>
          </div>

          {!user.is_2fa_enabled ? (
            <div className="mt-4 border-t border-border pt-4">
              {!setupData ? (
                <button
                  type="button"
                  disabled={busy2fa}
                  onClick={() => void handleInit2fa()}
                  className="inline-flex items-center gap-2 rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground hover:bg-accent-hover disabled:opacity-60"
                >
                  <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
                  {busy2fa ? "Generating secret..." : "Set up TOTP 2FA"}
                </button>
              ) : (
                <form onSubmit={handleEnable2fa} className="space-y-3">
                  <div className="rounded-md border border-border bg-elevated p-3 text-xs">
                    <p className="font-medium text-ink-primary">
                      Authenticator Secret:
                    </p>
                    <p className="mt-1 select-all break-all font-mono text-ink-primary">
                      {setupData.secret}
                    </p>
                    <p className="mt-2 break-all font-mono text-[11px] text-ink-muted">
                      {setupData.provisioning_uri}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-end gap-2">
                    <input
                      type="text"
                      inputMode="numeric"
                      required
                      aria-label="Confirm 6-digit TOTP code"
                      value={totpCode}
                      onChange={(e) => setTotpCode(e.target.value)}
                      placeholder="123456"
                      className="w-36 rounded-md border border-border-strong bg-elevated px-3 py-2 font-mono text-sm text-ink-primary"
                    />
                    <button
                      type="submit"
                      disabled={busy2fa}
                      className="rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground"
                    >
                      Enable 2FA
                    </button>
                  </div>
                </form>
              )}
            </div>
          ) : (
            <form
              onSubmit={handleDisable2fa}
              className="mt-4 space-y-3 border-t border-border pt-4"
            >
              <input
                type="password"
                required
                aria-label="Password to disable 2FA"
                value={disablePassword}
                onChange={(e) => setDisablePassword(e.target.value)}
                placeholder="Current password"
                className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 text-sm text-ink-primary"
              />
              <input
                type="text"
                inputMode="numeric"
                required
                aria-label="Current 6-digit code"
                value={disableCode}
                onChange={(e) => setDisableCode(e.target.value)}
                placeholder="6-digit TOTP code"
                className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 font-mono text-sm text-ink-primary"
              />
              <button
                type="submit"
                disabled={busy2fa}
                className="rounded-md border border-risk-high-border bg-risk-high-bg/50 px-4 py-2 text-xs font-medium text-risk-high hover:bg-risk-high-bg"
              >
                Disable 2FA
              </button>
            </form>
          )}
        </section>
      </div>

      {/* Login History & Recent Security Events */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
          <div className="mb-3 flex items-center gap-2">
            <History className="h-4 w-4 text-accent" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-ink-primary">
              Login History
            </h2>
          </div>
          {loginHistory.length === 0 ? (
            <EmptyState
              icon={<History className="h-4 w-4" aria-hidden="true" />}
              title="No login events recorded"
              description="Authentication attempts appear here."
            />
          ) : (
            <ul className="divide-y divide-border text-xs">
              {loginHistory.map((item) => (
                <li
                  key={item.id}
                  className="flex items-center justify-between gap-2 py-2.5"
                >
                  <div>
                    <span
                      className={`font-medium ${item.success ? "text-risk-low" : "text-risk-high"}`}
                    >
                      {item.success ? "Successful Sign-In" : "Failed Attempt"}
                    </span>
                    {item.failure_reason ? (
                      <span className="ml-2 font-mono text-[11px] text-ink-muted">
                        ({item.failure_reason})
                      </span>
                    ) : null}
                    <p className="text-[11px] text-ink-muted">
                      IP: {item.ip_address ?? "Unknown"}
                    </p>
                  </div>
                  <span className="font-mono text-[11px] text-ink-muted">
                    {new Date(item.created_at).toLocaleString()}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
          <div className="mb-3 flex items-center gap-2">
            <Activity className="h-4 w-4 text-accent" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-ink-primary">
              Recent Security Events
            </h2>
          </div>
          {events.length === 0 ? (
            <EmptyState
              icon={<Activity className="h-4 w-4" aria-hidden="true" />}
              title="No recent security events"
              description="Audit-logged security actions appear here."
            />
          ) : (
            <ul className="divide-y divide-border text-xs">
              {events.map((ev) => (
                <li
                  key={ev.id}
                  className="flex items-center justify-between gap-2 py-2.5"
                >
                  <div>
                    <p className="font-mono font-medium text-ink-primary">
                      {ev.action}
                    </p>
                    <p className="text-[11px] text-ink-muted">
                      {ev.resource_type} · IP: {ev.ip_address ?? "Unknown"}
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
    </div>
  );
}
