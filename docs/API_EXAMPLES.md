# CodeSense API Examples

All protected endpoints require `Authorization: Bearer <access_token>`.

## 1. Authentication

### Register
```bash
curl -X POST http://localhost:8000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username": "dev1", "email": "dev1@example.com", "password": "strongpassword123"}'
```

### Login
```bash
curl -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "dev1", "password": "strongpassword123"}'
```

## 2. Ingest Repository (`POST /api/repository/ingest`)

### Via Public GitHub URL (JSON)
```bash
curl -X POST http://localhost:8000/api/repository/ingest \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"github_url": "https://github.com/actualbudget/actual", "branch": "master"}'
```

### Via ZIP Upload (Multipart)
```bash
curl -X POST http://localhost:8000/api/repository/ingest \
  -H "Authorization: Bearer <TOKEN>" \
  -F "file=@./repo.zip"
```

## 3. Repository Status (`GET /api/repository/{repo_id}/status`)
```bash
curl http://localhost:8000/api/repository/<REPO_ID>/status \
  -H "Authorization: Bearer <TOKEN>"
```

## 4. Agentic RAG Chat (`POST /api/chat`)
```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"repo_id": "<REPO_ID>", "question": "How does authentication connect to the API routes?"}'
```

## 5. Targeted Analysis (`POST /api/analyze`)
```bash
curl -X POST http://localhost:8000/api/analyze \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"repo_id": "<REPO_ID>", "analysis_type": "security", "target": "backend/app/auth"}'
```

## 6. Generate Unit Tests (`POST /api/generate-tests`)
```bash
curl -X POST http://localhost:8000/api/generate-tests \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"repo_id": "<REPO_ID>", "target_path": "backend/app/ingestion/zip_loader.py", "symbol_name": "safe_extract_zip", "framework": "pytest"}'
```
