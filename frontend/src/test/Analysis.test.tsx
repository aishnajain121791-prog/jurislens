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

const MOCK_DOCS = {
  items: [
    {
      id: "doc-1",
      original_filename: "Master_NDA.pdf",
      content_type: "application/pdf",
      file_size_bytes: 2048,
      sha256_hash: "abc",
      status: "completed",
      page_count: 2,
      language: null,
      error_message: null,
      created_at: "2026-11-28T00:00:00Z",
      updated_at: "2026-11-28T00:00:00Z",
    },
  ],
  total: 1,
  page: 1,
  page_size: 100,
  total_pages: 1,
};

const MOCK_SUMMARY = {
  document_id: "doc-1",
  document_name: "Master_NDA.pdf",
  length: "executive",
  cached: false,
  model_name: "gemini-2.0-flash",
  data: {
    overview: "Mutual NDA governing confidential disclosures.",
    section_summaries: [
      {
        section_heading: "1. CONFIDENTIALITY",
        summary: "Requires reasonable care for 5 years.",
        page_start: 1,
        page_end: 1,
      },
    ],
    key_obligations: ["Maintain confidentiality for 5 years"],
    important_dates: ["Effective Date: Jan 15, 2026"],
    parties: ["Acme Corp", "Beta LLC"],
    termination: "30 days written notice.",
    payment: "No payment obligations.",
    penalties: "Equitable relief available.",
    confidentiality: "5-year non-disclosure term.",
  },
  created_at: "2026-11-28T00:00:00Z",
  updated_at: "2026-11-28T00:00:00Z",
};

const MOCK_CLAUSES = {
  document_id: "doc-1",
  document_name: "Master_NDA.pdf",
  cached: false,
  total: 2,
  verified_count: 1,
  unverified_count: 1,
  clauses: [
    {
      id: "cl-1",
      document_id: "doc-1",
      chunk_id: "chunk-1111",
      clause_type: "governing_law",
      title: "Delaware Governing Law",
      excerpt: "This Agreement is governed by the laws of Delaware.",
      summary: "Applies Delaware law.",
      section_heading: "4. GOVERNING LAW",
      page_number: 2,
      confidence: 0.95,
      is_verified: true,
      verification_note: null,
      created_at: "2026-11-28T00:00:00Z",
    },
    {
      id: "cl-2",
      document_id: "doc-1",
      chunk_id: "chunk-2222",
      clause_type: "indemnity",
      title: "Unverified Indemnity",
      excerpt: "Hallucinated indemnity quote.",
      summary: "Flagged extraction.",
      section_heading: "5. INDEMNITY",
      page_number: 2,
      confidence: 0.5,
      is_verified: false,
      verification_note: "Unverifiable extraction: source_quote not found.",
      created_at: "2026-11-28T00:00:00Z",
    },
  ],
};

describe("SummarizePage and ClausesPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("generates summary and displays SummaryCard with export actions", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/auth/me")) {
        return new Response(JSON.stringify(MOCK_USER), { status: 200 });
      }
      if (url.includes("/api/chat/config")) {
        return new Response(
          JSON.stringify({
            llm_configured: true,
            provider: "gemini",
            model: "gemini-2.0-flash",
          }),
          { status: 200 },
        );
      }
      if (url.includes("/api/documents/doc-1/summarize")) {
        return new Response(JSON.stringify(MOCK_SUMMARY), { status: 200 });
      }
      if (url.includes("/api/documents")) {
        return new Response(JSON.stringify(MOCK_DOCS), { status: 200 });
      }
      return new Response(JSON.stringify(MOCK_HEALTH), { status: 200 });
    });

    render(
      <MemoryRouter initialEntries={["/summarize"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /Summarize/i }),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Summarize/i }));

    await waitFor(() => {
      expect(
        screen.getByText("Mutual NDA governing confidential disclosures."),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("Export PDF")).toBeInTheDocument();
    expect(screen.getByText("Export DOCX")).toBeInTheDocument();
  });

  it("extracts clauses, filters by verification status, and toggles table view", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/auth/me")) {
        return new Response(JSON.stringify(MOCK_USER), { status: 200 });
      }
      if (url.includes("/api/chat/config")) {
        return new Response(
          JSON.stringify({
            llm_configured: true,
            provider: "gemini",
            model: "gemini-2.0-flash",
          }),
          { status: 200 },
        );
      }
      if (url.includes("/api/documents/doc-1/clauses")) {
        return new Response(
          JSON.stringify({ ...MOCK_CLAUSES, total: 0, clauses: [] }),
          { status: 200 },
        );
      }
      if (url.includes("/api/documents/doc-1/extract-clauses")) {
        return new Response(JSON.stringify(MOCK_CLAUSES), { status: 200 });
      }
      if (url.includes("/api/documents")) {
        return new Response(JSON.stringify(MOCK_DOCS), { status: 200 });
      }
      return new Response(JSON.stringify(MOCK_HEALTH), { status: 200 });
    });

    render(
      <MemoryRouter initialEntries={["/clauses"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /Extract Clauses/i }),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Extract Clauses/i }));

    await waitFor(() => {
      expect(screen.getByText("Delaware Governing Law")).toBeInTheDocument();
      expect(screen.getByText("Unverified Indemnity")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Filter by quote verification"), {
      target: { value: "verified" },
    });
    expect(screen.getByText("Delaware Governing Law")).toBeInTheDocument();
    expect(screen.queryByText("Unverified Indemnity")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Table view" }));
    expect(screen.getByRole("table")).toBeInTheDocument();
  });
});
