import json
import os
import pickle
import re
from pathlib import Path
from typing import Any

import networkx as nx
from qdrant_client import QdrantClient
from qdrant_client.models import FieldCondition, Filter, MatchValue
from sentence_transformers import SentenceTransformer

from app.core.config import get_settings, graph_path as repo_graph_path, raw_dir, repo_dir
from app.ingestion.indexer import hybrid_indexer

_ARTIFACT_FILES = {"graph.json", "graph.kuzu", "graph.kuzu.wal", "chunks.jsonl", "manifest.json"}

SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    ".next",
}

TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs", ".cpp", ".c", ".h",
    ".php", ".rb", ".sql", ".md", ".txt", ".json", ".yaml", ".yml", ".toml",
    ".xml", ".html", ".css", ".log", ".sh", ".env",
}


class HybridRetriever:
    """Combines Qdrant vector search, BM25 keyword search, dependency graph, and safe file reading."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._embedder: SentenceTransformer | None = None

    def _get_embedder(self) -> SentenceTransformer:
        if self._embedder is None:
            self._embedder = SentenceTransformer(self.settings.embedding_model)
        return self._embedder

    def _repo_dir(self, repo_id: str) -> Path:
        raw = raw_dir(repo_id).resolve()
        if raw.exists():
            return raw
        return repo_dir(repo_id).resolve()

    def _index_dir(self, repo_id: str) -> Path:
        return (Path(self.settings.vector_db_path) / repo_id).resolve()

    def _tokenize(self, text: str) -> list[str]:
        return re.findall(r"[A-Za-z0-9_]+", text.lower())

    def _normalize_hit(self, payload: dict[str, Any], score: float, source: str) -> dict[str, Any]:
        return {
            "file_path": str(payload.get("file_path", "")),
            "start_line": payload.get("start_line"),
            "end_line": payload.get("end_line"),
            "modality": str(payload.get("modality", "code")),
            "symbol_name": payload.get("symbol_name") or payload.get("symbol"),
            "snippet": str(payload.get("snippet") or payload.get("text") or ""),
            "page_or_asset": payload.get("page_or_asset") or payload.get("page"),
            "score": float(score),
            "source": source,
        }

    def vector_search(
        self,
        repo_id: str,
        query: str,
        top_k: int = 8,
        modality: str | None = None,
    ) -> list[dict[str, Any]]:
        """Semantic search against the Qdrant index for this repo."""
        try:
            fetch_limit = top_k * 2 if modality else top_k
            indexer_hits = hybrid_indexer.vector_search(repo_id, query, top_k=fetch_limit)
            if indexer_hits:
                filtered = [
                    self._normalize_hit(item, item.get("score", 0.0), "qdrant")
                    for item in indexer_hits
                    if not modality or item.get("modality") == modality
                ]
                return filtered[:top_k]
        except Exception:
            pass

        qdrant_path = self._index_dir(repo_id) / "qdrant"
        if not qdrant_path.exists():
            return []

        collection_name = f"repo_{repo_id}"
        embedder = self._get_embedder()
        query_vector = embedder.encode(query, normalize_embeddings=True).tolist()

        query_filter = None
        if modality:
            query_filter = Filter(
                must=[FieldCondition(key="modality", match=MatchValue(value=modality))]
            )

        client = QdrantClient(path=str(qdrant_path))
        results: list[dict[str, Any]] = []
        try:
            if not client.collection_exists(collection_name):
                return []

            response = client.query_points(
                collection_name=collection_name,
                query=query_vector,
                query_filter=query_filter,
                limit=top_k,
            )
            for point in response.points:
                payload = point.payload or {}
                results.append(self._normalize_hit(payload, point.score, "qdrant"))
        finally:
            client.close()

        return results

    def bm25_search(
        self,
        repo_id: str,
        query: str,
        top_k: int = 8,
        modality: str | None = None,
    ) -> list[dict[str, Any]]:
        """Exact keyword/symbol search using Qdrant sparse BM25, legacy bm25.pkl, or raw-file fallback."""
        try:
            fetch_limit = top_k * 2 if modality else top_k
            indexer_hits = hybrid_indexer.bm25_search(repo_id, query, top_k=fetch_limit)
            if indexer_hits:
                filtered = [
                    self._normalize_hit(item, item.get("score", 0.0), "bm25")
                    for item in indexer_hits
                    if not modality or item.get("modality") == modality
                ]
                return filtered[:top_k]
        except Exception:
            pass

        bm25_path = self._index_dir(repo_id) / "bm25.pkl"
        query_tokens = self._tokenize(query)
        if not query_tokens:
            return []

        if bm25_path.exists():
            with open(bm25_path, "rb") as f:
                data = pickle.load(f)

            bm25 = data.get("bm25")
            chunks = data.get("chunks", [])
            if bm25 is None or not chunks:
                return []

            scores = bm25.get_scores(query_tokens)
            scored_indices: list[tuple[float, int]] = []
            for idx in range(len(chunks)):
                score = float(scores[idx])
                if score <= 0.0:
                    continue
                chunk = chunks[idx]
                if modality and chunk.get("modality") != modality:
                    continue
                scored_indices.append((score, idx))

            scored_indices.sort(key=lambda item: item[0], reverse=True)
            results: list[dict[str, Any]] = []
            for score, idx in scored_indices[:top_k]:
                results.append(self._normalize_hit(chunks[idx], score, "bm25"))
            return results

        # Fallback if index hasn't been written yet: scan raw repo files
        return self._fallback_keyword_scan(repo_id, query_tokens, top_k=top_k)

    def _fallback_keyword_scan(
        self,
        repo_id: str,
        query_tokens: list[str],
        top_k: int = 8,
    ) -> list[dict[str, Any]]:
        """Lightweight keyword scan over raw repo files so the agent works before indexing finishes."""
        repo_root = self._repo_dir(repo_id)
        if not repo_root.exists():
            return []

        token_set = set(query_tokens)
        candidates: list[dict[str, Any]] = []

        for root, dirs, files in os.walk(repo_root):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for filename in files:
                if filename in _ARTIFACT_FILES:
                    continue
                file_path = Path(root) / filename
                if file_path.suffix.lower() not in TEXT_EXTENSIONS:
                    continue
                try:
                    content = file_path.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue

                lines = content.splitlines()
                best_score = 0
                best_line_idx = 0
                for i, line in enumerate(lines):
                    line_tokens = set(self._tokenize(line))
                    overlap = len(token_set.intersection(line_tokens))
                    if overlap > best_score:
                        best_score = overlap
                        best_line_idx = i

                if best_score > 0:
                    start = max(0, best_line_idx - 3)
                    end = min(len(lines), best_line_idx + 8)
                    snippet = "\n".join(lines[start:end])
                    rel_path = file_path.relative_to(repo_root).as_posix()
                    candidates.append(
                        {
                            "file_path": rel_path,
                            "start_line": start + 1,
                            "end_line": end,
                            "modality": "docs" if file_path.suffix.lower() in {".md", ".txt"} else "code",
                            "symbol_name": None,
                            "snippet": snippet,
                            "page_or_asset": None,
                            "score": float(best_score),
                            "source": "raw_fallback",
                        }
                    )

        candidates.sort(key=lambda item: item["score"], reverse=True)
        return candidates[:top_k]

    def retrieve(
        self,
        repo_id: str,
        query: str,
        top_k: int = 8,
        modality: str | None = None,
    ) -> list[dict[str, Any]]:
        """Hybrid retrieval merging Qdrant vector search and BM25 via Reciprocal Rank Fusion (RRF)."""
        fetch_k = max(top_k * 2, 12)
        vector_hits = self.vector_search(repo_id, query, top_k=fetch_k, modality=modality)
        bm25_hits = self.bm25_search(repo_id, query, top_k=fetch_k, modality=modality)

        rrf_k = 60
        fused_scores: dict[tuple[str, Any, Any], float] = {}
        fused_docs: dict[tuple[str, Any, Any], dict[str, Any]] = {}

        for rank, hit in enumerate(vector_hits, start=1):
            key = (hit["file_path"], hit.get("start_line"), hit.get("end_line"))
            fused_scores[key] = fused_scores.get(key, 0.0) + (1.0 / (rrf_k + rank))
            if key not in fused_docs:
                fused_docs[key] = hit

        for rank, hit in enumerate(bm25_hits, start=1):
            key = (hit["file_path"], hit.get("start_line"), hit.get("end_line"))
            fused_scores[key] = fused_scores.get(key, 0.0) + (1.0 / (rrf_k + rank))
            if key not in fused_docs:
                fused_docs[key] = hit

        ranked_keys = sorted(fused_scores.keys(), key=lambda k: fused_scores[k], reverse=True)
        merged: list[dict[str, Any]] = []
        for key in ranked_keys[:top_k]:
            doc = dict(fused_docs[key])
            doc["score"] = round(fused_scores[key], 5)
            merged.append(doc)

        return merged

    def _load_graph(self, repo_id: str) -> nx.DiGraph:
        """Load NetworkX directed dependency graph from graph.json."""
        graph_file = repo_graph_path(repo_id)
        if not graph_file.exists():
            graph_file = self._index_dir(repo_id) / "graph.json"
        if not graph_file.exists():
            return nx.DiGraph()

        with open(graph_file, "r", encoding="utf-8") as f:
            raw_data = json.load(f)

        # Support both NetworkX node-link JSON and simple {node: [neighbors]} dicts
        if isinstance(raw_data, dict) and "nodes" in raw_data and ("links" in raw_data or "edges" in raw_data):
            return nx.node_link_graph(raw_data, directed=True)

        graph = nx.DiGraph()
        if isinstance(raw_data, dict):
            for src, targets in raw_data.items():
                graph.add_node(src)
                if isinstance(targets, list):
                    for dst in targets:
                        graph.add_edge(src, dst)
        return graph

    def get_dependency_neighbors(
        self,
        repo_id: str,
        target: str,
        direction: str = "both",
        depth: int = 2,
    ) -> dict[str, Any]:
        """Return upstream callers and downstream callees for a file or symbol."""
        graph = self._load_graph(repo_id)
        if graph.number_of_nodes() == 0:
            return {"target": target, "matched_nodes": [], "upstream": [], "downstream": []}

        matched_nodes: list[str] = []
        target_lower = target.lower()
        for node in graph.nodes:
            if target_lower in str(node).lower():
                matched_nodes.append(str(node))

        upstream_set: set[str] = set()
        downstream_set: set[str] = set()

        for node in matched_nodes:
            if direction in ("both", "upstream"):
                ancestors = nx.single_source_shortest_path_length(graph.reverse(copy=False), node, cutoff=depth)
                for n in ancestors:
                    if n != node:
                        upstream_set.add(str(n))
            if direction in ("both", "downstream"):
                descendants = nx.single_source_shortest_path_length(graph, node, cutoff=depth)
                for n in descendants:
                    if n != node:
                        downstream_set.add(str(n))

        return {
            "target": target,
            "matched_nodes": matched_nodes[:10],
            "upstream": sorted(upstream_set)[:25],
            "downstream": sorted(downstream_set)[:25],
        }

    def graph_expand(self, repo_id: str, file_paths: list[str]) -> list[str]:
        """Expand a list of retrieved file paths with 1-hop dependency neighbors."""
        expanded: set[str] = set()
        for path in file_paths:
            info = self.get_dependency_neighbors(repo_id, path, direction="both", depth=1)
            for item in info["upstream"]:
                expanded.add(item)
            for item in info["downstream"]:
                expanded.add(item)
        return sorted(expanded)

    def resolve_safe_path(self, repo_id: str, relative_path: str) -> Path | None:
        """Resolve a file path strictly inside the repo directory (blocks path traversal)."""
        repo_root = self._repo_dir(repo_id)
        if not repo_root.exists():
            return None

        cleaned = relative_path.lstrip("/\\")
        candidate = (repo_root / cleaned).resolve()
        try:
            candidate.relative_to(repo_root)
        except ValueError:
            return None
        return candidate

    def read_file_lines(
        self,
        repo_id: str,
        file_path: str,
        start_line: int = 1,
        end_line: int = 120,
    ) -> dict[str, Any]:
        """Read exact line numbers from a repository file safely."""
        safe_path = self.resolve_safe_path(repo_id, file_path)
        if safe_path is None or not safe_path.is_file():
            return {"error": f"File not found or path blocked: {file_path}", "content": ""}

        try:
            all_lines = safe_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError as exc:
            return {"error": f"Could not read file: {exc}", "content": ""}

        total_lines = len(all_lines)
        clamped_start = max(1, start_line)
        clamped_end = min(total_lines, max(clamped_start, end_line))
        # Cap at 200 lines per call to keep LLM context clean
        if clamped_end - clamped_start > 200:
            clamped_end = clamped_start + 200

        numbered_lines: list[str] = []
        for line_num in range(clamped_start, clamped_end + 1):
            numbered_lines.append(f"{line_num}: {all_lines[line_num - 1]}")

        return {
            "file_path": file_path,
            "start_line": clamped_start,
            "end_line": clamped_end,
            "total_lines": total_lines,
            "content": "\n".join(numbered_lines),
        }

    def list_repo_structure(
        self,
        repo_id: str,
        subdir: str = "",
        max_entries: int = 120,
    ) -> list[str]:
        """List files inside the repository so the agent can orient itself."""
        repo_root = self._repo_dir(repo_id)
        if not repo_root.exists():
            return []

        base_dir = self.resolve_safe_path(repo_id, subdir) if subdir else repo_root
        if base_dir is None or not base_dir.is_dir():
            return []

        entries: list[str] = []
        for root, dirs, files in os.walk(base_dir):
            dirs[:] = sorted([d for d in dirs if d not in SKIP_DIRS])
            for filename in sorted(files):
                if filename in _ARTIFACT_FILES:
                    continue
                full_path = Path(root) / filename
                entries.append(full_path.relative_to(repo_root).as_posix())
                if len(entries) >= max_entries:
                    return entries
        return entries