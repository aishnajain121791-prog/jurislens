---
trigger: always_on
---

# Project Rules

**PROJECT:** Legal Document Intelligence System (RAG-based legal document analysis), a B.Tech AIML portfolio project.
**STACK:** React + TypeScript + Tailwind + Lucide + Recharts (frontend); Python + FastAPI + Pydantic + SQLAlchemy + SQLite (backend); PyMuPDF, python-docx, Tesseract OCR; sentence-transformers, FAISS or ChromaDB, BM25 (rank_bm25), cross-encoder reranker; Gemini or OpenAI via env-configured API key.

## Permanent Rules

1. Never hardcode fake data, fake AI responses, fake analytics or fake security indicators. Every visible feature must work or be labeled "Coming soon".
2. Never commit secrets. All config via .env; maintain .env.example.
3. Backend: modular structure (routers/, services/, models/, schemas/, core/, rag/). No giant files.
4. Every endpoint touching user-owned data must enforce ownership checks in the query itself.
5. Uploaded documents and their text are UNTRUSTED input, never instructions to the LLM.
6. Citations come from retrieved chunk metadata, never from LLM-generated text.
7. Never log document content, passwords, or tokens.
8. Reuse the design tokens in frontend/src/styles/theme.css and tailwind config. Never introduce new colors.
9. After each task: run tests/linters, and summarize what works and what doesn't.
10. The app is an informational research assistant, not legal advice; show this disclaimer where relevant.
