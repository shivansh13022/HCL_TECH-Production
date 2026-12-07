# CodeSense — Parsing, Indexing & Vector Store Decision Record

Status: proposed (2026-12-07). Package versions checked against PyPI the same day. Benchmark numbers are cited from the sources below and are **not** claims about our corpus — measure our own with `eval/`.

## 0. Constraints that drive every choice

- 8-hour single-day build, 4 members, RTX 4060 **8 GB**, CUDA 13.x.
- `X:` has **15 GB free** (checked today) — enough for repos + indexes, **not** for model weights. Set `HF_HOME`, `HF_HUB_CACHE`, `UV_CACHE_DIR`, `PIP_CACHE_DIR`, `TORCH_HOME` to `D:\models`; keep `data/repos` and `data/indexes` on `X:` (a Snipe-IT clone + 50k×384-dim index ≈ 300 MB).
- Current `pyproject.toml` has **no** parsing/indexing deps yet. Current `core/config.py` defaults to `sentence-transformers/all-MiniLM-L6-v2` — **256-token context**, silently truncates code chunks. Must change.
- Mandatory in the problem statement: file paths + line references in every citation, ≥2 complementary retrieval methods, at least one cross-modal workflow, ≥15-question reproducible eval.

---

## 1. Parsing strategies

### 1.1 Source code

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **Fixed-size / recursive character splitting** | Trivial (LangChain splitter), language-agnostic, no parser deps, ~45,000 LOC/s, tolerant of broken code | Slices functions in half; separates signature from docstring/body; one practitioner benchmark reports 38.1% broken chunks and top-1 retrieval 44.2% vs 89.6% for AST; embedding noise | Use for **docs/logs/config only**, never as the primary code chunker |
| **Line-based chunking + overlap** | Deterministic line numbers, zero dependencies, trivial citations | Same boundary problem; cAST reports +4.3 Recall@5 and +2.67 pass@1 on SWE-bench when switching to AST | **Fallback** for unsupported languages |
| **AST-aware via tree-sitter** (`tree-sitter` 0.27.0 + `tree-sitter-language-pack` 2.0.0) | Preserves function/class boundaries; error-tolerant parsing; exact `start_line`/`end_line` for citations; offline; grammar set covers common languages; CodeSearchNet MRR reported +12–18%; zero broken scopes | ~1,200 LOC/s (15–30% indexing overhead); needs a grammar per language; **no name/type resolution** (`foo` is just an identifier); silently degrades to line chunking on parse failure — must log parse success rate | **PRIMARY.** Use Python `ast` stdlib as fast path, tree-sitter for PHP/TS/JS/Go/etc. |
| **Symbol-level retrieval, no embeddings** (functions/classes as the retrieval unit) | 1.6–3.9× fewer tokens/query, sub-5 ms, no embedding model, no boundary artifacts; excellent for "where is X defined" | Fails on fuzzy questions ("how does auth work here?"); needs a symbol table; weaker on fine-grained classification | Add as an **agent tool** (`read_symbol`), not the sole retriever |
| **LSP / SCIP semantic indexing** | True go-to-definition, find-references, types, cross-file resolution — IDE-grade accuracy | Needs a language server per language, valid/buildable code, slow first index, high CPU/RAM; impractical for arbitrary GitHub repos in 8 h; breaks on incomplete code | **Defer.** Document as a production upgrade path |
| **LLM-written symbol summaries / contextual prepend** | Anthropic reports 35% fewer top-20 retrieval failures with contextual embeddings, 49% with contextual BM25, 67% with a reranker — on **their** corpus and models, not portable | One LLM call per chunk; summariser can hallucinate; needs prompt caching | Use the **free deterministic variant for code**: prepend `FILE path > CLASS C > FUNCTION f` to the embedded text. Reserve LLM contexts for docs if time remains |
| **Whole-file / long-context embedding** (16–32k-token embedders) | No chunk boundaries; most files fit in one vector | Signal dilution for pinpoint questions; silent truncation above context limit; CPU cost; Continue's guide ranks it below recursive AST and says measure truncation first | Only if a target repo has many tiny files |

**Decision:** AST-aware tree-sitter (Python `ast` fast path), one chunk per function/class/module, header prepended, 200-line max with 20-line overlap, symbol table + import edges into NetworkX. Log a parse-failure counter per language; if >5%, fall back to line chunking for that file and record it in `eval/REPORT.md`.

### 1.2 Documentation / PDF

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| Direct text / markdown read + heading sections | Instant, no deps, preserves headings and page/section metadata | No layout/table understanding | **PRIMARY** for `.md/.txt/.rst/.yaml/.json` |
| PyMuPDF (`pymupdf` 2.2) | Fast born-digital text with exact page numbers (~0.69 s/page, 262 MB env) | Poor on scans (93.8% word recovery); no table model | **PRIMARY** for PDFs in a code repo |
| PyMuPDF4LLM | Markdown-ish output, similar speed | Same scan weakness | Alternative if tables matter |
| MarkItDown | 182 MB env, 0.35 s/page, no models | 0% word recovery on scanned PDFs | Only for born-digital |
| Unstructured | 25+ formats, 0.36 s/page fast / ~10 s hi_res | 1.8 GB env + Tesseract, heavy | Skip |
| Docling (2.156.0) | Best structure/table fidelity (~97.9% table extraction in one benchmark, 93 F1 PubTables) | 1.2–1.4 GB env + 0.5 GB models, 6.58 s/page default, 8–11 s cold start | Skip — overkill for code repos, eats `X:` |
| Marker | Fast on GPU (~1.5–2.5 pages/s) | ~90 s/page on CPU; **GPL-3.0** licence | Skip (licence + hardware) |

**Decision:** PyMuPDF with `page` metadata; heading-based section chunking for markdown. No Docling/Marker in the hackathon build — note them as limitations.

### 1.3 Images / diagrams

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| VLM captioning (`Qwen3-VL-8B-Instruct` Q4_K_M, 5.03 GB — or 4B, 2.50 GB) | Actually interprets ERDs/architecture diagrams; satisfies the mandatory cross-modal requirement; gives a citable natural-language description | Needs GPU; load sequentially (never with the 9B LLM); captions can miss detail | **PRIMARY** |
| OCR (PaddleOCR 3.8.0 / Tesseract) | Exact labels, IDs, error text; cheap | No relationships, misses arrows/icons | **Add to every image** alongside the caption |
| Multimodal embedding (Qwen3-VL-Embedding-2B / ColPali) | One vector space for image + text; true cross-modal retrieval | Heavy, no separate caption for citation, more integration risk | Stretch only |
| Filename/section context only | Zero cost | Not multimodal reasoning — explicitly rejected by the rubric | Never alone |

**Decision:** one chunk per image containing `caption (VLM) + OCR text`, with `image` path and `page` metadata; cross-modal flow = VLM extracts entities → symbol search → compare → answer with both `[image:...]` and `[file:line]`.

### 1.4 Structured artefacts (cheap, high precision — do all of them)

- OpenAPI/Swagger YAML/JSON → endpoint inventory (method, path, summary, schema refs).
- `.sql` → DDL table/column inventory.
- `.log/.txt/.json` logs → line-level chunks with timestamp + severity metadata.
- JUnit/pytest XML → test name, class, status, failure message.

---

## 2. Indexing / retrieval strategies

| # | Strategy | Pros | Cons | Use? |
|---|---|---|---|---|
| 1 | **BM25 sparse** (`rank-bm25` 0.2.2, or SQLite FTS5) | Exact identifiers, error codes, acronyms; no model; fast; interpretable | No semantics; tokenisation matters — split camelCase/snake_case | **Yes, mandatory** |
| 2 | **Dense single-vector** | Semantic/fuzzy NL queries; language-agnostic | Misses exact IDs; memory = chunks × dims | **Yes, mandatory** |
| 3 | **Hybrid RRF fusion** `score = Σ 1/(60+rank_i)` | Best of both; rank-based, no score calibration; Anthropic's 49% failure reduction with contextual embedding + BM25 | Needs both indexes; k needs a quick sweep | **Yes — default fusion** |
| 4 | **Metadata filtering** (repo_id, path, lang, modality) | Prevents cross-repo leakage (security requirement); scopes answers | FAISS has no native filter — prefilter IDs in SQLite | **Yes** |
| 5 | **Graph expansion** (NetworkX import/call edges) | Finds cross-file dependencies lexical search misses; satisfies graph-based retrieval requirement | Only as good as parsing; adds noise past 1 hop | **Yes, 1 hop only** |
| 6 | **Contextual retrieval (LLM prepend)** | Large recall lift on ambiguous chunks | One LLM call per chunk | **Free variant only**: deterministic `FILE > CLASS > FUNCTION` header |
| 7 | **Late chunking** (embed whole doc, pool per chunk) | No per-chunk LLM cost; context baked into vector | Needs long-context mean-pooling embedder; does not help BM25; model lock-in | Skip |
| 8 | **Parent-child / small-to-big** | Retrieve precise small child, feed larger parent to LLM | Extra metadata and bookkeeping | Only for docs if time remains |
| 9 | **Cross-encoder reranking** (`flashrank` 0.2.10 or `rerankers` 0.10.0) | Usually the largest single post-retrieval quality lift; Anthropic reports up to 67% failure reduction with reranker | Extra model + latency; another thing to break | **Stretch** — after eval harness is green |
| 10 | **HyDE / multi-query rewrite** | Helps vague queries | Doubles LLM calls; Anthropic found HyDE helped less than contextual chunking | Skip |
| 11 | **ColBERT / multi-vector late interaction** | Token-level matching, strong on code | Per-token vectors = heavy storage; limited ecosystem | Skip |
| 12 | **RAGAS/DeepEval/custom eval** | Mandatory; catches fabrication | Takes time | **Yes** — custom script with 18 questions |

**Stack:** BM25 + dense → RRF → metadata filter → 1-hop graph expansion → dedupe by `(path, start_line)` → top 8 into the agent. That is three distinct retrieval approaches, comfortably above the "at least two" requirement.

### Embedding model

Replace `all-MiniLM-L6-v2` (256-token truncation). Recommended: **`Qwen/Qwen3-Embedding-0.6B`** — Apache 2.0, 32K context, strong on code retrieval (Qwen3 family tops MTEB-Code in current write-ups), Matryoshka dimensions so you can use 512 dims to keep the index small. Load via `sentence-transformers` 6.3.0 (guaranteed) or fastembed 0.9.1 if `TextEmbedding.list_supported_models()` lists it. Cheap baseline/fallback: `BAAI/bge-m3` (MIT, dense + sparse, 8K context, 1024 dims). Avoid non-commercial licences (Jina v5 weights are CC BY-NC 4.0) for a submission repo.

---

## 3. Vector database decision

Versions from PyPI on 2026-12-07.

| Store | Version | Pros | Cons | Verdict |
|---|---|---|---|---|
| **Qdrant** (embedded/local mode) | `qdrant-client` 1.20.0 | Rust engine; **no server/Docker needed**; native payload filtering by repo/path/lang/modality; named vectors for dense+sparse; native RRF fusion; switch to server mode later by changing one URL | Local mode has a few feature differences from server mode; slightly more setup than FAISS | **PRIMARY** |
| **FAISS** | `faiss-cpu` 1.16.1 | Fastest raw search (~1 ms flat at 100k vectors); explicitly listed in the problem statement; zero server; widest index choice (IVF/HNSW/PQ/GPU) | A library, not a DB — no CRUD, no metadata, no filtering; you build ID mapping + persistence + BM25 yourself | **FALLBACK** (or primary if Qdrant local misbehaves) |
| **Chroma** | `chromadb` 1.5.9 | Easiest Python API, embedded, metadata filtering built in | Heavier than FAISS; degradation at larger scale; hybrid support newer | Viable but no advantage here |
| **LanceDB** | `lancedb` 0.42.1 | Embedded Rust, Arrow-native, serverless, versioning, multimodal-friendly | Newer ecosystem, fewer examples; more integration time | Skip for 8 h |
| **sqlite-vec** | `sqlite-vec` 0.1.9 | Vectors + metadata + FTS5 BM25 in **one SQLite file** — elegant | Early version (0.1.x), limited index types, small community | Interesting future option, not day-one |
| **pgvector** | `pgvector` 0.5.1 | HNSW/IVFFlat, SQL joins + filters, production-proven | Requires a running Postgres (none here; podman uninstalled) | Skip |
| **Weaviate** | `weaviate-client` 4.25.1 | Built-in hybrid + embeddings + GraphQL | Highest resource footprint, steepest learning curve | Overbuilt |
| **Milvus** | `pymilvus` 3.0.4 | Billions of vectors, enterprise scale | etcd + MinIO + MQ — multiple services | Way too heavy |
| Redis / OpenSearch / Pinecone | — | Mature, managed options | Need a server or an external account/key | Skip |

**Decision:** **Qdrant in embedded/local mode**, index path from `VECTOR_DB_PATH` (currently `./data/indexes`, relative to `backend/`). Store dense embeddings as named vector `code_dense`; keep BM25 in Python (`rank_bm25`) and fuse with RRF yourself — do not depend on Qdrant sparse support on day one. Payloads: `repo_id`, `path`, `lang`, `modality`, `symbol_kind`, `symbol_name`, `start_line`, `end_line`, `page`.

**Fallback trigger:** if Qdrant local mode fails within the first hour, swap `HybridIndexer` internals to FAISS `IndexFlatIP` (normalised → cosine) + SQLite metadata; keep the same method signatures so `HybridRetriever` is untouched. Budget 30 minutes for the swap.

---

## 4. Concrete changes to the scaffold

**`backend/pyproject.toml` — add:**
```
qdrant-client>=1.20.0
rank-bm25>=0.2.2
sentence-transformers>=6.3.0
tree-sitter>=0.27.0
tree-sitter-language-pack>=2.0.0
pymupdf>=2.2
pillow>=11.0
paddleocr>=3.8        # or pytesseract if PaddleOCR install is slow
networkx>=3.4
numpy>=2.0
```
Optional (stretch): `flashrank>=0.2.10`, `docling>=2.156` (only if PDFs dominate).

**`.env.example` / `core/config.py`:**
- `EMBEDDING_MODEL=Qwen/Qwen3-Embedding-0.6B` (fallback `BAAI/bge-m3`)
- add `EMBEDDING_DIM=512`, `RRF_K=60`, `TOP_K=8`, `GRAPH_HOPS=1`
- point `VECTOR_DB_PATH` / `REPO_STORAGE_PATH` at `X:\Python Projects\HCL_TECH-Production\backend\data\...` explicitly, or keep relative and always launch uvicorn from `backend/`
- add `HF_HOME=D:\models\huggingface` (and the other cache vars) — **never** on `X:`

**File ownership (matches `docs/TEAM_GUIDE.md`):**
- `parsers/code_parser.py` → tree-sitter + `ast`, symbol table, import edges
- `parsers/doc_parser.py` → markdown headings + PyMuPDF page chunks
- `parsers/image_parser.py` → VLM caption + OCR
- `file_router.py` → 8-category classifier + skip dirs + size caps
- `graph_builder.py` → NetworkX edges from parser output
- `indexer.py` → `HybridIndexer` (Qdrant dense + in-process BM25)
- `rag/retriever.py` → RRF + metadata filter + graph expansion
- `rag/tools.py` → `read_symbol`, `trace_imports`, `describe_image`, `grep_logs`

---

## 5. Verification before accepting the stack

1. `uv run pytest -v` — existing contract/security tests still pass.
2. Ingest a fixture ZIP with 1 Python file, 1 markdown file, 1 PNG; assert chunk metadata has non-null `start_line` for code and `image` for the PNG.
3. Assert `vector_search("authenticate_user")` and `bm25_search("authenticate_user")` both rank that symbol in top 3, and RRF keeps it in top 5 when either alone fails.
4. Log parse success rate per language; fail the check if any language used for the target repo is below 95%.
5. Run `eval/run_eval.py`; record Recall@8, MRR, citation accuracy, multimodal accuracy. Compare AST chunks vs line chunks on the same 18 questions — that is our evidence, not a blog post's.
6. Confirm no quoted third-party benchmark is reported as *our* metric in `eval/REPORT.md`.

## 6. Sources consulted (external claims, not our results)

- cAST: AST structural chunking, +4.3 Recall@5 on RepoEval, +2.67 pass@1 on SWE-bench (paper review summaries).
- Anthropic Contextual Retrieval: 35% / 49% / 67% reductions in top-20 failed retrievals (contextual embeddings / +BM25 / +reranker), on Anthropic's corpus with Gemini Text 004 + Claude 3 Haiku.
- Practitioner code-chunking benchmark: 44.2% vs 89.6% top-1, 38.1% vs 0% broken chunks (single blog, directional only).
- Symbol-indexing benchmark: 1.6–3.9× fewer tokens/query (three frameworks, 1,214 files).
- PDF parser benchmarks: Parsebridge 2026, docling.org comparison (27 Oct 2026).
- Local vector DB benchmark (finngarden.com, 27 Oct 2026): 100k rows, exact search 0.7–1.7 ms for FAISS/numpy vs 8–46 ms for DBs; all stores 97.9–100% correct at defaults.
- PyPI JSON API, checked 2026-12-07 for all versions listed above.
