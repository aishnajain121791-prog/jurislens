# Architecture Overview

## Current Foundation (Phase 1)

- **Monorepo Layout**: Decoupled FastAPI backend (`/backend`) and Vite React TypeScript frontend (`/frontend`).
- **Health Monitoring**: `GET /api/health` exposes live service status, version, environment, and UTC timestamp.
- **Visual Design System**: Centralized CSS custom properties in `frontend/src/styles/theme.css` wired into `frontend/tailwind.config.ts`, supporting dark and light themes without ad-hoc colors.
- **App Shell**: Persistent collapsible sidebar, top navbar with live backend status indicator and theme switcher, and placeholder workspaces labeled "Coming soon".

## Planned Security & RAG Guardrails

- Ownership checks enforced directly in SQLAlchemy queries for all user-owned resources.
- Uploaded document text treated strictly as untrusted data, never prompt instructions.
- Citations grounded strictly in retrieved chunk metadata (`document_id`, `page`, `chunk_id`).
- No logging of document content, passwords, or access tokens.
