import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, Mail } from "lucide-react";
import { AuthShell } from "../../components/auth/AuthShell";
import { ErrorState } from "../../components/ui";
import { forgotPassword } from "../../services/authApi";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sentMessage, setSentMessage] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);

    try {
      const res = await forgotPassword(email);
      setSentMessage(res.message);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to process password reset request.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthShell
      title="Reset your password"
      subtitle="Request a single-use, time-limited password reset link."
    >
      {sentMessage ? (
        <div className="space-y-4">
          <div className="flex items-start gap-3 rounded-lg border border-risk-low-border bg-risk-low-bg/50 p-4">
            <CheckCircle2
              className="mt-0.5 h-4 w-4 shrink-0 text-risk-low"
              aria-hidden="true"
            />
            <p className="text-sm text-ink-primary">{sentMessage}</p>
          </div>
          <p className="text-xs text-ink-secondary">
            In development mode, check the backend console output for the
            single-use reset link.
          </p>
          <div className="flex items-center justify-between pt-2 text-xs">
            <Link
              to="/reset-password"
              className="font-medium text-accent hover:text-accent-hover"
            >
              Have a reset token? Enter it here
            </Link>
            <Link
              to="/login"
              className="font-medium text-ink-secondary hover:text-ink-primary"
            >
              Back to Sign in
            </Link>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          {error ? (
            <ErrorState title="Request failed" message={error} />
          ) : null}

          <div>
            <label
              htmlFor="forgot-email"
              className="mb-1.5 block text-xs font-medium text-ink-secondary"
            >
              Account email
            </label>
            <div className="relative">
              <Mail
                className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted"
                aria-hidden="true"
              />
              <input
                id="forgot-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="counsel@firm.com"
                className="w-full rounded-md border border-border-strong bg-elevated py-2 pl-9 pr-3 text-sm text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-md bg-accent px-4 py-2.5 text-sm font-medium text-accent-foreground shadow-sm transition-colors hover:bg-accent-hover disabled:opacity-60"
          >
            {submitting ? "Sending link..." : "Send reset link"}
          </button>

          <div className="border-t border-border pt-4 text-center text-xs text-ink-secondary">
            Remembered your password?{" "}
            <Link
              to="/login"
              className="font-medium text-accent hover:text-accent-hover"
            >
              Sign in
            </Link>
          </div>
        </form>
      )}
    </AuthShell>
  );
}
