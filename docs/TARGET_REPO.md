# Benchmark & Target Open-Source Repositories

CodeSense is evaluated across **6 diverse open-source GitHub repositories** spanning Python (FastAPI & Django), TypeScript/React, PHP/Laravel, and a **very large Rust systems codebase (`qdrant/qdrant`, 2,772 files)**, with **36 hard multi-hop, cross-modal, log-RCA, security, and adversarial questions** (`eval/benchmark_questions.json`).

| Key | Repository | Stack | License | Branch @ Commit | Key Visual Artefacts |
|---|---|---|---|---|---|
| `fastapi_template` | [fastapi/full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template) | Python / FastAPI / SQLModel / React TS | MIT | `master` @ `a79cf1cd4c` | `img/login.png`, `img/dashboard-items.png`, `img/docs.png`, `img/mailpit.png`, `img/react-email.png` |
| `paperless_ngx` | [paperless-ngx/paperless-ngx](https://github.com/paperless-ngx/paperless-ngx) | Python / Django / Celery / OCR | GPL-3.0 | `dev` @ `1d0211b162` | `docs/assets/recommended_workflow.png`, `docs/assets/screenshots/workflow.png`, `docs/assets/screenshots/permissions_document.png`, `docs/assets/screenshots/permissions_global.png` |
| `actual_budget` | [actualbudget/actual](https://github.com/actualbudget/actual) | TypeScript / React / CRDT / SQLite | MIT | `master` @ `392e63ee5e` | `demo.png` |
| `inventree` | [inventree/InvenTree](https://github.com/inventree/InvenTree) | Python / Django REST / Plugin System | MIT | `master` @ `1cfb5b60e4` | `docs/docs/assets/images/barcode/barcode_allocate_stock.png`, `docs/docs/assets/images/app/stock_transfer.png`, `docs/docs/assets/images/admin/admin_errors.png` |
| `snipe_it` | [grokability/snipe-it](https://github.com/grokability/snipe-it) | PHP / Laravel / REST API | AGPL-3.0 | `master` @ `b9dd911281` | `public/img/demo/logo.png` |
| `qdrant` | [qdrant/qdrant](https://github.com/qdrant/qdrant) | Rust (2,193 `.rs`) / gRPC `.proto` / OpenAPI `.json` / `.comp` shaders / Python tests | Apache-2.0 | `master` @ `0e7061a7ad` | `lib/collection/docs/collection-struct.mmd.png`, `lib/collection/docs/update-sequence.mmd.png`, `lib/blobstore/storage-concepts.svg`, `docs/imgs/flamegraph-profile.png` |

## Why This 5-Repo Suite Is Suitable
- **Language & Architecture Diversity**: Tests AST/Tree-sitter code understanding across Python, TypeScript, PEG grammar files (`.pegjs`), SQL/Alembic migrations, Docker Compose YAML, and PHP/Laravel query builders.
- **Cross-Modal Depth**: Includes workflow diagrams (`recommended_workflow.png`), OpenAPI docs (`img/docs.png`), permission matrices (`permissions_document.png`), barcode/stock UI flows (`barcode_allocate_stock.png`), and budget UI (`demo.png`) paired with backend implementation files.
- **Live Demo Flexibility**: `fastapi_template` (307 files) ingests in seconds for live demos, while the full 5-repo suite stress-tests retrieval, multi-hop graph reasoning, and robustness across large real-world repositories.
