# CodeSense — Multimodal Agentic RAG AI Software Engineering Assistant

CodeSense ingests open-source software repositories (via public GitHub URL or ZIP archive), indexes source code, documentation, diagrams/screenshots, logs, and API/DB specs, and answers engineering questions using Agentic RAG with verifiable file-path and line-level citations.

## Team Ownership Map

| Role | Owner | Primary Directories |
|---|---|---|
| **UI / Frontend** | Member 1 | `frontend/` |
| **Ingestion & Indexing** | Member 2 | `backend/app/ingestion/` |
| **API, Auth & Agentic RAG** | Member 3 | `backend/app/api/`, `backend/app/auth/`, `backend/app/rag/`, `backend/app/schemas/` |
| **Deployment, Eval & Tests** | Member 4 | `eval/`, `tests/`, `docker-compose.yml`, `*/Dockerfile`, `docs/` |

See [docs/TEAM_GUIDE.md](docs/TEAM_GUIDE.md) for interface contracts and git branch conventions.

## Quickstart (Local Development)

### 1. Environment Setup
```bash
cp .env.example .env
```
Update `.env` with your local model/provider settings (never commit `.env`).

### 2. Backend (`uv`)
```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```
API docs will be available at `http://localhost:8000/docs`.

### 3. Frontend (React + Vite + Tailwind)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 4. Run Tests
```bash
cd backend
uv run pytest -v
```

### 5. Run Evaluation Harness
```bash
cd backend
uv run python ../eval/run_eval.py --dry-run
```

## Docker Compose
```bash
docker compose up --build
```
- Backend: `http://localhost:8000`
- Frontend: `http://localhost:5173`
