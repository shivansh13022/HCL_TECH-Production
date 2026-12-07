class HybridRetriever:
    """Combines vector search, BM25 keyword search, and dependency graph expansion.

    TODO (Member 3): Connect to HybridIndexer & DependencyGraphBuilder from Member 2.
    """

    def vector_search(self, repo_id: str, query: str, top_k: int = 8) -> list[dict]:
        return []

    def bm25_search(self, repo_id: str, query: str, top_k: int = 8) -> list[dict]:
        return []

    def graph_expand(self, repo_id: str, file_paths: list[str]) -> list[str]:
        return []

    def retrieve(self, repo_id: str, query: str, top_k: int = 8) -> list[dict]:
        return [
            {
                "file_path": "README.md",
                "start_line": 1,
                "end_line": 10,
                "modality": "docs",
                "snippet": f"[Stub retrieval result for repo={repo_id}, query={query[:60]}]",
            }
        ]
