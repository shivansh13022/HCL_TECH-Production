# Deployment: Google Cloud Run (Backend) + Tailscale Funnel (Local Ollama) + Vercel (Frontend)

## Architecture
- **Frontend**: Vercel (`https://frontend-zeta-self-59.vercel.app`)
- **Backend**: Google Cloud Run (`backend/Dockerfile`, port `8080`, `2 GiB` RAM, `2` vCPU)
- **Local Models**: Ollama (`embeddinggemma-2` + optional vision/chat) running on your laptop, exposed to Cloud Run over HTTPS via **Tailscale Funnel**

> **Important Note on Tailscale**: Cloud Run is serverless and cannot join a private Tailscale tailnet without a sidecar/userspace proxy. Using **Tailscale Funnel** exposes your laptop's Ollama port (`11434`) at a public HTTPS URL (`https://<machine>.tailXXXX.ts.net`) that Cloud Run can reach immediately.

---

## Step 1: Expose Local Ollama via Tailscale Funnel (on your laptop)

1. Install & start Ollama and pull your embedding model:
   ```bash
   ollama pull embeddinggemma-2
   ```
2. Install Tailscale, sign in, and enable Funnel in your Tailscale Admin ACLs, then run:
   ```bash
   tailscale funnel --bg 11434
   ```
3. Note the HTTPS URL printed by Tailscale (for example `https://my-laptop.tail12345.ts.net`) and verify it returns `Ollama is running`:
   ```bash
   curl https://my-laptop.tail12345.ts.net/
   ```

---

## Step 2: Deploy Backend to Google Cloud Run

### Option A: GCP Console (No CLI install required)
1. Open **Google Cloud Console → Cloud Run → Create Service**.
2. Choose **Continuously deploy from a repository (Source or Function)** → connect **`shivansh13022/HCL_TECH-Production`**, branch **`main`**.
3. Build configuration:
   - Build type: **Dockerfile**
   - Source location: `/backend/Dockerfile`
   - Build context: `/backend`
4. Container & Resources:
   - Container port: **`8080`**
   - Memory: **`2 GiB`**, CPU: **`2`**
   - Request timeout: **`300`** seconds
   - Authentication: **Allow unauthenticated invocations**
5. **Variables & Secrets** (set in Cloud Run UI — never commit secrets):
   - `APP_ENV=production`
   - `SECRET_KEY=<long-random-string>`
   - `CORS_ORIGINS=https://frontend-zeta-self-59.vercel.app`
   - `LLM_PROVIDER=vertexai`
   - `LLM_API_KEY=<your-gemini-or-vertex-key>`
   - `LLM_MODEL=gemini/gemini-3.5-flash-lite`
   - `VISION_MODEL=gemini/gemini-3.5-flash-lite`
   - `VISION_ENABLED=true`
   - `EMBEDDING_MODEL=embeddinggemma-2`
   - `EMBEDDING_DIM=768`
   - `OLLAMA_BASE_URL=https://<your-machine>.tailXXXX.ts.net`
   - `OLLAMA_REQUEST_TIMEOUT=30`
   - `DATABASE_PATH=/app/data/codesense.db`
   - `REPO_STORAGE_PATH=/app/data`
   - `QDRANT_LOCAL_PATH=/app/data/qdrant_local`
   - `OAUTH_BACKEND_BASE_URL=https://<your-cloud-run-url>`
   - `FRONTEND_OAUTH_CALLBACK_URL=https://frontend-zeta-self-59.vercel.app/oauth/callback`
   - `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`
6. Click **Create** and verify `https://<your-cloud-run-url>/health` returns `{"status":"ok","service":"codesense-backend"}`.

### Option B: `gcloud` CLI
```bash
gcloud run deploy codesense-backend \
  --source ./backend \
  --region asia-south1 \
  --port 8080 \
  --memory 2Gi \
  --cpu 2 \
  --timeout 300 \
  --allow-unauthenticated
```

---

## Step 3: Wire Cloud Run URL into Vercel Frontend

1. In Vercel Project **Settings → Environment Variables** (`rony0000013s-projects/frontend`), set:
   - `VITE_API_BASE_URL=https://<your-cloud-run-url>`
2. Redeploy:
   ```bash
   cd frontend
   vercel --prod --yes --scope rony0000013s-projects
   ```
