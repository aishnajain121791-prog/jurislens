import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { KeyRound, Lock, Mail } from "lucide-react";
import { AuthShell } from "../../components/auth/AuthShell";
import { ErrorState } from "../../components/ui";
import { useAuth } from "../../hooks/useAuth";
import { useToast } from "../../hooks/useToast";
import { ApiError } from "../../services/authApi";

export function LoginPage() {
  const { login } = useAuth();
  const { pushToast } = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const fromPath =
    (location.state as { from?: { pathname?: string } } | null)?.from
      ?.pathname || "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [requires2fa, setRequires2fa] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);

    try {
      await login({
        email,
        password,
        ...(requires2fa && totpCode.trim()
          ? { totp_code: totpCode.trim() }
          : {}),
      });
      pushToast({
        tone: "success",
        title: "Signed in",
        description: "Session started with HttpOnly cookie protection.",
      });
      navigate(fromPath, { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.requires2fa) {
        setRequires2fa(true);
        setError("Enter the 6-digit code from your authenticator app.");
      } else {
        setError(
          err instanceof Error ? err.message : "Unable to sign in right now.",
        );
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthShell
      title="Sign in to JurisLens"
      subtitle="Access your legal document research workspace."
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error ? <ErrorState title="Sign-in failed" message={error} /> : null}

        <div>
          <label
            htmlFor="login-email"
            className="mb-1.5 block text-xs font-medium text-ink-secondary"
          >
            Email address
          </label>
          <div className="relative">
            <Mail
              className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted"
              aria-hidden="true"
            />
            <input
              id="login-email"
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

        <div>
          <div className="mb-1.5 flex items-center justify-between">
            <label
              htmlFor="login-password"
              className="block text-xs font-medium text-ink-secondary"
            >
              Password
            </label>
            <Link
              to="/forgot-password"
              className="text-xs font-medium text-accent hover:text-accent-hover"
            >
              Forgot password?
            </Link>
          </div>
          <div className="relative">
            <Lock
              className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted"
              aria-hidden="true"
            />
            <input
              id="login-password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              className="w-full rounded-md border border-border-strong bg-elevated py-2 pl-9 pr-3 text-sm text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
            />
          </div>
        </div>

        {requires2fa ? (
          <div>
            <label
              htmlFor="login-totp"
              className="mb-1.5 block text-xs font-medium text-ink-secondary"
            >
              Two-Factor Authentication Code
            </label>
            <div className="relative">
              <KeyRound
                className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted"
                aria-hidden="true"
              />
              <input
                id="login-totp"
                type="text"
                inputMode="numeric"
                required
                autoComplete="one-time-code"
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                placeholder="123456"
                className="w-full rounded-md border border-border-strong bg-elevated py-2 pl-9 pr-3 font-mono text-sm text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
              />
            </div>
          </div>
        ) : null}

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-md bg-accent px-4 py-2.5 text-sm font-medium text-accent-foreground shadow-sm transition-colors hover:bg-accent-hover disabled:opacity-60"
        >
          {submitting ? "Signing in..." : "Sign in"}
        </button>
      </form>

      <div className="mt-5 border-t border-border pt-4 text-center text-xs text-ink-secondary">
        Need an account?{" "}
        <Link
          to="/register"
          className="font-medium text-accent hover:text-accent-hover"
        >
          Create account
        </Link>
      </div>
    </AuthShell>
  );
}
