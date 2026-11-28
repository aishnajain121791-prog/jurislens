import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import type { AppRouteMeta } from "../config/navigation";
import { EmptyState } from "../components/ui";

export interface ComingSoonPageProps {
  route: AppRouteMeta;
}

export function ComingSoonPage({ route }: ComingSoonPageProps) {
  const Icon = route.icon;

  return (
    <div className="space-y-section">
      <EmptyState
        icon={<Icon className="h-6 w-6" aria-hidden="true" />}
        badge="Coming soon"
        title={`${route.label} Workspace`}
        description={route.description}
        action={
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 rounded-md bg-accent px-4 py-2 text-xs font-medium text-accent-foreground shadow-sm transition-colors hover:bg-accent-hover"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Back to Dashboard
          </Link>
        }
      />

      <p className="text-center text-xs text-ink-muted">
        Informational research assistant only — not legal advice.
      </p>
    </div>
  );
}
