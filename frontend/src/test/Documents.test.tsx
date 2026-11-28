import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { ProcessingStatus } from "../components/documents/ProcessingStatus";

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
      page_count: 4,
      language: null,
      error_message: null,
      created_at: "2026-11-28T00:00:00Z",
      updated_at: "2026-11-28T00:00:00Z",
    },
  ],
  total: 1,
  page: 1,
  page_size: 9,
  total_pages: 1,
};

describe("UploadDropzone, Library, and ProcessingStatus", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("validates unsupported file extension in UploadDropzone", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/auth/me")) {
        return new Response(JSON.stringify(MOCK_USER), { status: 200 });
      }
      return new Response(JSON.stringify(MOCK_HEALTH), { status: 200 });
    });

    render(
      <MemoryRouter initialEntries={["/upload"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(
        screen.getByLabelText("Choose PDF or DOCX files"),
      ).toBeInTheDocument();
    });

    const input = screen.getByLabelText("Choose PDF or DOCX files");
    const badFile = new File(["hello"], "notes.txt", { type: "text/plain" });
    fireEvent.change(input, { target: { files: [badFile] } });

    expect(
      screen.getByText(/Unsupported file type\. Only \.pdf and \.docx/i),
    ).toBeInTheDocument();
  });

  it("renders Library items with processing status and switches to list view", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/auth/me")) {
        return new Response(JSON.stringify(MOCK_USER), { status: 200 });
      }
      if (url.includes("/api/documents/doc-1/status")) {
        return new Response(
          JSON.stringify({
            document_id: "doc-1",
            document_status: "completed",
            chunk_count: 6,
            job: {
              id: "job-1",
              document_id: "doc-1",
              job_type: "ingest",
              status: "completed",
              progress_pct: 100,
              error_message: null,
              started_at: "2026-11-28T00:00:00Z",
              completed_at: "2026-11-28T00:00:05Z",
              created_at: "2026-11-28T00:00:00Z",
              updated_at: "2026-11-28T00:00:05Z",
            },
          }),
          { status: 200 },
        );
      }
      if (url.includes("/api/documents")) {
        return new Response(JSON.stringify(MOCK_DOCS), { status: 200 });
      }
      return new Response(JSON.stringify(MOCK_HEALTH), { status: 200 });
    });

    render(
      <MemoryRouter initialEntries={["/library"]}>
        <App />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Master_NDA.pdf")).toBeInTheDocument();
      expect(screen.getByText("Indexed (6 chunks)")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "List view" }));
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByText("Master_NDA.pdf")).toBeInTheDocument();
  });

  it("polls ProcessingStatus from embedding to completed", async () => {
    let calls = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => {
      calls += 1;
      const status = calls === 1 ? "embedding" : "completed";
      const progress_pct = calls === 1 ? 70 : 100;
      return new Response(
        JSON.stringify({
          document_id: "doc-9",
          document_status: status,
          chunk_count: status === "completed" ? 4 : 0,
          job: {
            id: "job-9",
            document_id: "doc-9",
            job_type: "ingest",
            status,
            progress_pct,
            error_message: null,
            started_at: "2026-11-28T00:00:00Z",
            completed_at: null,
            created_at: "2026-11-28T00:00:00Z",
            updated_at: "2026-11-28T00:00:00Z",
          },
        }),
        { status: 200 },
      );
    });

    render(
      <ProcessingStatus
        documentId="doc-9"
        initialStatus="uploaded"
        pollIntervalMs={40}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Generating embeddings")).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(screen.getByText("Indexed")).toBeInTheDocument();
      expect(screen.getByText("4 chunks indexed")).toBeInTheDocument();
    });
  });
});
