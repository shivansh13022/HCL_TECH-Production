# CodeSense Multi-Repository Evaluation Suite

This benchmark evaluates CodeSense on **36 hard questions across 6 diverse open-source GitHub repositories** defined in [repos.json](repos.json) and [benchmark_questions.json](benchmark_questions.json):

1. **`fastapi_template`** (`fastapi/full-stack-fastapi-template`, MIT, Python/FastAPI + React/TS) — Q01–Q06
2. **`paperless_ngx`** (`paperless-ngx/paperless-ngx`, GPL-3.0, Python/Django + Celery + OCR) — Q07–Q12
3. **`actual_budget`** (`actualbudget/actual`, MIT, TypeScript/React + CRDT Sync + SQLite) — Q13–Q18
4. **`inventree`** (`inventree/InvenTree`, MIT, Python/Django REST + Plugin System) — Q19–Q24
5. **`snipe_it`** (`grokability/snipe-it`, AGPL-3.0, PHP/Laravel + REST API) — Q25–Q30
6. **`qdrant`** (`qdrant/qdrant`, Apache-2.0, **2,772-file Rust workspace** with `.rs`, `.proto`, OpenAPI `.json`, `.comp` shaders, `.svg`/`.png` architecture diagrams) — Q31–Q36

## Category Coverage (36 Questions)
- `code_understanding`: 6
- `cross_file_dependency`: 8
- `multimodal_reasoning`: 8 (connecting real architecture diagrams, sequence diagrams, SVGs, and UI screenshots to code & config)
- `log_investigation`: 5
- `security_analysis`: 4
- `insufficient_evidence`: 2
- `prompt_injection`: 3

## Running Evaluations (from `backend/`)

### 1. In-Process Dry Run (All 5 Repos / 30 Questions)
```bash
uv run python ../eval/run_eval.py --dry-run
```

### 2. Single-Repository Filter
```bash
uv run python ../eval/run_eval.py --dry-run --repo fastapi_template
```

### 3. Live Server Evaluation
Auto-ingest all 5 repositories and score every question:
```bash
uv run python ../eval/run_eval.py --base-url http://localhost:8000 --auto-ingest
```
Or pass pre-ingested `repo_id`s:
```bash
uv run python ../eval/run_eval.py --base-url http://localhost:8000 --repo-map fastapi_template=<id1>,paperless_ngx=<id2>
```

Reports are written to `eval/results/latest_report.json` and `eval/results/latest_report.md` with overall averages, per-repo breakdown, per-category breakdown, per-question table, and automatic failure analysis.
