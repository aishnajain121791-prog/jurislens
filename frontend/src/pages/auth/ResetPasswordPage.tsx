import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { KeyRound, Lock } from "lucide-react";
import { AuthShell } from "../../components/auth/AuthShell";
import { PasswordChecklist } from "../../components/auth/PasswordChecklist";
import { evaluatePasswordRules } from "../../utils/passwordRules";
import { ErrorState } from "../../components/ui";
import { useToast } from "../../hooks/useToast";
import { resetPassword } from "../../services/authApi";

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { pushToast } = useToast();

  const [token, setToken] = useState(searchParams.get("token") ?? "");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const allRulesMet = evaluatePasswordRules(newPassword).every(
    (rule) => rule.met,
  );

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);

    if (!allRulesMet) {
      setError("Please satisfy all password strength requirements.");
      return;
    }

    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await resetPassword(token.trim(), newPassword);
      pushToast({
        tone: "success",
        title: "Password updated",
        description: res.message,
      });
      navigate("/login", { replace: true });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to reset password.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthShell
      title="Set a new password"
      subtitle="Single-use reset tokens invalidate all prior sessions upon completion."
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error ? <ErrorState title="Reset failed" message={error} /> : null}

        <div>
          <label
            htmlFor="reset-token"
            className="mb-1.5 block text-xs font-medium text-ink-secondary"
          >
            Reset token
          </label>
          <div className="relative">
            <KeyRound
              className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted"
              aria-hidden="true"
            />
            <input
              id="reset-token"
              type="text"
              required
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Paste token from reset link"
              className="w-full rounded-md border border-border-strong bg-elevated py-2 pl-9 pr-3 font-mono text-xs text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label
            htmlFor="reset-password"
            className="mb-1.5 block text-xs font-medium text-ink-secondary"
          >
            New password
          </label>
          <div className="relative">
            <Lock
              className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted"
              aria-hidden="true"
            />
            <input
              id="reset-password"
              type="password"
              required
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Enter new strong password"
              className="w-full rounded-md border border-border-strong bg-elevated py-2 pl-9 pr-3 text-sm text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
            />
          </div>
          <PasswordChecklist password={newPassword} />
        </div>

        <div>
          <label
            htmlFor="reset-confirm"
            className="mb-1.5 block text-xs font-medium text-ink-secondary"
          >
            Confirm new password
          </label>
          <div className="relative">
            <Lock
              className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted"
              aria-hidden="true"
            />
            <input
              id="reset-confirm"
              type="password"
              required
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Repeat new password"
              className="w-full rounded-md border border-border-strong bg-elevated py-2 pl-9 pr-3 text-sm text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
            />
          </div>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-md bg-accent px-4 py-2.5 text-sm font-medium text-accent-foreground shadow-sm transition-colors hover:bg-accent-hover disabled:opacity-60"
        >
          {submitting ? "Updating password..." : "Update password"}
        </button>

        <div className="border-t border-border pt-4 text-center text-xs text-ink-secondary">
          <Link
            to="/login"
            className="font-medium text-accent hover:text-accent-hover"
          >
            Back to Sign in
          </Link>
        </div>
      </form>
    </AuthShell>
  );
}
