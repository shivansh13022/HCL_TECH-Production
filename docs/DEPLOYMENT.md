# Deployment: Railway (backend) + Vercel (frontend)

## Confirmed decisions

| Item | Decision |
|---|---|
| Railway backend | GitHub auto-deploy from `main`, `backend/Dockerfile` via root `railway.json` |
| Compute | Railway Free: $5 monthly usage credits, 1 vCPU / 0.5 GB RAM, services sleep after 5–10 min and wake on request |
| Inference | Hosted OpenAI-compatible API; key supplied as a Railway variable, never committed |
| Persistence | Railway volume (0.5 GB) mounted at `/app/data` for SQLite users + FAISS/Qdrant index |
| Frontend | Vercel, deployed and linked with the Vercel CLI |

## Files changed for deployment

- `backend/Dockerfile` — listens on Railway's injected `PORT`; copies `uv.lock` and uses `uv sync --frozen`; model caches point at the volume path.
- `railway.json` — `builder: DOCKERFILE`, `dockerfilePath: backend/Dockerfile`, healthcheck `/health`, restart on failure.
- `backend/app/core/config.py` — added `llm_base_url`, `embedding_api_base`, `database_path`.
- `backend/app/auth/store.py` — SQLite-backed users + token revocations (was in-memory, so users vanished on every restart).
- `.env.example` — new placeholders only.

## One-time Railway setup

1. `railway login` → approve in browser.
2. From repo root: `railway init` (or `railway link` to an existing project).
3. `railway add` → create a service from the GitHub repo; confirm config-as-code picks `backend/Dockerfile`.
4. In service **Settings → Volumes**, add a 0.5 GB volume mounted at **`/app/data`**. This is not settable in `railway.json`. Railway mounts volumes at runtime, not during build.
5. In service **Variables**, set:
   - `SECRET_KEY` — long random value
   - `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `VISION_MODEL`
   - `EMBEDDING_MODEL` — see the RAM note below
   - `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`
   - `DATABASE_PATH=/app/data/codesense.db`
   - `VECTOR_DB_PATH=/app/data/indexes`, `REPO_STORAGE_PATH=/app/data/repos`
6. Generate a public domain under **Settings → Networking** and use it as `VITE_API_BASE_URL` on Vercel.
7. `railway logs` to verify `/health` passes.

## One-time Vercel setup

1. `vercel login` → approve in browser.
2. From repo root: `vercel link` → select the GitHub repo.
3. Set project **Root Directory = `frontend`** (Framework: Vite, output `dist`).
4. Add environment variable `VITE_API_BASE_URL=https://<railway-service>.up.railway.app`.
5. `vercel --prod` to deploy; then copy the deployment domain back into Railway `CORS_ORIGINS`.

## Open items that need your input

1. **Which OpenAI-compatible provider and model names?** I need them for `LLM_BASE_URL`, `LLM_MODEL`, `VISION_MODEL`. Do not paste the key in chat — set `LLM_API_KEY` yourself in Railway Variables.
2. **Does that provider expose `/v1/embeddings`?** If yes, set `EMBEDDING_API_BASE` to the same base URL and use a hosted embedding model. If not, the 0.6B local embedder needs roughly 0.6–1 GB RAM, which exceeds the 0.5 GB Free limit — that would require either Hobby ($5/mo, up to 8 GB) or a hosted embedding endpoint.
3. **Railway volume is 0.5 GB.** Cloned target repos plus indexes can exceed that. Either pick a small repo, re-ingest per session, or upgrade the volume on a paid plan (live resize is paid-plan only).
4. **Sleep behaviour.** Free-tier services sleep after 5–10 min without outbound traffic; the first demo request may take several seconds to wake. Rehearse the demo immediately after a warm-up request.

## Safety

- No API keys, tokens or `.env` files are committed; `.gitignore` already excludes them.
- Railway and Vercel secrets are entered in their dashboards, not in chat or source.
