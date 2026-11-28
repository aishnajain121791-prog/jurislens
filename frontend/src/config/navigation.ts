import {
  FileText,
  FolderOpen,
  GitCompareArrows,
  LayoutDashboard,
  MessageSquareText,
  Scale,
  Search,
  Settings,
  ShieldAlert,
  ShieldCheck,
  ShieldEllipsis,
  Sparkles,
  UploadCloud,
  type LucideIcon,
} from "lucide-react";

export type NavGroup = "Workspace" | "Analysis" | "System";

export interface AppRouteMeta {
  id: string;
  label: string;
  path: string;
  group: NavGroup;
  icon: LucideIcon;
  description: string;
  comingSoon: boolean;
  adminOnly?: boolean;
}

export const APP_ROUTES: AppRouteMeta[] = [
  {
    id: "dashboard",
    label: "Dashboard",
    path: "/",
    group: "Workspace",
    icon: LayoutDashboard,
    description:
      "Real database totals, document status breakdown, activity trends, and recent workspace items.",
    comingSoon: false,
  },
  {
    id: "upload",
    label: "Upload",
    path: "/upload",
    group: "Workspace",
    icon: UploadCloud,
    description:
      "Ingest PDF and DOCX legal files with magic-byte validation and AES-256-GCM encryption.",
    comingSoon: false,
  },
  {
    id: "library",
    label: "Library",
    path: "/library",
    group: "Workspace",
    icon: FolderOpen,
    description:
      "Browse user-owned legal documents, search, rename, download, and delete.",
    comingSoon: false,
  },
  {
    id: "search",
    label: "Search",
    path: "/search",
    group: "Workspace",
    icon: Search,
    description:
      "Hybrid semantic + BM25 search with filters, snippets, and chunk citations.",
    comingSoon: false,
  },
  {
    id: "chat",
    label: "Chat",
    path: "/chat",
    group: "Analysis",
    icon: MessageSquareText,
    description:
      "Grounded Q&A over uploaded contracts with strict chunk-metadata citations.",
    comingSoon: false,
  },
  {
    id: "summarize",
    label: "Summarize",
    path: "/summarize",
    group: "Analysis",
    icon: FileText,
    description:
      "Structured executive and section-level summaries backed by source excerpts.",
    comingSoon: false,
  },
  {
    id: "clauses",
    label: "Clauses",
    path: "/clauses",
    group: "Analysis",
    icon: Scale,
    description:
      "Extract and inspect key obligations, indemnities, termination, and governing law.",
    comingSoon: false,
  },
  {
    id: "risk",
    label: "Risk",
    path: "/risk",
    group: "Analysis",
    icon: ShieldAlert,
    description:
      "Clause-level Low, Medium, and High risk indicators grounded in retrieved text.",
    comingSoon: false,
  },
  {
    id: "compare",
    label: "Compare",
    path: "/compare",
    group: "Analysis",
    icon: GitCompareArrows,
    description:
      "Side-by-side difflib diffs and AI interpretation across contract revisions.",
    comingSoon: false,
  },
  {
    id: "assistant",
    label: "Assistant",
    path: "/assistant",
    group: "Analysis",
    icon: Sparkles,
    description:
      "Multi-step legal research workflows grounded in retrieved document context.",
    comingSoon: false,
  },
  {
    id: "settings",
    label: "Settings",
    path: "/settings",
    group: "System",
    icon: Settings,
    description:
      "Profile, encrypted AI keys, retention policies, history clearing, and account deletion.",
    comingSoon: false,
  },
  {
    id: "security",
    label: "Security Center",
    path: "/security",
    group: "System",
    icon: ShieldCheck,
    description:
      "Active sessions, login history, security events, TOTP 2FA, and password management.",
    comingSoon: false,
  },
  {
    id: "admin-security",
    label: "Admin Security",
    path: "/admin/security",
    group: "System",
    icon: ShieldEllipsis,
    description:
      "Admin-only failed logins, user management, hash-chained audit logs, and system health.",
    comingSoon: false,
    adminOnly: true,
  },
];

export const NAV_GROUPS: NavGroup[] = ["Workspace", "Analysis", "System"];

export function findRouteByPath(pathname: string): AppRouteMeta {
  return (
    APP_ROUTES.find((route) => route.path === pathname) ?? APP_ROUTES[0]
  );
}
