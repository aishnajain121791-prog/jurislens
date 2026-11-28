import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";

const MOCK_USER = {
  id: "user-1",
  email: "researcher@jurislens.dev",
  full_name: "Aarav Mehta",
  role: "user",
  email_verified: true,
  totp_enabled: false,
  created_at: "2026-01-01T00:00:00Z",
};

const DOC_1 = {
  id: "doc-1",
  original_filename: "Master_Services_v1.pdf",
  file_size: 20480,
  content_type: "application/pdf",
  file_hash: "hash1",
  status: "completed",
  page_count: 3,
  created_at: "2026-01-10T00:00:00Z",
};

const DOC_2 = {
  id: "doc-2",
  original_filename: "Master_Services_v2.pdf",
  file_size: 22480,
  content_type: "application/pdf",
  file_hash: "hash2",
  status: "completed",
  page_count: 3,
  created_at: "2026-01-11T00:00:00Z",
};

function mockBaseApis(extraHandler?: (url: string, init?: RequestInit) => Response | null) {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.includes("/api/auth/me")) {
      return new Response(JSON.stringify(MOCK_USER), { status: 200 });
    }
    if (url.includes("/api/health")) {
      return new Response(
        JSON.stringify({
          status: "ok",
          app_name: "JurisLens",
          environment: "test",
          version: "0.1.0",
        }),
        { status: 200 },
      );
    }
    if (url.includes("/api/chat/config")) {
      return new Response(
        JSON.stringify({ llm_configured: true, provider: "gemini", model_name: "gemini-2.5-flash" }),
        { status: 200 },
      );
    }
    if (extraHandler) {
      const custom = extraHandler(url, init);
      if (custom) return custom;
    }
    if (url.includes("/api/documents?")) {
      return new Response(
        JSON.stringify({ items: [DOC_1, DOC_2], total: 2, page: 1, page_size: 100 }),
        { status: 200 },
      );
    }
    return new Response(JSON.stringify({ detail: "Not found" }), { status: 404 });
  });
}

describe("Risk, Compare, Search, and Assistant Pages", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders permanent disclaimer and risk indicators on RiskPage", async () => {
    mockBaseApis((url) => {
      if (url.includes("/api/documents/doc-1/risks")) {
        return new Response(
          JSON.stringify({
            document_id: "doc-1",
            document_name: "Master_Services_v1.pdf",
            cached: false,
            disclaimer:
              "AI-generated informational risk indicators only — not legal conclusions or legal advice.",
            total: 0,
            high_count: 0,
            medium_count: 0,
            low_count: 0,
            risks: [],
          }),
          { status: 200 },
        );
      }
      if (url.includes("/api/documents/doc-1/analyze-risks")) {
        return new Response(
          JSON.stringify({
            document_id: "doc-1",
            document_name: "Master_Services_v1.pdf",
            cached: false,
            disclaimer:
              "AI-generated informational risk indicators only — not legal conclusions or legal advice.",
            total: 1,
            high_count: 1,
            medium_count: 0,
            low_count: 0,
            risks: [
              {
                id: "risk-1",
                document_id: "doc-1",
                chunk_id: "chunk-1",
                clause_name: "Uncapped Indemnity",
                category: "broad_indemnity",
                risk_level: "high",
                explanation: "Indemnity appears uncapped and may increase financial exposure.",
                source_text: "Supplier indemnifies all losses without limit.",
                page: 2,
                suggested_questions_for_lawyer: ["Can liability be capped at annual fees?"],
                is_verified: true,
                created_at: "2026-01-12T00:00:00Z",
              },
            ],
          }),
          { status: 200 },
        );
      }
      return null;
    });

    render(
      <MemoryRouter initialEntries={["/risk"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(
        screen.getByText(/AI-Generated Risk Indicators Only:/i),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Analyze Risks/i }));

    await waitFor(() => {
      expect(screen.getByText("Uncapped Indemnity")).toBeInTheDocument();
    });
    expect(
      screen.getByText(/Can liability be capped at annual fees\?/i),
    ).toBeInTheDocument();
  });

  it("renders separated difflib text diffs and AI interpretation on ComparePage", async () => {
    mockBaseApis((url) => {
      if (url.includes("/api/documents/compare")) {
        return new Response(
          JSON.stringify({
            id: "cmp-1",
            base_document_id: "doc-1",
            base_document_name: "Master_Services_v1.pdf",
            target_document_id: "doc-2",
            target_document_name: "Master_Services_v2.pdf",
            overall_summary: "Payment window tightened from 30 days to 15 days.",
            disclaimer: "Informational comparison only — not legal advice.",
            created_at: "2026-01-12T00:00:00Z",
            items: [
              {
                clause_type: "payment",
                label: "Payment",
                base_title: "Payment Terms",
                target_title: "Payment Terms",
                base_text: "Pay within 30 days.",
                target_text: "Pay within 15 days.",
                base_page: 1,
                target_page: 1,
                change_status: "modified",
                text_diff_lines: [
                  { tag: "delete", line: "-Pay within 30 days." },
                  { tag: "insert", line: "+Pay within 15 days." },
                ],
                ai_interpretation: "Faster invoice settlement required in target revision.",
              },
            ],
          }),
          { status: 200 },
        );
      }
      return null;
    });

    render(
      <MemoryRouter initialEntries={["/compare"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^Compare$/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /^Compare$/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Payment window tightened from 30 days to 15 days\./i),
      ).toBeInTheDocument();
    });
    expect(screen.getByText(/-Pay within 30 days\./i)).toBeInTheDocument();
    expect(
      screen.getByText(/Faster invoice settlement required in target revision\./i),
    ).toBeInTheDocument();
  });

  it("executes owner-scoped hybrid search and renders citations on SearchPage", async () => {
    mockBaseApis((url) => {
      if (url.includes("/api/search")) {
        return new Response(
          JSON.stringify({
            query: "indemnity cap",
            mode: "hybrid",
            total: 1,
            results: [
              {
                chunk_id: "c-99",
                document_id: "doc-1",
                document_name: "Master_Services_v1.pdf",
                page_start: 2,
                page_end: 2,
                section_heading: "8. INDEMNITY",
                clause_number: "8.1",
                snippet: "Liability is capped at twelve months of paid fees.",
                relevance_score: 0.91,
                citation: {
                  chunk_id: "c-99",
                  document_id: "doc-1",
                  document_name: "Master_Services_v1.pdf",
                  page_start: 2,
                  page_end: 2,
                  section_heading: "8. INDEMNITY",
                  clause_number: "8.1",
                  excerpt: "Liability is capped at twelve months of paid fees.",
                  confidence_score: 0.91,
                  injection_flagged: false,
                },
              },
            ],
          }),
          { status: 200 },
        );
      }
      return null;
    });

    render(
      <MemoryRouter initialEntries={["/search"]}>
        <App />
      </MemoryRouter>,
    );

    const input = await screen.findByLabelText("Search legal documents");
    fireEvent.change(input, { target: { value: "indemnity cap" } });
    fireEvent.click(screen.getByRole("button", { name: /^Search$/i }));

    await waitFor(() => {
      expect(
        screen.getAllByText(/Liability is capped at twelve months of paid fees\./i).length,
      ).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getByText("Score 91%")).toBeInTheDocument();
  });

  it("runs structured legal assistant workflow with citations on AssistantPage", async () => {
    mockBaseApis((url) => {
      if (url.includes("/api/assistant/run")) {
        return new Response(
          JSON.stringify({
            action: "list_dates",
            title: "Key Dates & Deadlines",
            summary: "Extracted milestone deadlines from Master_Services_v1.pdf.",
            items: ["Effective Date: January 15, 2026", "Termination Notice: 30 days prior written notice"],
            insufficient_information: false,
            model_name: "gemini-2.5-flash",
            disclaimer: "Informational research assistant only — not legal advice.",
            citations: [
              {
                chunk_id: "c-10",
                document_id: "doc-1",
                document_name: "Master_Services_v1.pdf",
                page_start: 1,
                page_end: 1,
                section_heading: "1. TERM",
                clause_number: "1.1",
                excerpt: "Effective Date is January 15, 2026.",
                confidence_score: 0.88,
                injection_flagged: false,
              },
            ],
          }),
          { status: 200 },
        );
      }
      return null;
    });

    render(
      <MemoryRouter initialEntries={["/assistant"]}>
        <App />
      </MemoryRouter>,
    );

    const listDatesCard = await screen.findByRole("button", { name: /List Dates/i });
    fireEvent.click(listDatesCard);
    fireEvent.click(screen.getByRole("button", { name: /Run Assistant/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Extracted milestone deadlines from Master_Services_v1\.pdf\./i),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("Effective Date: January 15, 2026")).toBeInTheDocument();
  });
});
