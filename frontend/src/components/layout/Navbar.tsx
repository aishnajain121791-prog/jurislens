import {
  LogOut,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  Sun,
} from "lucide-react";
import type { AppRouteMeta } from "../../config/navigation";
import type { ThemeMode } from "../../hooks/useTheme";
import type { User } from "../../types/auth";
import type { ConnectionState } from "../../types/health";

export interface NavbarProps {
  currentRoute: AppRouteMeta;
  sidebarCollapsed: boolean;
  onToggleCollapse: () => void;
  onOpenMobile: () => void;
  theme: ThemeMode;
  onToggleTheme: () => void;
  healthState: ConnectionState;
  healthVersion?: string;
  latencyMs: number | null;
  onRefreshHealth: () => void;
  user: User | null;
  onLogout: () => void;
}

const STATUS_CONFIG: Record<
  ConnectionState,
  { label: string; dotClass: string; badgeClass: string }
> = {
  checking: {
    label: "Checking API",
    dotClass: "bg-risk-medium animate-pulse",
    badgeClass: "border-risk-medium-border bg-risk-medium-bg/50 text-ink-primary",
  },
  connected: {
    label: "API Connected",
    dotClass: "bg-risk-low",
    badgeClass: "border-risk-low-border bg-risk-low-bg/50 text-ink-primary",
  },
  disconnected: {
    label: "API Offline",
    dotClass: "bg-risk-high",
    badgeClass: "border-risk-high-border bg-risk-high-bg/50 text-ink-primary",
  },
};

export function Navbar({
  currentRoute,
  sidebarCollapsed,
  onToggleCollapse,
  onOpenMobile,
  theme,
  onToggleTheme,
  healthState,
  healthVersion,
  latencyMs,
  onRefreshHealth,
  user,
  onLogout,
}: NavbarProps) {
  const statusUi = STATUS_CONFIG[healthState];

  return (
    <header className="flex h-navbar shrink-0 items-center justify-between border-b border-border bg-surface px-4 lg:px-page-x">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobile}
          aria-label="Open navigation menu"
          className="rounded-md border border-border bg-elevated p-1.5 text-ink-secondary transition-colors hover:text-ink-primary lg:hidden"
        >
          <Menu className="h-4 w-4" aria-hidden="true" />
        </button>

        <button
          type="button"
          onClick={onToggleCollapse}
          aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="hidden rounded-md border border-border bg-elevated p-1.5 text-ink-secondary transition-colors hover:text-ink-primary lg:inline-flex"
        >
          {sidebarCollapsed ? (
            <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
          ) : (
            <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
          )}
        </button>

        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h1 className="truncate text-base font-semibold text-ink-primary">
              {currentRoute.label}
            </h1>
            {currentRoute.comingSoon ? (
              <span className="rounded-full border border-border bg-elevated px-2 py-0.5 text-[11px] font-medium text-ink-secondary">
                Coming soon
              </span>
            ) : null}
          </div>
        </div>
      </div>

      <div className="flex items-center gap-2.5">
        <div
          data-testid="backend-status-pill"
          className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium ${statusUi.badgeClass}`}
        >
          <span
            className={`h-2 w-2 rounded-full ${statusUi.dotClass}`}
            aria-hidden="true"
          />
          <span>{statusUi.label}</span>
          {healthState === "connected" && healthVersion ? (
            <span className="hidden font-mono text-[11px] text-ink-secondary sm:inline">
              v{healthVersion}
              {latencyMs !== null ? ` · ${latencyMs}ms` : ""}
            </span>
          ) : null}
          <button
            type="button"
            onClick={onRefreshHealth}
            aria-label="Refresh backend connection status"
            title="Check backend health"
            className="ml-0.5 rounded-full p-0.5 text-ink-secondary transition-colors hover:bg-surface hover:text-ink-primary"
          >
            <RefreshCw
              className={`h-3 w-3 ${healthState === "checking" ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
          </button>
        </div>

        <button
          type="button"
          onClick={onToggleTheme}
          aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
          title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
          className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-border bg-elevated text-ink-secondary transition-colors hover:border-border-strong hover:text-ink-primary"
        >
          {theme === "dark" ? (
            <Sun className="h-4 w-4" aria-hidden="true" />
          ) : (
            <Moon className="h-4 w-4" aria-hidden="true" />
          )}
        </button>

        {user ? (
          <div className="flex items-center gap-2 border-l border-border pl-2.5">
            <div className="hidden text-right md:block">
              <p className="max-w-[140px] truncate text-xs font-medium text-ink-primary">
                {user.full_name}
              </p>
              <p className="font-mono text-[10px] uppercase text-ink-muted">
                {user.role}
              </p>
            </div>
            <button
              type="button"
              onClick={onLogout}
              aria-label="Sign out"
              title="Sign out"
              className="inline-flex items-center gap-1.5 rounded-md border border-border bg-elevated px-2.5 py-1.5 text-xs font-medium text-ink-secondary transition-colors hover:border-border-strong hover:text-ink-primary"
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        ) : null}
      </div>
    </header>
  );
}
