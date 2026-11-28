import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CheckCircle2, KeyRound } from "lucide-react";
import { AuthShell } from "../../components/auth/AuthShell";
import { ErrorState, LoadingSkeleton } from "../../components/ui";
import { useAuth } from "../../hooks/useAuth";
import { verifyEmail } from "../../services/authApi";

export function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const { refreshUser } = useAuth();
  const initialToken = searchParams.get("token") ?? "";

  const [token, setToken] = useState(initialToken);
  const [submitting, setSubmitting] = useState(Boolean(initialToken));
  const [verifiedEmail, setVerifiedEmail] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const runVerification = useCallback(
    async (rawToken: string) => {
      setError(null);
      setSubmitting(true);
      try {
        const user = await verifyEmail(rawToken.trim());
        setVerifiedEmail(user.email);
        await refreshUser();
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Email verification failed.",
        );
      } finally {
        setSubmitting(false);
      }
    },
    [refreshUser],
  );

  useEffect(() => {
    if (initialToken) {
      void runVerification(initialToken);
    }
  }, [initialToken, runVerification]);

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void runVerification(token);
  }

  return (
    <AuthShell
      title="Verify your email"
      subtitle="Confirm your email address using your single-use verification token."
    >
      {submitting ? (
        <LoadingSkeleton lines={3} showHeader={false} />
      ) : verifiedEmail ? (
        <div className="space-y-4">
          <div className="flex items-start gap-3 rounded-lg border border-risk-low-border bg-risk-low-bg/50 p-4">
            <CheckCircle2
              className="mt-0.5 h-4 w-4 shrink-0 text-risk-low"
              aria-hidden="true"
            />
            <p className="text-sm text-ink-primary">
              Email <span className="font-medium">{verifiedEmail}</span> is now
              verified.
            </p>
          </div>
          <Link
            to="/"
            className="block w-full rounded-md bg-accent px-4 py-2.5 text-center text-sm font-medium text-accent-foreground shadow-sm transition-colors hover:bg-accent-hover"
          >
            Continue to workspace
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          {error ? (
            <ErrorState title="Verification failed" message={error} />
          ) : null}

          <div>
            <label
              htmlFor="verify-token"
              className="mb-1.5 block text-xs font-medium text-ink-secondary"
            >
              Verification token
            </label>
            <div className="relative">
              <KeyRound
                className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted"
                aria-hidden="true"
              />
              <input
                id="verify-token"
                type="text"
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder="Paste token from verification link"
                className="w-full rounded-md border border-border-strong bg-elevated py-2 pl-9 pr-3 font-mono text-xs text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
              />
            </div>
          </div>

          <button
            type="submit"
            className="w-full rounded-md bg-accent px-4 py-2.5 text-sm font-medium text-accent-foreground shadow-sm transition-colors hover:bg-accent-hover"
          >
            Verify email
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
      )}
    </AuthShell>
  );
}
