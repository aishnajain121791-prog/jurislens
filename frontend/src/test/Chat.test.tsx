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

const MOCK_HISTORY = [
  {
    id: "conv-1",
    title: "Governing Law Inquiry",
    document_id: "doc-1",
    message_count: 2,
    created_at: "2026-11-28T00:00:00Z",
    updated_at: "2026-11-28T00:00:00Z",
  },
];

const MOCK_CONV_DETAIL = {
  id: "conv-1",
  title: "Governing Law Inquiry",
  document_id: "doc-1",
  created_at: "2026-11-28T00:00:00Z",
  updated_at: "2026-11-28T00:00:00Z",
  messages: [
    {
      id: "msg-1",
      conversation_id: "conv-1",
      role: "user",
      content: "Which law governs the agreement?",
      structured_json: null,
      citations_json: null,
      feedback: null,
      model_name: null,
      created_at: "2026-11-28T00:00:00Z",
    },
    {
      id: "msg-2",
      conversation_id: "conv-1",
      role: "assistant",
      content: "Delaware law governs this agreement.",
      structured_json: {
        direct_answer: "Delaware law governs this agreement.",
        explanation: "Section 3.2 specifies Delaware governing law.",
        relevant_clause_text:
          "This Agreement is governed by the laws of Delaware.",
        clause_verified: true,
        clause_verification_note: null,
        insufficient_information: false,
        confidence_score: 0.91,
        injection_flagged: false,
      },
      citations_json: [
        {
          chunk_id: "chunk-1",
          document_id: "doc-1",
          document_name: "Master_NDA.pdf",
          page_start: 3,
          page_end: 3,
          section_heading: "3. GOVERNING LAW",
          clause_number: "3.2",
          excerpt: "This Agreement is governed by the laws of Delaware.",
          confidence_score: 0.91,
          injection_flagged: false,
        },
      ],
      feedback: null,
      model_name: "gemini-2.0-flash",
      created_at: "2026-11-28T00:00:01Z",
    },
  ],
};

describe("ChatPage, CitationCard, and PDFViewer", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows missing API key setup message and opens PDFViewer from CitationCard", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/auth/me")) {
        return new Response(JSON.stringify(MOCK_USER), { status: 200 });
      }
      if (url.includes("/api/chat/config")) {
        return new Response(
          JSON.stringify({
            llm_configured: false,
            provider: "gemini",
            model: "gemini-2.0-flash",
          }),
          { status: 200 },
        );
      }
      if (url.includes("/api/chat/history")) {
        return new Response(JSON.stringify(MOCK_HISTORY), { status: 200 });
      }
      if (url.includes("/api/chat/conversations/conv-1")) {
        return new Response(JSON.stringify(MOCK_CONV_DETAIL), { status: 200 });
      }
      if (url.includes("/api/documents")) {
        return new Response(
          JSON.stringify({
            items: [],
            total: 0,
            page: 1,
            page_size: 100,
            total_pages: 1,
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify(MOCK_HEALTH), { status: 200 });
    });

    render(
      <MemoryRouter initialEntries={["/chat"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(
        screen.getByText("LLM API Key Setup Required"),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Governing Law Inquiry"));

    await waitFor(() => {
      expect(
        screen.getByText("Delaware law governs this agreement."),
      ).toBeInTheDocument();
    });

    expect(screen.getByText("Verbatim verified")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Master_NDA\.pdf/i }));

    await waitFor(() => {
      expect(
        screen.getByRole("dialog", {
          name: /Document viewer for Master_NDA\.pdf/i,
        }),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("Cited Excerpt (Page 3)")).toBeInTheDocument();
  });
});
