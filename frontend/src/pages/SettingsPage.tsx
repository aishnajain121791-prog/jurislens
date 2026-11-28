import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  CheckCircle2,
  Clock,
  Cpu,
  KeyRound,
  Lock,
  MailCheck,
  ShieldCheck,
  Trash2,
  User as UserIcon,
} from "lucide-react";
import { ErrorState, LoadingSkeleton } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useToast } from "../hooks/useToast";
import { resendVerification } from "../services/authApi";
import {
  clearWorkspaceHistory,
  deleteAccount,
  fetchSettings,
  runRetentionNow,
  updateAIConfig,
  updateProfileName,
  updateRetentionPolicy,
} from "../services/workspaceApi";
import type { SettingsResponse } from "../types/workspace";

export function SettingsPage() {
  const { user, setUser, refreshUser } = useAuth();
  const { pushToast } = useToast();
  const navigate = useNavigate();

  const [data, setData] = useState<SettingsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [fullName, setFullName] = useState("");
  const [savingProfile, setSavingProfile] = useState(false);
  const [resending, setResending] = useState(false);

  const [provider, setProvider] = useState<"gemini" | "openai">("gemini");
  const [modelName, setModelName] = useState("");
  const [geminiKey, setGeminiKey] = useState("");
  const [openaiKey, setOpenaiKey] = useState("");
  const [savingAI, setSavingAI] = useState(false);

  const [docRetention, setDocRetention] = useState("");
  const [convRetention, setConvRetention] = useState("");
  const [savingRetention, setSavingRetention] = useState(false);
  const [runningCleanup, setRunningCleanup] = useState(false);

  const [historyScope, setHistoryScope] = useState<
    "conversations" | "analyses" | "all_history"
  >("all_history");
  const [clearingHistory, setClearingHistory] = useState(false);

  const [deletePassword, setDeletePassword] = useState("");
  const [deleteTotp, setDeleteTotp] = useState("");
  const [deleteConfirm, setDeleteConfirm] = useState("");
  const [deletingAccount, setDeletingAccount] = useState(false);

  const loadSettings = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchSettings();
      setData(res);
      setFullName(res.profile.full_name);
      setProvider(res.ai_config.llm_provider);
      setModelName(res.ai_config.llm_model ?? "");
      setDocRetention(
        res.retention.document_retention_days !== null
          ? String(res.retention.document_retention_days)
          : "",
      );
      setConvRetention(
        res.retention.conversation_retention_days !== null
          ? String(res.retention.conversation_retention_days)
          : "",
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load settings.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSettings();
  }, [loadSettings]);

  async function handleSaveProfile(e: FormEvent) {
    e.preventDefault();
    if (!fullName.trim()) return;
    setSavingProfile(true);
    try {
      const updated = await updateProfileName(fullName.trim());
      setData(updated);
      if (user) {
        setUser({ ...user, full_name: updated.profile.full_name });
      }
      pushToast({ tone: "success", title: "Profile updated" });
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Profile update failed",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setSavingProfile(false);
    }
  }

  async function handleResendVerification() {
    setResending(true);
    try {
      const res = await resendVerification();
      pushToast({
        tone: "info",
        title: "Verification link sent",
        description: res.message,
      });
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Could not send verification",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setResending(false);
    }
  }

  async function handleSaveAIConfig(e: FormEvent) {
    e.preventDefault();
    setSavingAI(true);
    try {
      const updated = await updateAIConfig({
        llm_provider: provider,
        llm_model: modelName.trim() || null,
        gemini_api_key: geminiKey.trim() || null,
        openai_api_key: openaiKey.trim() || null,
      });
      setData(updated);
      setGeminiKey("");
      setOpenaiKey("");
      pushToast({
        tone: "success",
        title: "AI configuration saved",
        description: "API keys are encrypted server-side and never returned.",
      });
    } catch (err) {
      pushToast({
        tone: "error",
        title: "AI config save failed",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setSavingAI(false);
    }
  }

  async function handleClearKey(target: "gemini" | "openai") {
    setSavingAI(true);
    try {
      const updated = await updateAIConfig({
        llm_provider: provider,
        llm_model: modelName.trim() || null,
        clear_gemini_api_key: target === "gemini",
        clear_openai_api_key: target === "openai",
      });
      setData(updated);
      pushToast({
        tone: "info",
        title: `Removed stored ${target.toUpperCase()} key`,
      });
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Failed to remove key",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setSavingAI(false);
    }
  }

  async function handleSaveRetention(e: FormEvent) {
    e.preventDefault();
    setSavingRetention(true);
    try {
      const updated = await updateRetentionPolicy({
        document_retention_days: docRetention.trim()
          ? Number(docRetention)
          : null,
        conversation_retention_days: convRetention.trim()
          ? Number(convRetention)
          : null,
      });
      setData(updated);
      pushToast({ tone: "success", title: "Retention policy saved" });
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Retention update failed",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setSavingRetention(false);
    }
  }

  async function handleRunCleanupNow() {
    setRunningCleanup(true);
    try {
      const res = await runRetentionNow();
      await loadSettings();
      pushToast({
        tone: "success",
        title: "Retention cleanup completed",
        description: `Removed ${res.deleted_documents} expired document(s) and ${res.deleted_conversations} conversation(s).`,
      });
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Cleanup failed",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setRunningCleanup(false);
    }
  }

  async function handleClearHistory() {
    setClearingHistory(true);
    try {
      const res = await clearWorkspaceHistory(historyScope);
      pushToast({
        tone: "success",
        title: "History cleared",
        description: `Cleared ${res.cleared_conversations} conversations, ${res.cleared_summaries} summaries, ${res.cleared_clauses} clauses, ${res.cleared_risks} risks.`,
      });
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Failed to clear history",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setClearingHistory(false);
    }
  }

  async function handleDeleteAccount(e: FormEvent) {
    e.preventDefault();
    if (deleteConfirm !== "DELETE") {
      pushToast({
        tone: "warning",
        title: 'Type "DELETE" to confirm account removal',
      });
      return;
    }
    setDeletingAccount(true);
    try {
      await deleteAccount({
        password: deletePassword,
        totp_code: deleteTotp.trim() || undefined,
        confirmation: "DELETE",
      });
      await refreshUser();
      navigate("/login", { replace: true });
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Account deletion failed",
        description: err instanceof Error ? err.message : "Request failed.",
      });
    } finally {
      setDeletingAccount(false);
    }
  }

  if (loading) {
    return <LoadingSkeleton lines={6} showHeader />;
  }

  if (error || !data) {
    return (
      <ErrorState
        title="Settings unavailable"
        message={error ?? "Unable to load settings."}
        onRetry={() => void loadSettings()}
      />
    );
  }

  return (
    <div className="space-y-section">
      {/* Profile & Verification */}
      <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent-subtle text-accent">
              <UserIcon className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-ink-primary">
                Profile &amp; Account
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Manage display identity, email verification status, and security
                shortcuts.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="rounded-full border border-border bg-elevated px-2.5 py-0.5 font-mono text-xs text-ink-primary">
              role: {data.profile.role}
            </span>
            <Link
              to="/security"
              className="inline-flex items-center gap-1 rounded-md border border-border bg-elevated px-2.5 py-1 text-xs font-medium text-ink-primary hover:border-border-strong"
            >
              <ShieldCheck className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
              Security Center
            </Link>
          </div>
        </div>

        <form
          onSubmit={handleSaveProfile}
          className="mt-5 grid gap-4 border-t border-border pt-4 sm:grid-cols-3"
        >
          <div>
            <label
              htmlFor="settings-full-name"
              className="mb-1.5 block text-xs font-medium text-ink-secondary"
            >
              Full Name
            </label>
            <input
              id="settings-full-name"
              type="text"
              required
              minLength={2}
              maxLength={120}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 text-sm text-ink-primary focus:border-accent focus:outline-none"
            />
          </div>

          <div>
            <p className="mb-1.5 text-xs font-medium text-ink-secondary">
              Email Address
            </p>
            <p className="py-2 text-sm font-medium text-ink-primary">
              {data.profile.email}
            </p>
          </div>

          <div>
            <p className="mb-1.5 text-xs font-medium text-ink-secondary">
              Verification
            </p>
            <div className="flex items-center gap-2 py-1.5">
              {data.profile.is_verified ? (
                <span className="inline-flex items-center gap-1 rounded-full border border-risk-low-border bg-risk-low-bg/50 px-2.5 py-0.5 text-xs font-medium text-risk-low">
                  <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                  Verified
                </span>
              ) : (
                <>
                  <span className="inline-flex items-center rounded-full border border-risk-medium-border bg-risk-medium-bg/50 px-2 py-0.5 text-xs font-medium text-risk-medium">
                    Unverified
                  </span>
                  <button
                    type="button"
                    disabled={resending}
                    onClick={() => void handleResendVerification()}
                    className="inline-flex items-center gap-1 rounded-md border border-border bg-elevated px-2.5 py-1 text-xs font-medium text-ink-primary hover:border-border-strong"
                  >
                    <MailCheck className="h-3 w-3" aria-hidden="true" />
                    {resending ? "Sending..." : "Resend link"}
                  </button>
                </>
              )}
            </div>
          </div>

          <div className="sm:col-span-3">
            <button
              type="submit"
              disabled={savingProfile}
              className="rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground shadow-sm hover:bg-accent-hover disabled:opacity-60"
            >
              {savingProfile ? "Saving..." : "Save Profile"}
            </button>
          </div>
        </form>
      </section>

      {/* AI Model & Encrypted Server-Side API Keys */}
      <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent-subtle text-accent">
              <Cpu className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-ink-primary">
                AI Model &amp; Provider Configuration
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                API keys are encrypted with AES-256-GCM server-side and are
                never returned to the browser.
              </p>
            </div>
          </div>

          <span
            className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${data.ai_config.effective_configured
                ? "border-risk-low-border bg-risk-low-bg/50 text-risk-low"
                : "border-risk-medium-border bg-risk-medium-bg/50 text-risk-medium"
              }`}
          >
            {data.ai_config.effective_configured
              ? "Active key available"
              : "No active key"}
          </span>
        </div>

        <form
          onSubmit={handleSaveAIConfig}
          className="mt-5 space-y-4 border-t border-border pt-4"
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="ai-provider-select"
                className="mb-1.5 block text-xs font-medium text-ink-secondary"
              >
                Preferred LLM Provider
              </label>
              <select
                id="ai-provider-select"
                value={provider}
                onChange={(e) =>
                  setProvider(e.target.value as "gemini" | "openai")
                }
                className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 text-sm text-ink-primary focus:border-accent focus:outline-none"
              >
                <option value="gemini">Google Gemini</option>
                <option value="openai">OpenAI</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="ai-model-input"
                className="mb-1.5 block text-xs font-medium text-ink-secondary"
              >
                Model Name Override (optional)
              </label>
              <input
                id="ai-model-input"
                type="text"
                value={modelName}
                onChange={(e) => setModelName(e.target.value)}
                placeholder={
                  provider === "gemini" ? "gemini-2.0-flash" : "gpt-4o-mini"
                }
                className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 font-mono text-sm text-ink-primary focus:border-accent focus:outline-none"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-md border border-border bg-elevated p-3.5">
              <div className="mb-2 flex items-center justify-between gap-2">
                <label
                  htmlFor="gemini-key-input"
                  className="text-xs font-medium text-ink-primary"
                >
                  Gemini API Key
                </label>
                {data.ai_config.has_gemini_api_key ? (
                  <div className="flex items-center gap-2">
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-risk-low">
                      <KeyRound className="h-3 w-3" aria-hidden="true" />
                      Saved (encrypted)
                    </span>
                    <button
                      type="button"
                      disabled={savingAI}
                      onClick={() => void handleClearKey("gemini")}
                      className="text-[11px] text-risk-high hover:underline"
                    >
                      Clear
                    </button>
                  </div>
                ) : (
                  <span className="text-[11px] text-ink-muted">Not set</span>
                )}
              </div>
              <input
                id="gemini-key-input"
                type="password"
                autoComplete="off"
                value={geminiKey}
                onChange={(e) => setGeminiKey(e.target.value)}
                placeholder={
                  data.ai_config.has_gemini_api_key
                    ? "Enter new key to rotate..."
                    : "Enter GEMINI_API_KEY..."
                }
                className="w-full rounded-md border border-border-strong bg-surface px-3 py-1.5 text-xs text-ink-primary focus:border-accent focus:outline-none"
              />
            </div>

            <div className="rounded-md border border-border bg-elevated p-3.5">
              <div className="mb-2 flex items-center justify-between gap-2">
                <label
                  htmlFor="openai-key-input"
                  className="text-xs font-medium text-ink-primary"
                >
                  OpenAI API Key
                </label>
                {data.ai_config.has_openai_api_key ? (
                  <div className="flex items-center gap-2">
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-risk-low">
                      <KeyRound className="h-3 w-3" aria-hidden="true" />
                      Saved (encrypted)
                    </span>
                    <button
                      type="button"
                      disabled={savingAI}
                      onClick={() => void handleClearKey("openai")}
                      className="text-[11px] text-risk-high hover:underline"
                    >
                      Clear
                    </button>
                  </div>
                ) : (
                  <span className="text-[11px] text-ink-muted">Not set</span>
                )}
              </div>
              <input
                id="openai-key-input"
                type="password"
                autoComplete="off"
                value={openaiKey}
                onChange={(e) => setOpenaiKey(e.target.value)}
                placeholder={
                  data.ai_config.has_openai_api_key
                    ? "Enter new key to rotate..."
                    : "Enter OPENAI_API_KEY..."
                }
                className="w-full rounded-md border border-border-strong bg-surface px-3 py-1.5 text-xs text-ink-primary focus:border-accent focus:outline-none"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={savingAI}
            className="rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground shadow-sm hover:bg-accent-hover disabled:opacity-60"
          >
            {savingAI ? "Encrypting & Saving..." : "Save AI Configuration"}
          </button>
        </form>
      </section>

      {/* Data Retention Policy */}
      <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent-subtle text-accent">
              <Clock className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-ink-primary">
                Retention &amp; Scheduled Cleanup
              </h2>
              <p className="mt-0.5 text-xs text-ink-secondary">
                Automatic background cleanup deletes expired files, FAISS
                vectors, BM25 entries, and conversation records.
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={runningCleanup}
            onClick={() => void handleRunCleanupNow()}
            className="rounded-md border border-border bg-elevated px-3 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong disabled:opacity-60"
          >
            {runningCleanup ? "Running sweep..." : "Run Cleanup Now"}
          </button>
        </div>

        <form
          onSubmit={handleSaveRetention}
          className="mt-5 grid gap-4 border-t border-border pt-4 sm:grid-cols-2"
        >
          <div>
            <label
              htmlFor="doc-retention-days"
              className="mb-1.5 block text-xs font-medium text-ink-secondary"
            >
              Document Retention (days, blank = indefinite)
            </label>
            <input
              id="doc-retention-days"
              type="number"
              min={1}
              max={3650}
              value={docRetention}
              onChange={(e) => setDocRetention(e.target.value)}
              placeholder="Indefinite"
              className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 text-sm text-ink-primary focus:border-accent focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="conv-retention-days"
              className="mb-1.5 block text-xs font-medium text-ink-secondary"
            >
              Conversation Retention (days, blank = indefinite)
            </label>
            <input
              id="conv-retention-days"
              type="number"
              min={1}
              max={3650}
              value={convRetention}
              onChange={(e) => setConvRetention(e.target.value)}
              placeholder="Indefinite"
              className="w-full rounded-md border border-border-strong bg-elevated px-3 py-2 text-sm text-ink-primary focus:border-accent focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 sm:col-span-2">
            <button
              type="submit"
              disabled={savingRetention}
              className="rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground shadow-sm hover:bg-accent-hover disabled:opacity-60"
            >
              {savingRetention ? "Saving..." : "Save Retention Policy"}
            </button>
            {data.retention.last_retention_cleanup_at ? (
              <span className="text-xs text-ink-muted">
                Last sweep:{" "}
                {new Date(
                  data.retention.last_retention_cleanup_at,
                ).toLocaleString()}
              </span>
            ) : null}
          </div>
        </form>
      </section>

      {/* Privacy & Security Architecture */}
      <section className="rounded-lg border border-border bg-surface p-card shadow-sm">
        <div className="flex items-start gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent-subtle text-accent">
            <Lock className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-ink-primary">
              Privacy &amp; Data Protection Guarantees
            </h2>
            <p className="mt-0.5 text-xs text-ink-secondary">
              {data.privacy.disclaimer}
            </p>
          </div>
        </div>

        <dl className="mt-4 grid gap-4 border-t border-border pt-4 text-xs sm:grid-cols-2">
          <div>
            <dt className="font-medium text-ink-muted">Encryption at Rest</dt>
            <dd className="mt-1 text-ink-primary">
              {data.privacy.encryption_at_rest} (active key:{" "}
              <span className="font-mono">{data.privacy.active_key_id}</span>)
            </dd>
          </div>
          <div>
            <dt className="font-medium text-ink-muted">Session Policy</dt>
            <dd className="mt-1 text-ink-primary">
              {data.privacy.session_policy}
            </dd>
          </div>
          <div>
            <dt className="font-medium text-ink-muted">Tenant Isolation</dt>
            <dd className="mt-1 text-ink-primary">
              {data.privacy.document_isolation}
            </dd>
          </div>
          <div>
            <dt className="font-medium text-ink-muted">Logging Policy</dt>
            <dd className="mt-1 text-ink-primary">
              {data.privacy.pii_logging_policy}
            </dd>
          </div>
        </dl>
      </section>

      {/* Clear History & Account Deletion */}
      <section className="rounded-lg border border-risk-high-border bg-surface p-card shadow-sm">
        <h2 className="text-base font-semibold text-risk-high">
          Data Clearing &amp; Account Deletion
        </h2>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
          <div className="space-y-1">
            <p className="text-xs font-medium text-ink-primary">
              Clear Workspace History
            </p>
            <p className="text-xs text-ink-secondary">
              Remove conversations and/or cached AI analyses while preserving
              your uploaded documents.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="History clear scope"
              value={historyScope}
              onChange={(e) =>
                setHistoryScope(
                  e.target.value as "conversations" | "analyses" | "all_history",
                )
              }
              className="rounded-md border border-border-strong bg-elevated px-2.5 py-1.5 text-xs text-ink-primary"
            >
              <option value="all_history">Conversations + Analyses</option>
              <option value="conversations">Conversations Only</option>
              <option value="analyses">Cached Analyses Only</option>
            </select>
            <button
              type="button"
              disabled={clearingHistory}
              onClick={() => void handleClearHistory()}
              className="rounded-md border border-border bg-elevated px-3 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong disabled:opacity-60"
            >
              {clearingHistory ? "Clearing..." : "Clear History"}
            </button>
          </div>
        </div>

        <form onSubmit={handleDeleteAccount} className="mt-4 space-y-3">
          <div>
            <p className="text-xs font-semibold text-risk-high">
              Delete Account Permanently
            </p>
            <p className="mt-0.5 text-xs text-ink-secondary">
              Cascading delete removes your account, sessions, encrypted files,
              FAISS/BM25 indexes, conversations, and analyses permanently.
            </p>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <input
              type="password"
              required
              aria-label="Current password to delete account"
              value={deletePassword}
              onChange={(e) => setDeletePassword(e.target.value)}
              placeholder="Current password"
              className="rounded-md border border-border-strong bg-elevated px-3 py-2 text-xs text-ink-primary focus:border-risk-high focus:outline-none"
            />
            {data.profile.is_2fa_enabled ? (
              <input
                type="text"
                inputMode="numeric"
                required
                aria-label="2FA code to delete account"
                value={deleteTotp}
                onChange={(e) => setDeleteTotp(e.target.value)}
                placeholder="6-digit 2FA code"
                className="rounded-md border border-border-strong bg-elevated px-3 py-2 font-mono text-xs text-ink-primary focus:border-risk-high focus:outline-none"
              />
            ) : null}
            <input
              type="text"
              required
              aria-label='Type DELETE to confirm'
              value={deleteConfirm}
              onChange={(e) => setDeleteConfirm(e.target.value)}
              placeholder='Type "DELETE" to confirm'
              className="rounded-md border border-border-strong bg-elevated px-3 py-2 font-mono text-xs text-ink-primary focus:border-risk-high focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={deletingAccount}
            className="inline-flex items-center gap-1.5 rounded-md border border-risk-high-border bg-risk-high-bg/70 px-4 py-2 text-xs font-medium text-risk-high hover:bg-risk-high-bg disabled:opacity-60"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            {deletingAccount ? "Deleting Account..." : "Delete Account"}
          </button>
        </form>
      </section>
    </div>
  );
}
