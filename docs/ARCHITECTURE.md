# CodeSense Architecture

## High-Level System Flow

```mermaid
flowchart LR
    User["Developer / UI (React + Vite)"] -->|"Auth + REST API"| API["FastAPI Backend + JWT Auth"]
    subgraph Ingestion["Ingestion & Indexing Pipeline"]
        Input["GitHub URL / ZIP Upload"] --> SafeLoad["Safe Clone / Traversal-Checked Extract"]
        SafeLoad --> Router["File Router (Code, Docs, PDF, Images, Logs, Specs)"]
        Router --> Parsers["AST / Doc / Vision-OCR Parsers"]
        Parsers --> VectorBM25["Hybrid Index (Vector + BM25)"]
        Parsers --> Graph["Dependency Graph (NetworkX)"]
    end
    subgraph AgenticRAG["Agentic RAG & Tools"]
        Planner["Agentic Orchestrator"] --> Tools["Tools: Hybrid Search, AST, Graph, Log, Diagram"]
        Tools --> VectorBM25
        Tools --> Graph
        Planner --> Guard["Prompt-Injection & Evidence Guard"]
    end
    API --> Ingestion
    API --> AgenticRAG
    Guard -->|"Grounded Answer + File/Line Citations"| User
```

## Design Decisions
- **Contract-First Development**: Pydantic v2 schemas in `backend/app/schemas/` mirror TypeScript interfaces in `frontend/src/types/api.ts`.
- **Hybrid + Graph Retrieval**: Combines semantic vector search, keyword/BM25 search, and AST/module dependency traversal.
- **Security by Default**: Repository inputs are treated as untrusted; ZIP extraction enforces path-traversal checks; generated tests are never auto-executed.

## Security Assumptions & Limitations
- *TODO (Member 3 & 4)*: Document token storage, rate limits, untrusted repo sandboxing, and LLM provider data-handling assumptions here before submission.

## Known Limitations
- *TODO (All)*: Document unsupported languages, OCR/diagram resolution limits, and evaluation failure modes here.
