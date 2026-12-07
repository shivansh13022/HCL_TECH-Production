import hashlib
import math
import re
from collections.abc import Callable

import httpx

from app.core.config import get_settings

_TOKEN_PATTERN = re.compile(r"[A-Za-z_][\w]*|\d+")


class EmbeddingClient:
    """Gemma embeddings via Ollama, with a deterministic offline fallback."""

    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        batch_size: int | None = None,
        timeout: float | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        settings = get_settings()
        self.model = model or settings.embedding_model
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.batch_size = batch_size or max(settings.embedding_batch_size, 64)
        self.timeout = timeout or settings.ollama_request_timeout
        self.dim = settings.embedding_dim
        self._client = client
        self.backend = f"ollama:{self.model}"

    def embed(
        self,
        texts: list[str],
        *,
        on_batch: Callable[[int, int], None] | None = None,
    ) -> list[list[float]]:
        if not texts:
            return []
        try:
            vectors = self._embed_with_ollama(texts, on_batch=on_batch)
            self.backend = f"ollama:{self.model}"
            return vectors
        except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
            self.backend = "hash-fallback"
            if callable(on_batch):
                on_batch(len(texts), len(texts))
            return [self._hash_embed(text) for text in texts]

    def _embed_with_ollama(
        self,
        texts: list[str],
        *,
        on_batch: Callable[[int, int], None] | None = None,
    ) -> list[list[float]]:
        vectors: list[list[float]] = []
        total = len(texts)

        def run_batches(http: httpx.Client) -> None:
            for start in range(0, total, self.batch_size):
                batch = texts[start : start + self.batch_size]
                payload = {"model": self.model, "input": batch, "truncate": True}
                response = http.post(f"{self.base_url}/api/embed", json=payload)
                response.raise_for_status()
                data = response.json()
                embeddings = data.get("embeddings")
                if not isinstance(embeddings, list) or len(embeddings) != len(batch):
                    raise ValueError("Embedding service returned an invalid response")
                vectors.extend([list(map(float, vector)) for vector in embeddings])
                if callable(on_batch):
                    on_batch(len(vectors), total)

        if self._client is not None:
            run_batches(self._client)
        else:
            with httpx.Client(timeout=self.timeout) as http:
                run_batches(http)

        if vectors:
            self.dim = len(vectors[0])
        return vectors

    def _hash_embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for token in _TOKEN_PATTERN.findall(text.lower()):
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=32).digest()
            index = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm:
            vector = [value / norm for value in vector]
        return vector


_embedder: EmbeddingClient | None = None


def get_embedder() -> EmbeddingClient:
    global _embedder
    if _embedder is None:
        _embedder = EmbeddingClient()
    return _embedder


def set_embedder(embedder: EmbeddingClient | None) -> None:
    global _embedder
    _embedder = embedder
