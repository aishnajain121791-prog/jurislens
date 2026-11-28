import { NavLink } from "react-router-dom";
import { Scale, X } from "lucide-react";
import { APP_ROUTES, NAV_GROUPS } from "../../config/navigation";
import { useAuth } from "../../hooks/useAuth";

export interface SidebarProps {
  collapsed: boolean;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({
  collapsed,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  return (
    <>
      {mobileOpen ? (
        <div
          aria-hidden="true"
          onClick={onCloseMobile}
          className="fixed inset-0 z-30 bg-canvas/70 backdrop-blur-sm lg:hidden"
        />
      ) : null}

      <aside
        aria-label="Primary navigation"
        className={`fixed inset-y-0 left-0 z-40 flex flex-col border-r border-border bg-surface transition-all duration-200 lg:static lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        } ${collapsed ? "lg:w-sidebar-collapsed" : "w-sidebar"}`}
      >
        <div className="flex h-navbar shrink-0 items-center justify-between border-b border-border px-4">
          <NavLink
            to="/"
            onClick={onCloseMobile}
            className="flex items-center gap-2.5 overflow-hidden"
          >
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-accent text-accent-foreground shadow-sm">
              <Scale className="h-4 w-4" aria-hidden="true" />
            </div>
            {!collapsed ? (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold tracking-tight text-ink-primary">
                  JurisLens
                </p>
                <p className="truncate text-[11px] font-medium text-ink-muted">
                  Legal RAG Suite
                </p>
              </div>
            ) : null}
          </NavLink>

          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="rounded-md p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary lg:hidden"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
          {NAV_GROUPS.map((group) => {
            const routes = APP_ROUTES.filter(
              (r) => r.group === group && (!r.adminOnly || isAdmin),
            );
            return (
              <div key={group}>
                {!collapsed ? (
                  <p className="mb-1.5 px-2.5 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                    {group}
                  </p>
                ) : (
                  <div className="mx-auto mb-2 h-px w-6 bg-border" />
                )}

                <ul className="space-y-0.5">
                  {routes.map((route) => {
                    const Icon = route.icon;
                    return (
                      <li key={route.id}>
                        <NavLink
                          to={route.path}
                          end={route.path === "/"}
                          onClick={onCloseMobile}
                          title={collapsed ? route.label : undefined}
                          className={({ isActive }) =>
                            `group flex items-center gap-3 rounded-md px-2.5 py-2 text-sm font-medium transition-colors ${
                              isActive
                                ? "bg-accent-subtle text-accent"
                                : "text-ink-secondary hover:bg-elevated hover:text-ink-primary"
                            } ${collapsed ? "lg:justify-center lg:px-2" : ""}`
                          }
                        >
                          <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                          {!collapsed ? (
                            <span className="flex flex-1 items-center justify-between truncate">
                              <span>{route.label}</span>
                              {route.comingSoon ? (
                                <span className="ml-2 rounded-full border border-border bg-elevated px-1.5 py-0.5 text-[10px] font-medium text-ink-muted">
                                  Soon
                                </span>
                              ) : null}
                            </span>
                          ) : null}
                        </NavLink>
                      </li>
                    );
                  })}
                </ul>
              </div>
            );
          })}
        </nav>

        <div className="shrink-0 border-t border-border p-3">
          {!collapsed ? (
            <div className="rounded-md border border-border bg-elevated p-2.5">
              <p className="text-[11px] font-medium leading-snug text-ink-secondary">
                Informational research assistant only — not legal advice.
              </p>
            </div>
          ) : (
            <div
              title="Informational research assistant only — not legal advice."
              className="mx-auto flex h-8 w-8 items-center justify-center rounded-md border border-border bg-elevated text-[10px] font-semibold text-ink-muted"
            >
              FYI
            </div>
          )}
        </div>
      </aside>
    </>
  );
}
