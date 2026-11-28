import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";

const MOCK_USER = {
  id: "user-1",
  email: "counsel@example.com",
  full_name: "Aarav Mehta",
  role: "user",
  is_active: true,
  is_verified: true,
  is_2fa_enabled: false,
  created_at: "2026-11-28T00:00:00Z",
};

const MOCK_HEALTH = {
  status: "ok",
  service: "Legal Document Intelligence System",
  version: "0.1.0",
  environment: "development",
  timestamp: "2026-11-28T00:00:00Z",
  disclaimer: "Informational research assistant only; not legal advice.",
};

describe("App shell, authentication, and backend health", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("redirects unauthenticated users to /login", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/auth/me")) {
        return new Response(JSON.stringify({ detail: "Not authenticated." }), {
          status: 401,
        });
      }
      return new Response(JSON.stringify(MOCK_HEALTH), { status: 200 });
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Sign in to JurisLens")).toBeInTheDocument();
    });
  });

  it("displays connected backend status when authenticated", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/auth/me")) {
        return new Response(JSON.stringify(MOCK_USER), { status: 200 });
      }
      if (url.includes("/api/dashboard")) {
        return new Response(
          JSON.stringify({
            totals: {
              documents: 0,
              completed_documents: 0,
              chunks: 0,
              conversations: 0,
              summaries: 0,
              extracted_clauses: 0,
              risk_assessments: 0,
              high_risks: 0,
              storage_bytes: 0,
            },
            status_breakdown: [],
            activity_trends: [],
            recent_documents: [],
            recent_conversations: [],
            recent_summaries: [],
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify(MOCK_HEALTH), { status: 200 });
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("API Connected")).toBeInTheDocument();
    });

    expect(
      screen.getByText("Legal Document Intelligence System"),
    ).toBeInTheDocument();
    expect(screen.getByText("Aarav Mehta")).toBeInTheDocument();
    await waitFor(() => {
      expect(
        screen.getByText(/Workspace Totals \(Database Aggregates\)/i),
      ).toBeInTheDocument();
    });
  });

  it("shows ErrorState when backend health fails and navigates to Risk route", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/auth/me")) {
        return new Response(JSON.stringify(MOCK_USER), { status: 200 });
      }
      throw new Error("Network down");
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("API Offline")).toBeInTheDocument();
    });
    expect(screen.getByText("Backend API Disconnected")).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("link", { name: /Risk/i })[0]);
    await waitFor(() => {
      expect(
        screen.getByText(/AI-Generated Risk Indicators Only:/i),
      ).toBeInTheDocument();
    });
  });
});
