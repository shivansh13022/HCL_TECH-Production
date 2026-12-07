import json
import math
import re
import threading
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import httpx
from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ResponseHandlingException

from app.core.config import chunks_path, get_settings, qdrant_collection_name
from app.ingestion.embeddings import get_embedder

DENSE_VECTOR = "gemma"
BM25_VECTOR = "bm25"
_TOKEN_PATTERN = re.compile(r"[A-Za-z_][\w]*|\d+")


class _LocalSparseBM25:
    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        documents = [self._tokenize(text) for text in texts]
        self.vocab: dict[str, int] = {}
        for document in documents:
            for term in document:
                if term not in self.vocab:
                    self.vocab[term] = len(self.vocab)
        total = len(documents) or 1
        doc_frequency: Counter[str] = Counter()
        for document in documents:
            doc_frequency.update(set(document))
        self.idf = {
            term: math.log(1 + (total - count + 0.5) / (count + 0.5))
            for term, count in doc_frequency.items()
        }
        self.avgdl = sum(len(document) for document in documents) / total
        self.term_frequencies = [Counter(document) for document in documents]

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return [token.lower() for token in _TOKEN_PATTERN.findall(text)]

    def vector(self, text: str) -> models.SparseVector:
        terms = self._tokenize(text)
        length = len(terms) or 1
        indices: list[int] = []
        values: list[float] = []
        for term, frequency in Counter(terms).items():
            if term not in self.vocab:
                continue
            denominator = frequency + self.k1 * (1 - self.b + self.b * length / (self.avgdl or 1))
            weight = self.idf.get(term, 0.0) * frequency * (self.k1 + 1) / denominator
            if weight:
                indices.append(self.vocab[term])
                values.append(weight)
        return models.SparseVector(indices=indices, values=values)


class HybridIndexer:
    """Qdrant vector search (Gemma) + Qdrant sparse BM25, no external pickle index."""

    def __init__(self) -> None:
        self._client: QdrantClient | None = None
        self._lock = threading.RLock()
        self.backend = "unset"
        self.embedding_backend = "unset"
        self.native_bm25 = False
        self._store: dict[str, list[dict]] = {}
        self._local_bm25: dict[str, _LocalSparseBM25] = {}

    def _get_client(self) -> QdrantClient:
        if self._client is not None:
            return self._client
        settings = get_settings()
        try:
            client = QdrantClient(
                url=settings.qdrant_url,
                api_key=settings.qdrant_api_key or None,
                timeout=min(settings.ollama_request_timeout, 2.0),
            )
            client.get_collections()
            self._client = client
            self.backend = "qdrant-server"
            self.native_bm25 = True
        except (httpx.HTTPError, ResponseHandlingException, OSError, ValueError, KeyError, TypeError):
            Path(settings.qdrant_local_path).mkdir(parents=True, exist_ok=True)
            self._client = QdrantClient(path=settings.qdrant_local_path)
            self.backend = "qdrant-local"
            self.native_bm25 = False
        return self._client

    def index_chunks(
        self,
        repo_id: str,
        chunks: list[dict],
        *,
        on_embed_progress: Callable[[int, int], None] | None = None,
    ) -> int:
        settings = get_settings()
        texts = [self._chunk_text(chunk) for chunk in chunks]
        vectors = get_embedder().embed(texts, on_batch=on_embed_progress)
        self.embedding_backend = get_embedder().backend

        client = self._get_client()
        collection = qdrant_collection_name(repo_id)
        dimension = len(vectors[0]) if vectors else settings.embedding_dim

        with self._lock:
            for attempt in range(4):
                try:
                    if client.collection_exists(collection):
                        client.delete_collection(collection)

                    sparse_config = (
                        models.SparseVectorParams(modifier=models.Modifier.IDF)
                        if self.native_bm25
                        else models.SparseVectorParams()
                    )
                    client.create_collection(
                        collection_name=collection,
                        vectors_config={
                            DENSE_VECTOR: models.VectorParams(size=dimension, distance=models.Distance.COSINE)
                        },
                        sparse_vectors_config={BM25_VECTOR: sparse_config},
                    )
                    break
                except PermissionError:
                    if attempt == 3:
                        raise
                    time.sleep(0.25 * (attempt + 1))

        local_engine: _LocalSparseBM25 | None = None
        if not self.native_bm25:
            local_engine = _LocalSparseBM25(texts)
            self._local_bm25[repo_id] = local_engine

        points: list[models.PointStruct] = []
        for index, (chunk, vector, text) in enumerate(zip(chunks, vectors, texts)):
            sparse = (
                models.Document(text=text, model=settings.qdrant_bm25_model)
                if self.native_bm25
                else local_engine.vector(text)
            )
            points.append(
                models.PointStruct(
                    id=index,
                    vector={DENSE_VECTOR: vector, BM25_VECTOR: sparse},
                    payload={**chunk, "chunk_index": index},
                )
            )
        with self._lock:
            for start in range(0, len(points), 128):
                for attempt in range(4):
                    try:
                        client.upsert(collection_name=collection, points=points[start : start + 128], wait=True)
                        break
                    except PermissionError:
                        if attempt == 3:
                            raise
                        time.sleep(0.25 * (attempt + 1))

        self._store[repo_id] = chunks
        return len(chunks)

    def append_chunks(self, repo_id: str, extra_chunks: list[dict]) -> int:
        """Append enriched chunks (e.g., background VLM image descriptions) to an existing repo collection."""
        if not extra_chunks:
            return 0
        settings = get_settings()
        client = self._get_client()
        collection = qdrant_collection_name(repo_id)
        if not client.collection_exists(collection):
            return self.index_chunks(repo_id, extra_chunks)

        existing = list(self.get_chunks(repo_id))
        base_index = len(existing)
        texts = [self._chunk_text(chunk) for chunk in extra_chunks]
        vectors = get_embedder().embed(texts)
        local_engine = self._local_bm25.get(repo_id)
        if not self.native_bm25 and local_engine is None:
            local_engine = _LocalSparseBM25([self._chunk_text(c) for c in existing + extra_chunks])
            self._local_bm25[repo_id] = local_engine

        points: list[models.PointStruct] = []
        for offset, (chunk, vector, text) in enumerate(zip(extra_chunks, vectors, texts)):
            idx = base_index + offset
            sparse = (
                models.Document(text=text, model=settings.qdrant_bm25_model)
                if self.native_bm25
                else local_engine.vector(text)
            )
            points.append(
                models.PointStruct(
                    id=idx,
                    vector={DENSE_VECTOR: vector, BM25_VECTOR: sparse},
                    payload={**chunk, "chunk_index": idx},
                )
            )
        with self._lock:
            for start in range(0, len(points), 128):
                for attempt in range(4):
                    try:
                        client.upsert(collection_name=collection, points=points[start : start + 128], wait=True)
                        break
                    except PermissionError:
                        if attempt == 3:
                            raise
                        time.sleep(0.25 * (attempt + 1))

        self._store[repo_id] = existing + extra_chunks
        return len(extra_chunks)

    def get_chunks(self, repo_id: str) -> list[dict]:
        if repo_id in self._store:
            return self._store[repo_id]
        client = self._get_client()
        collection = qdrant_collection_name(repo_id)
        if client.collection_exists(collection):
            points: list = []
            offset = None
            while True:
                batch, offset = client.scroll(
                    collection_name=collection,
                    limit=256,
                    with_payload=True,
                    with_vectors=False,
                    offset=offset,
                )
                points.extend(batch)
                if offset is None or not batch:
                    break
            points.sort(key=lambda point: point.payload.get("chunk_index", 0))
            chunks = [
                {key: value for key, value in point.payload.items() if key != "chunk_index"}
                for point in points
            ]
        else:
            legacy = chunks_path(repo_id)
            chunks = (
                [json.loads(line) for line in legacy.read_text(encoding="utf-8").splitlines()]
                if legacy.exists()
                else []
            )
        self._store[repo_id] = chunks
        return chunks

    def point_count(self, repo_id: str) -> int:
        client = self._get_client()
        collection = qdrant_collection_name(repo_id)
        if not client.collection_exists(collection):
            return 0
        return client.get_collection(collection).points_count or 0

    def vector_search(self, repo_id: str, query: str, top_k: int = 8) -> list[dict]:
        client = self._get_client()
        collection = qdrant_collection_name(repo_id)
        if not client.collection_exists(collection):
            return []
        query_vector = get_embedder().embed([query])[0]
        response = client.query_points(
            collection_name=collection,
            query=query_vector,
            using=DENSE_VECTOR,
            limit=top_k,
            with_payload=True,
        )
        return [self._result(self._payload(hit.payload), hit.score) for hit in response.points]

    def bm25_search(self, repo_id: str, query: str, top_k: int = 8) -> list[dict]:
        client = self._get_client()
        collection = qdrant_collection_name(repo_id)
        if not client.collection_exists(collection):
            return []
        if self.native_bm25:
            query_vector: object = models.Document(
                text=query, model=get_settings().qdrant_bm25_model
            )
        else:
            if repo_id not in self._local_bm25:
                self._local_bm25[repo_id] = _LocalSparseBM25(
                    [self._chunk_text(chunk) for chunk in self.get_chunks(repo_id)]
                )
            query_vector = self._local_bm25[repo_id].vector(query)
        response = client.query_points(
            collection_name=collection,
            query=query_vector,
            using=BM25_VECTOR,
            limit=top_k,
            with_payload=True,
        )
        return [self._result(self._payload(hit.payload), hit.score) for hit in response.points]

    def hybrid_search(self, repo_id: str, query: str, top_k: int = 8) -> list[dict]:
        semantic = self.vector_search(repo_id, query, top_k * 2)
        lexical = self.bm25_search(repo_id, query, top_k * 2)
        semantic_max = max((item["score"] for item in semantic), default=0.0) or 1.0
        lexical_max = max((item["score"] for item in lexical), default=0.0) or 1.0
        combined: dict[tuple[str, int, int], dict] = {}
        for source, results in (("vector", semantic), ("bm25", lexical)):
            normalizer = semantic_max if source == "vector" else lexical_max
            for item in results:
                key = (item["file_path"], item["start_line"], item["end_line"])
                entry = combined.setdefault(key, {**item, "score": 0.0, "sources": []})
                entry["score"] += item["score"] / normalizer
                entry["sources"].append(source)
        return sorted(combined.values(), key=lambda item: item["score"], reverse=True)[:top_k]

    def clear_repo(self, repo_id: str) -> None:
        client = self._get_client()
        collection = qdrant_collection_name(repo_id)
        if client.collection_exists(collection):
            client.delete_collection(collection)
        self._store.pop(repo_id, None)
        self._local_bm25.pop(repo_id, None)

    @staticmethod
    def _payload(payload: dict) -> dict:
        return {key: value for key, value in payload.items() if key != "chunk_index"}

    @staticmethod
    def _chunk_text(chunk: dict) -> str:
        extras = " ".join(
            str(chunk.get(key, "")) for key in ("symbol", "file_path", "caption", "ocr_text")
        )
        return f"{extras}\n{chunk.get('text', '')}"

    @staticmethod
    def _result(chunk: dict, score: float) -> dict:
        return {**chunk, "score": float(score), "snippet": chunk.get("text", "")[:600]}


hybrid_indexer = HybridIndexer()
