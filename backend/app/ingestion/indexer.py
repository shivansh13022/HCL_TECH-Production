class HybridIndexer:
    """Stores and manages vector + BM25 chunks per repository.

    TODO (Member 2): Integrate ChromaDB / FAISS / Qdrant + SentenceTransformers + BM25 index.
    """

    def __init__(self) -> None:
        self._store: dict[str, list[dict]] = {}

    def index_chunks(self, repo_id: str, chunks: list[dict]) -> int:
        existing = self._store.setdefault(repo_id, [])
        existing.extend(chunks)
        return len(chunks)

    def get_chunks(self, repo_id: str) -> list[dict]:
        return self._store.get(repo_id, [])

    def clear_repo(self, repo_id: str) -> None:
        self._store.pop(repo_id, None)
