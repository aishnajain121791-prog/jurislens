import { useCallback, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { findRouteByPath } from "../../config/navigation";
import { useAuth } from "../../hooks/useAuth";
import type { UseBackendHealthResult } from "../../hooks/useBackendHealth";
import { useTheme } from "../../hooks/useTheme";
import { useToast } from "../../hooks/useToast";
import { Navbar } from "./Navbar";
import { Sidebar } from "./Sidebar";

export interface AppLayoutProps {
  health: UseBackendHealthResult;
}

export function AppLayout({ health }: AppLayoutProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const currentRoute = findRouteByPath(location.pathname);
  const { theme, toggleTheme } = useTheme();
  const { pushToast } = useToast();
  const { user, logout } = useAuth();

  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleManualHealthCheck = useCallback(async () => {
    const ok = await health.refresh();
    if (ok) {
      pushToast({
        tone: "success",
        title: "Backend connection verified",
        description: "GET /api/health responded with status ok.",
      });
    } else {
      pushToast({
        tone: "error",
        title: "Backend unreachable",
        description:
          "Could not reach GET /api/health. Verify the API server is running.",
      });
    }
  }, [health, pushToast]);

  const handleLogout = useCallback(async () => {
    await logout();
    pushToast({
      tone: "info",
      title: "Signed out",
      description: "Your server-side session has been invalidated.",
    });
    navigate("/login", { replace: true });
  }, [logout, navigate, pushToast]);

  return (
    <div className="flex min-h-screen bg-canvas text-ink-primary">
      <Sidebar
        collapsed={sidebarCollapsed}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <Navbar
          currentRoute={currentRoute}
          sidebarCollapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
          onOpenMobile={() => setMobileOpen(true)}
          theme={theme}
          onToggleTheme={toggleTheme}
          healthState={health.state}
          healthVersion={health.data?.version}
          latencyMs={health.latencyMs}
          onRefreshHealth={() => void handleManualHealthCheck()}
          user={user}
          onLogout={() => void handleLogout()}
        />

        <main className="flex-1 overflow-y-auto px-4 py-page-y lg:px-page-x">
          <div className="mx-auto max-w-6xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
