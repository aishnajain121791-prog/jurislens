import type { ReactNode } from "react";
import { Moon, Scale, Sun } from "lucide-react";
import { useTheme } from "../../hooks/useTheme";

export interface AuthShellProps {
  title: string;
  subtitle: string;
  children: ReactNode;
}

export function AuthShell({ title, subtitle, children }: AuthShellProps) {
  const { theme, toggleTheme } = useTheme();

  return (
    <div className="flex min-h-screen flex-col justify-between bg-canvas px-4 py-6 text-ink-primary">
      <div className="mx-auto flex w-full max-w-md items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-accent text-accent-foreground shadow-sm">
            <Scale className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-tight text-ink-primary">
              JurisLens
            </p>
            <p className="text-[11px] font-medium text-ink-muted">
              Legal Document Intelligence
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={toggleTheme}
          aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
          className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-border bg-surface text-ink-secondary transition-colors hover:border-border-strong hover:text-ink-primary"
        >
          {theme === "dark" ? (
            <Sun className="h-4 w-4" aria-hidden="true" />
          ) : (
            <Moon className="h-4 w-4" aria-hidden="true" />
          )}
        </button>
      </div>

      <main className="mx-auto my-8 w-full max-w-md">
        <div className="rounded-xl border border-border bg-surface p-6 shadow-md sm:p-7">
          <div className="mb-6">
            <h1 className="text-xl font-semibold tracking-tight text-ink-primary">
              {title}
            </h1>
            <p className="mt-1 text-sm text-ink-secondary">{subtitle}</p>
          </div>
          {children}
        </div>
      </main>

      <footer className="mx-auto w-full max-w-md text-center text-xs text-ink-muted">
        Informational research assistant only — not legal advice.
      </footer>
    </div>
  );
}
