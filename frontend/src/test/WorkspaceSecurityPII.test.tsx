import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";

const ADMIN_USER = {
  id: "admin-1",
  email: "admin@jurislens.dev",
  full_name: "Security Admin",
  role: "admin",
  is_active: true,
  is_verified: true,
  is_2fa_enabled: false,
  created_at: "2026-01-01T00:00:00Z",
};

const REGULAR_USER = {
  ...ADMIN_USER,
  id: "user-1",
  email: "counsel@jurislens.dev",
  full_name: "Aarav Mehta",
  role: "user",
};

const HEALTH_PAYLOAD = {
  status: "ok",
  service: "Legal Document Intelligence System",
  version: "0.1.0",
  environment: "test",
  timestamp: "2026-01-01T00:00:00Z",
  disclaimer: "Informational research assistant only.",
};

describe("Dashboard, Settings, Security Center, Admin Security, and PII Redaction", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders real DB aggregates on DashboardPage", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/auth/me")) {
        return new Response(JSON.stringify(REGULAR_USER), { status: 200 });
      }
      if (url.includes("/api/health")) {
        return new Response(JSON.stringify(HEALTH_PAYLOAD), { status: 200 });
      }
      if (url.includes("/api/dashboard")) {
        return new Response(
          JSON.stringify({
            totals: {
              documents: 4,
              completed_documents: 3,
              chunks: 28,
              conversations: 2,
              summaries: 1,
              extracted_clauses: 11,
              risk_assessments: 3,
              high_risks: 1,
              storage_bytes: 120400,
            },
            status_breakdown: [
              { status: "completed", count: 3 },
              { status: "uploaded", count: 1 },
            ],
            activity_trends: [
              { date: "2026-01-14", uploads: 2, messages: 5, summaries: 1 },
            ],
            recent_documents: [
              {
                id: "d1",
                original_filename: "Master_NDA.pdf",
                status: "completed",
                page_count: 4,
                created_at: "2026-01-14T10:00:00Z",
              },
            ],
            recent_conversations: [],
            recent_summaries: [],
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Master_NDA.pdf")).toBeInTheDocument();
    });
    expect(screen.getByText("28")).toBeInTheDocument();
    expect(screen.getByText("1 high-severity indicator")).toBeInTheDocument();
  });

  it("renders SettingsPage with encrypted AI key flags and retention controls", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/auth/me")) {
        return new Response(JSON.stringify(REGULAR_USER), { status: 200 });
      }
      if (url.includes("/api/health")) {
        return new Response(JSON.stringify(HEALTH_PAYLOAD), { status: 200 });
      }
      if (url.includes("/api/settings")) {
        return new Response(
          JSON.stringify({
            profile: {
              id: "user-1",
              email: "counsel@jurislens.dev",
              full_name: "Aarav Mehta",
              role: "user",
              is_verified: true,
              is_2fa_enabled: false,
              created_at: "2026-01-01T00:00:00Z",
            },
            ai_config: {
              llm_provider: "gemini",
              llm_model: "gemini-2.0-flash",
              has_gemini_api_key: true,
              has_openai_api_key: false,
              env_fallback_configured: false,
              effective_configured: true,
            },
            retention: {
              document_retention_days: 30,
              conversation_retention_days: 90,
              last_retention_cleanup_at: "2026-01-14T00:00:00Z",
            },
            privacy: {
              encryption_at_rest: "AES-256-GCM",
              active_key_id: "k1",
              session_policy: "HttpOnly SameSite=lax",
              document_isolation: "Owner-filtered",
              pii_logging_policy: "Never log document text or secrets",
              disclaimer: "Informational assistant only.",
            },
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={["/settings"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(
        screen.getByText(/AI Model & Provider Configuration/i),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("Saved (encrypted)")).toBeInTheDocument();
    expect(screen.getByDisplayValue("30")).toBeInTheDocument();
    expect(screen.getByText("Delete Account Permanently")).toBeInTheDocument();
  });

  it("renders AdminSecurityPage with hash-chained audit logs and blocked content banner", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/auth/me")) {
        return new Response(JSON.stringify(ADMIN_USER), { status: 200 });
      }
      if (url.includes("/api/health")) {
        return new Response(JSON.stringify(HEALTH_PAYLOAD), { status: 200 });
      }
      if (url.includes("/api/admin/dashboard")) {
        return new Response(
          JSON.stringify({
            failed_logins_24h: 4,
            failed_logins_7d: 9,
            failed_logins_total: 12,
            locked_accounts_count: 1,
            total_users: 5,
            active_users: 4,
            total_documents: 18,
            uploads_24h: 3,
            uploads_7d: 10,
            failed_jobs_count: 0,
            rate_limit_events_7d: 2,
            injection_flags_total: 1,
            suspicious_activity: [
              {
                email_attempted: "probe@example.com",
                ip_address: "203.0.113.5",
                failed_attempts_24h: 4,
                last_attempt_at: "2026-01-14T11:00:00Z",
                locked: true,
              },
            ],
            rate_limit_events: [],
            upload_activity: [
              { date: "2026-01-14", uploads: 3, messages: 4, summaries: 0 },
            ],
            login_failure_reasons: [{ status: "invalid_credentials", count: 4 }],
            system_health: {
              database_ok: true,
              app_version: "0.1.0",
              app_env: "test",
              active_encryption_key_id: "k1",
              encryption_key_configured: true,
              clamav_enabled: false,
              llm_provider: "gemini",
              llm_configured: false,
              allow_admin_break_glass_content_access: false,
              retention_cleanup_interval_seconds: 3600,
              total_storage_bytes: 512000,
            },
            audit_chain: {
              valid: true,
              total_entries: 15,
              chained_entries: 15,
              verified_entries: 15,
              legacy_entries: 0,
              latest_hash: "abc123def456",
              broken_entry_id: null,
              broken_reason: null,
            },
          }),
          { status: 200 },
        );
      }
      if (url.includes("/api/admin/users")) {
        return new Response(
          JSON.stringify([
            {
              id: "u1",
              email: "probe@example.com",
              full_name: "Locked User",
              role: "user",
              is_active: true,
              is_verified: true,
              is_2fa_enabled: false,
              failed_login_attempts: 5,
              locked_until: "2026-01-14T12:00:00Z",
              document_count: 2,
              active_session_count: 0,
              created_at: "2026-01-01T00:00:00Z",
            },
          ]),
          { status: 200 },
        );
      }
      if (url.includes("/api/admin/audit-logs")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "log-1",
                sequence_number: 1,
                prev_hash: "0000",
                entry_hash: "deadbeef1234567890",
                user_id: "admin-1",
                action: "admin.document_content_access_denied",
                resource_type: "document",
                resource_id: "doc-9",
                ip_address: "127.0.0.1",
                metadata_json: null,
                created_at: "2026-01-14T11:30:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 15,
            total_pages: 1,
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={["/admin/security"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("BLOCKED BY DEFAULT")).toBeInTheDocument();
    });
    expect(screen.getByText("Chain Valid (15 verified)")).toBeInTheDocument();
    expect(
      screen.getByText("admin.document_content_access_denied"),
    ).toBeInTheDocument();
  });

  it("opens PII review modal from LibraryPage and creates separate redacted copy", async () => {
    let redactedCalled = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/auth/me")) {
        return new Response(JSON.stringify(REGULAR_USER), { status: 200 });
      }
      if (url.includes("/api/health")) {
        return new Response(JSON.stringify(HEALTH_PAYLOAD), { status: 200 });
      }
      if (url.includes("/pii/detect")) {
        return new Response(
          JSON.stringify({
            document_id: "doc-1",
            document_name: "Employee_NDA.pdf",
            total_findings: 1,
            disclaimer: "Review every finding before redacting.",
            findings: [
              {
                finding_id: "pii-1",
                category: "email",
                matched_text: "hr.secret@example.org",
                masked_preview: "h***@example.org",
                page_number: 1,
                occurrences: 1,
                selected_by_default: true,
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.includes("/pii/redact")) {
        redactedCalled = true;
        return new Response(
          JSON.stringify({
            source_document_id: "doc-1",
            source_document_name: "Employee_NDA.pdf",
            applied_redactions_count: 1,
            original_preserved: true,
            redacted_document: {
              id: "doc-2",
              original_filename: "Employee_NDA_redacted.pdf",
              file_size: 12000,
              content_type: "application/pdf",
              file_hash: "h2",
              status: "completed",
              page_count: 1,
              created_at: "2026-01-14T12:00:00Z",
            },
          }),
          { status: 201 },
        );
      }
      if (url.includes("/api/documents/doc-1/status")) {
        return new Response(
          JSON.stringify({
            document_id: "doc-1",
            document_status: "completed",
            chunk_count: 2,
            job: null,
          }),
          { status: 200 },
        );
      }
      if (url.includes("/api/documents")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "doc-1",
                original_filename: "Employee_NDA.pdf",
                file_size: 12345,
                content_type: "application/pdf",
                file_hash: "h1",
                status: "completed",
                page_count: 1,
                created_at: "2026-01-14T10:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 9,
            total_pages: 1,
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={["/library"]}>
        <App />
      </MemoryRouter>,
    );

    const scanBtn = await screen.findByLabelText(/Scan PII for Employee_NDA\.pdf/i);
    fireEvent.click(scanBtn);

    await waitFor(() => {
      expect(screen.getByText("h***@example.org")).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole("button", { name: /Create Redacted Copy \(1\)/i }),
    );
    await waitFor(() => {
      expect(redactedCalled).toBe(true);
    });
  });
});
