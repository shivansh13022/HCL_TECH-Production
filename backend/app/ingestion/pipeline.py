import asyncio
import json
import uuid
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import (
    chunks_path,
    get_settings,
    graph_path,
    kuzu_path,
    manifest_path,
    qdrant_collection_name,
    raw_dir,
    repo_dir,
)
from app.ingestion.file_router import route_file
from app.ingestion.git_loader import clone_github_repo
from app.ingestion.graph_builder import (
    DependencyGraphBuilder,
    register_graph_builder,
    release_graph_builder,
)
from app.ingestion.indexer import hybrid_indexer
from app.ingestion.parsers.code_parser import parse_code_file
from app.ingestion.parsers.doc_parser import parse_doc_file
from app.ingestion.parsers.image_parser import parse_image_file
from app.ingestion.zip_loader import safe_extract_zip
from app.schemas.repository import IngestResponse, RepoStatusEnum, RepoStatusResponse

_ARTIFACT_FILES = {"graph.json", "graph.kuzu", "chunks.jsonl", "manifest.json"}


@dataclass
class IndexingResult:
    files_processed: int = 0
    files_skipped: int = 0
    unsupported_files: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    artefact_counts: dict[str, int] = field(default_factory=dict)
    chunk_count: int = 0
    graph_backend: str = "kuzu"


def index_repository(
    repo_id: str,
    *,
    source_root: Path | None = None,
    on_phase: Callable[[RepoStatusEnum], None] | None = None,
) -> IndexingResult:
    """Parse every routed artefact and write chunks, Qdrant indexes and the Kuzu graph."""
    settings = get_settings()
    root = source_root or _resolve_source_root(repo_id)
    result = IndexingResult()
    chunks: list[dict] = []
    release_graph_builder(repo_id)
    builder = DependencyGraphBuilder(repo_id)

    _advance(on_phase, RepoStatusEnum.parsing)
    for path in sorted(root.rglob("*")) if root.exists() else []:
        if not path.is_file() or path.name in _ARTIFACT_FILES:
            continue
        route = route_file(path, root)
        if route is None:
            result.files_skipped += 1
            if len(result.unsupported_files) < 50:
                result.unsupported_files.append(path.relative_to(root).as_posix())
            continue
        if path.stat().st_size > settings.max_indexed_file_bytes:
            result.files_skipped += 1
            if len(result.errors) < 50:
                result.errors.append(f"Skipped oversized file: {route.file_path}")
            continue

        try:
            if route.category == "code":
                artefact = parse_code_file(path, root)
                chunks.extend(artefact.chunks)
                builder.add_module(
                    route.file_path,
                    imports=artefact.imports,
                    calls=artefact.calls,
                    symbols=artefact.functions + artefact.classes,
                )
            elif route.category == "image":
                image = parse_image_file(path, root)
                chunks.extend(image.get("chunks", []))
            else:
                chunks.extend(parse_doc_file(path, root, modality=route.modality))
            result.files_processed += 1
            result.artefact_counts[route.modality] = result.artefact_counts.get(route.modality, 0) + 1
        except (OSError, ValueError, TypeError, KeyError, SyntaxError) as exc:
            result.files_skipped += 1
            if len(result.errors) < 50:
                result.errors.append(f"Failed to parse {route.file_path}: {exc}")

    _advance(on_phase, RepoStatusEnum.indexing)
    hybrid_indexer.index_chunks(repo_id, chunks)
    builder.save(graph_path(repo_id))
    result.graph_backend = "kuzu" if builder.kuzu_backend else "networkx"
    register_graph_builder(repo_id, builder)
    _write_chunks(repo_id, chunks)
    _write_manifest(repo_id, result)
    result.chunk_count = len(chunks)
    return result


def _resolve_source_root(repo_id: str) -> Path:
    raw = raw_dir(repo_id)
    return raw if raw.exists() else repo_dir(repo_id)


def _advance(callback: Callable[[RepoStatusEnum], None] | None, phase: RepoStatusEnum) -> None:
    if callable(callback):
        callback(phase)


def _write_chunks(repo_id: str, chunks: list[dict]) -> None:
    target = chunks_path(repo_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk, ensure_ascii=False) + "\n")


def _write_manifest(repo_id: str, result: IndexingResult) -> None:
    manifest = {
        "repo_id": repo_id,
        "indexed_at": datetime.now(UTC).isoformat(),
        "files_processed": result.files_processed,
        "files_skipped": result.files_skipped,
        "chunk_count": len(hybrid_indexer.get_chunks(repo_id)),
        "artefact_counts": dict(Counter(result.artefact_counts)),
        "embedding_backend": hybrid_indexer.embedding_backend,
        "vector_backend": hybrid_indexer.backend,
        "qdrant_collection": qdrant_collection_name(repo_id),
        "qdrant_points": hybrid_indexer.point_count(repo_id),
        "graph_backend": result.graph_backend,
        "artifacts": {
            "chunks": chunks_path(repo_id).name,
            "graph": graph_path(repo_id).name,
            "graph_db": kuzu_path(repo_id).name,
        },
    }
    target = manifest_path(repo_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


class IngestionManager:
    """Coordinates repository ingestion and tracks per-repository status."""

    def __init__(self) -> None:
        self._statuses: dict[str, RepoStatusResponse] = {}
        self._tasks: dict[str, asyncio.Task] = {}

    def start_url_ingestion(self, github_url: str, branch: str | None = None) -> IngestResponse:
        repo_id = uuid.uuid4().hex[:12]
        meta = clone_github_repo(github_url, raw_dir(repo_id), branch=branch)
        self._set_status(repo_id, meta, cloning=True)
        result = index_repository(repo_id, on_phase=self._phase_callback(repo_id))
        return self._finalize(repo_id, meta, result, f"Indexed {result.chunk_count} chunks from GitHub URL.")

    def start_zip_ingestion(self, filename: str, zip_bytes: bytes) -> IngestResponse:
        repo_id = uuid.uuid4().hex[:12]
        settings = get_settings()
        destination = raw_dir(repo_id)
        safe_extract_zip(zip_bytes, destination, max_bytes=settings.max_upload_bytes)
        meta = {
            "source": f"zip:{filename}",
            "branch_or_commit": "uploaded-archive",
        }
        self._set_status(repo_id, meta, cloning=True)
        result = index_repository(repo_id, source_root=destination, on_phase=self._phase_callback(repo_id))
        return self._finalize(
            repo_id,
            meta,
            result,
            f"Indexed {result.files_processed} files ({result.chunk_count} chunks).",
        )

    def start_background_indexing(self, repo_id: str, meta: dict[str, str]) -> asyncio.Task:
        """Schedule parsing/indexing in the background for API routes that return 202."""
        task = asyncio.create_task(self._index_in_background(repo_id, meta))
        self._tasks[repo_id] = task
        return task

    async def _index_in_background(self, repo_id: str, meta: dict[str, str]) -> None:
        self._set_status(repo_id, meta, cloning=True)
        try:
            result = await asyncio.to_thread(
                index_repository,
                repo_id,
                on_phase=self._phase_callback(repo_id),
            )
            self._finalize(repo_id, meta, result, f"Indexed {result.chunk_count} chunks.")
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            current = self._statuses.get(repo_id)
            if current is not None:
                current.status = RepoStatusEnum.failed
                current.errors.append(str(exc))

    def _set_status(self, repo_id: str, meta: dict[str, str], *, cloning: bool) -> None:
        self._statuses[repo_id] = RepoStatusResponse(
            repo_id=repo_id,
            source=meta.get("source", ""),
            branch_or_commit=meta.get("branch_or_commit", ""),
            status=RepoStatusEnum.cloning if cloning else RepoStatusEnum.queued,
        )

    def _phase_callback(self, repo_id: str):
        def set_phase(phase: RepoStatusEnum) -> None:
            current = self._statuses.get(repo_id)
            if current is not None:
                current.status = phase

        return set_phase

    def _finalize(
        self,
        repo_id: str,
        meta: dict[str, str],
        result: IndexingResult,
        message: str,
    ) -> IngestResponse:
        status = RepoStatusResponse(
            repo_id=repo_id,
            source=meta.get("source", ""),
            branch_or_commit=meta.get("branch_or_commit", ""),
            status=RepoStatusEnum.ready,
            files_processed=result.files_processed,
            files_skipped=result.files_skipped,
            unsupported_files=result.unsupported_files[:20],
            errors=result.errors,
            artefact_counts=result.artefact_counts,
        )
        self._statuses[repo_id] = status
        return IngestResponse(repo_id=repo_id, status=status.status, message=message)

    def get_status(self, repo_id: str) -> RepoStatusResponse | None:
        return self._statuses.get(repo_id)


ingestion_manager = IngestionManager()
