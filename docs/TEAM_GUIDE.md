# Team Collaboration Guide

This repository is structured so all 4 team members can work in parallel against shared Pydantic/TypeScript API contracts without blocking each other.

## Ownership & Workspaces

1. **UI / Frontend (`frontend/`)**
   - Components live in `frontend/src/components/` (`AuthPanel`, `IngestPanel`, `ChatPanel`, `AnalyzePanel`, `TestGenPanel`).
   - API types and client live in `frontend/src/types/api.ts` and `frontend/src/api/client.ts`.
   - Do not modify `backend/` schemas directly; coordinate schema updates with Member 3.

2. **Ingestion & Multimodal Parsing (`backend/app/ingestion/`)**
   - `git_loader.py`: clone public GitHub HTTPS URLs and record branch/commit SHA.
   - `zip_loader.py`: safe ZIP extraction (path-traversal protection and upload size limits already wired).
   - `file_router.py`: file classification and ignored directory filtering.
   - `parsers/`: AST/Tree-sitter code parser, markdown/PDF doc parser, vision/OCR image parser.
   - `graph_builder.py`: module/import/call dependency graph (e.g., NetworkX).
   - `indexer.py`: vector + BM25 indexing.
   - `pipeline.py`: `IngestionManager` orchestrating status transitions (`queued` -> `cloning` -> `parsing` -> `indexing` -> `ready` / `failed`).

3. **API, Auth & Agentic RAG (`backend/app/api/`, `backend/app/auth/`, `backend/app/rag/`, `backend/app/schemas/`)**
   - `schemas/`: shared request/response Pydantic models (source of truth for API contracts).
   - `auth/`: registration, login, bcrypt password hashing, JWT tokens, logout revocation.
   - `rag/retriever.py`: hybrid retrieval (vector + BM25 + graph expansion).
   - `rag/tools.py`: AST lookup, dependency lookup, static security scan, log inspector, diagram lookup.
   - `rag/agent.py`: multi-step agentic orchestrator + prompt-injection defense (`sanitize_untrusted_text`).
   - `rag/analyzers.py`: targeted investigation (`/api/analyze`) and unit test suggestion (`/api/generate-tests`).

4. **Deployment, Evaluation & Testing (`eval/`, `tests/`, `docker-compose.yml`, `*/Dockerfile`, `docs/`)**
   - `tests/`: pytest suite covering health, auth, API contracts, ZIP security, and prompt injection.
   - `eval/`: 15+ evaluation questions (`questions.example.json`), metrics (`metrics.py`), reproducible runner (`run_eval.py`).
   - `docs/`: architecture diagram, target repo justification, and API examples.

## Suggested Git Branch Naming
- `feat/ui-<feature>`
- `feat/ingestion-<feature>`
- `feat/rag-<feature>`
- `feat/eval-<feature>`

Always run `cd backend && uv run pytest -v` and `cd frontend && npm run build` before opening a PR to `main`.
