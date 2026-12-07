import asyncio
import json
import shutil
import threading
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
from app.ingestion.file_router import is_ignored_path, route_file
from app.ingestion.git_loader import clone_github_repo, validate_github_https_url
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

_ARTIFACT_FILES = {"graph.json", "graph.kuzu", "graph.kuzu.wal", "chunks.jsonl", "manifest.json"}


@dataclass
class IndexingResult:
    files_processed: int = 0
    files_skipped: int = 0
    total_files: int = 0
    unsupported_files: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    artefact_counts: dict[str, int] = field(default_factory=dict)
    chunk_count: int = 0
    graph_backend: str = "kuzu"
    deferred_images: list[Path] = field(default_factory=list)


def index_repository(
    repo_id: str,
    *,
    source_root: Path | None = None,
    on_phase: Callable[[RepoStatusEnum], None] | None = None,
    on_progress: Callable[[int, int, int, str], None] | None = None,
    meta: dict[str, str] | None = None,
    fast_mode: bool = False,
) -> IndexingResult:
    """Parse every routed artefact and write chunks, Qdrant indexes and the dependency graph."""
    settings = get_settings()
    root = source_root or _resolve_source_root(repo_id)
    result = IndexingResult()
    chunks: list[dict] = []
    release_graph_builder(repo_id)
    builder = DependencyGraphBuilder(repo_id, use_kuzu=not fast_mode)

    _advance(on_phase, RepoStatusEnum.parsing)
    candidate_files: list[Path] = []
    if root.exists():
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.name in _ARTIFACT_FILES:
                continue
            rel = path.relative_to(root)
            if ".git" in rel.parts:
                continue
            candidate_files.append(path)

    total_candidates = len(candidate_files)
    result.total_files = total_candidates
    _report_progress(on_progress, 0, total_candidates, 15, f"Parsing {total_candidates} file(s)...")

    for idx, path in enumerate(candidate_files, start=1):
        rel = path.relative_to(root)
        rel_posix = rel.as_posix()
        route = route_file(path, root)
        if route is None:
            result.files_skipped += 1
            if not is_ignored_path(rel) and len(result.unsupported_files) < 50:
                result.unsupported_files.append(rel_posix)
            if idx % 10 == 0 or idx == total_candidates:
                pct = 15 + int((idx / max(total_candidates, 1)) * 60)
                _report_progress(on_progress, result.files_processed, total_candidates, pct, f"Scanning {rel_posix}")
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
                if fast_mode:
                    chunks.append(
                        {
                            "file_path": route.file_path,
                            "start_line": 1,
                            "end_line": 1,
                            "modality": "image",
                            "kind": "image_summary",
                            "caption": f"Visual artefact: {route.file_path}",
                            "ocr_text": "",
                            "vision_source": "deferred",
                            "text": f"Visual artefact: {route.file_path}",
                        }
                    )
                    result.deferred_images.append(path)
                else:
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

        if idx % 5 == 0 or idx == total_candidates:
            pct = 15 + int((idx / max(total_candidates, 1)) * 60)
            _report_progress(
                on_progress,
                result.files_processed,
                total_candidates,
                pct,
                f"Parsing {route.file_path} ({idx}/{total_candidates})",
            )

    _advance(on_phase, RepoStatusEnum.indexing)
    _report_progress(
        on_progress,
        result.files_processed,
        total_candidates,
        76,
        f"Embedding & indexing {len(chunks)} chunk(s)...",
    )

    def on_embed_batch(done: int, total: int) -> None:
        pct = 76 + int((done / max(total, 1)) * 20)
        _report_progress(
            on_progress,
            result.files_processed,
            total_candidates,
            pct,
            f"Embedding chunks ({done}/{total})...",
        )

    hybrid_indexer.index_chunks(repo_id, chunks, on_embed_progress=on_embed_batch)
    _report_progress(
        on_progress,
        result.files_processed,
        total_candidates,
        96,
        "Saving dependency graph & manifest...",
    )
    builder.save(graph_path(repo_id))
    result.graph_backend = "kuzu" if builder.kuzu_backend else "networkx"
    register_graph_builder(repo_id, builder)
    _write_chunks(repo_id, chunks)
    result.chunk_count = len(chunks)
    _write_manifest(repo_id, result, meta=meta)
    _report_progress(on_progress, result.files_processed, total_candidates, 98, "Finalizing index...")
    return result


def _resolve_source_root(repo_id: str) -> Path:
    raw = raw_dir(repo_id)
    return raw if raw.exists() else repo_dir(repo_id)


def _advance(callback: Callable[[RepoStatusEnum], None] | None, phase: RepoStatusEnum) -> None:
    if callable(callback):
        callback(phase)


def _report_progress(
    callback: Callable[[int, int, int, str], None] | None,
    processed: int,
    total: int,
    percent: int,
    stage: str,
) -> None:
    if callable(callback):
        callback(processed, total, percent, stage)


def _write_chunks(repo_id: str, chunks: list[dict]) -> None:
    target = chunks_path(repo_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk, ensure_ascii=False) + "\n")


def _write_manifest(repo_id: str, result: IndexingResult, *, meta: dict[str, str] | None = None) -> None:
    manifest = {
        "repo_id": repo_id,
        "source": (meta or {}).get("source", ""),
        "branch_or_commit": (meta or {}).get("branch_or_commit", ""),
        "indexed_at": datetime.now(UTC).isoformat(),
        "files_processed": result.files_processed,
        "files_skipped": result.files_skipped,
        "total_files": result.total_files,
        "chunk_count": len(hybrid_indexer.get_chunks(repo_id)),
        "artefact_counts": dict(Counter(result.artefact_counts)),
        "unsupported_files": result.unsupported_files[:50],
        "errors": result.errors[:50],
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
        self._threads: dict[str, threading.Thread] = {}

    def start_url_ingestion(self, github_url: str, branch: str | None = None) -> IngestResponse:
        repo_id = uuid.uuid4().hex[:12]
        meta = clone_github_repo(github_url, raw_dir(repo_id), branch=branch)
        self._set_status(repo_id, meta, cloning=True)
        result = index_repository(
            repo_id,
            on_phase=self._phase_callback(repo_id),
            on_progress=self._progress_callback(repo_id),
            meta=meta,
        )
        return self._finalize(repo_id, meta, result, f"Indexed {result.chunk_count} chunks from GitHub URL.")

    def start_url_ingestion_async(self, github_url: str, branch: str | None = None) -> IngestResponse:
        validated_url = validate_github_https_url(github_url)
        repo_id = uuid.uuid4().hex[:12]
        meta = {
            "source": validated_url,
            "branch_or_commit": branch.strip() if branch and branch.strip() else "default",
        }
        self._statuses[repo_id] = RepoStatusResponse(
            repo_id=repo_id,
            source=meta["source"],
            branch_or_commit=meta["branch_or_commit"],
            status=RepoStatusEnum.queued,
            progress_percent=5,
            current_stage="Queued for cloning...",
        )

        def runner() -> None:
            try:
                current = self._statuses[repo_id]
                current.status = RepoStatusEnum.cloning
                current.progress_percent = 10
                current.current_stage = f"Cloning {validated_url}..."
                cloned_meta = clone_github_repo(validated_url, raw_dir(repo_id), branch=branch)
                current.branch_or_commit = cloned_meta.get("branch_or_commit", current.branch_or_commit)
                result = index_repository(
                    repo_id,
                    on_phase=self._phase_callback(repo_id),
                    on_progress=self._progress_callback(repo_id),
                    meta=cloned_meta,
                    fast_mode=True,
                )
                self._finalize(repo_id, cloned_meta, result, f"Indexed {result.chunk_count} chunks from GitHub URL.")
                self._start_enrichment_if_needed(repo_id, raw_dir(repo_id), result.deferred_images)
            except Exception as exc:
                current = self._statuses.get(repo_id)
                if current is not None:
                    current.status = RepoStatusEnum.failed
                    current.current_stage = "Ingestion failed"
                    current.errors.append(str(exc))

        thread = threading.Thread(target=runner, name=f"ingest-{repo_id}", daemon=True)
        self._threads[repo_id] = thread
        thread.start()
        return IngestResponse(
            repo_id=repo_id,
            status=RepoStatusEnum.queued,
            message=f"Started background ingestion for {validated_url}",
        )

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
        result = index_repository(
            repo_id,
            source_root=destination,
            on_phase=self._phase_callback(repo_id),
            on_progress=self._progress_callback(repo_id),
            meta=meta,
        )
        return self._finalize(
            repo_id,
            meta,
            result,
            f"Indexed {result.files_processed} files ({result.chunk_count} chunks).",
        )

    def start_zip_ingestion_async(self, filename: str, zip_bytes: bytes) -> IngestResponse:
        repo_id = uuid.uuid4().hex[:12]
        settings = get_settings()
        destination = raw_dir(repo_id)
        safe_extract_zip(zip_bytes, destination, max_bytes=settings.max_upload_bytes)
        meta = {
            "source": f"zip:{filename}",
            "branch_or_commit": "uploaded-archive",
        }
        self._statuses[repo_id] = RepoStatusResponse(
            repo_id=repo_id,
            source=meta["source"],
            branch_or_commit=meta["branch_or_commit"],
            status=RepoStatusEnum.queued,
            progress_percent=12,
            current_stage=f"Extracted {filename}, preparing index...",
        )

        def runner() -> None:
            try:
                result = index_repository(
                    repo_id,
                    source_root=destination,
                    on_phase=self._phase_callback(repo_id),
                    on_progress=self._progress_callback(repo_id),
                    meta=meta,
                    fast_mode=True,
                )
                self._finalize(
                    repo_id,
                    meta,
                    result,
                    f"Indexed {result.files_processed} files ({result.chunk_count} chunks).",
                )
                self._start_enrichment_if_needed(repo_id, destination, result.deferred_images)
            except Exception as exc:
                current = self._statuses.get(repo_id)
                if current is not None:
                    current.status = RepoStatusEnum.failed
                    current.current_stage = "Ingestion failed"
                    current.errors.append(str(exc))

        thread = threading.Thread(target=runner, name=f"ingest-zip-{repo_id}", daemon=True)
        self._threads[repo_id] = thread
        thread.start()
        return IngestResponse(
            repo_id=repo_id,
            status=RepoStatusEnum.queued,
            message=f"Extracted {filename}; indexing started in background.",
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
                on_progress=self._progress_callback(repo_id),
                meta=meta,
            )
            self._finalize(repo_id, meta, result, f"Indexed {result.chunk_count} chunks.")
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            current = self._statuses.get(repo_id)
            if current is not None:
                current.status = RepoStatusEnum.failed
                current.current_stage = "Ingestion failed"
                current.errors.append(str(exc))

    def _set_status(self, repo_id: str, meta: dict[str, str], *, cloning: bool) -> None:
        self._statuses[repo_id] = RepoStatusResponse(
            repo_id=repo_id,
            source=meta.get("source", ""),
            branch_or_commit=meta.get("branch_or_commit", ""),
            status=RepoStatusEnum.cloning if cloning else RepoStatusEnum.queued,
            progress_percent=10 if cloning else 5,
            current_stage="Cloning repository..." if cloning else "Queued",
        )

    def _phase_callback(self, repo_id: str):
        def set_phase(phase: RepoStatusEnum) -> None:
            current = self._statuses.get(repo_id)
            if current is not None:
                current.status = phase

        return set_phase

    def _progress_callback(self, repo_id: str):
        def set_progress(processed: int, total: int, percent: int, stage: str) -> None:
            current = self._statuses.get(repo_id)
            if current is not None:
                current.files_processed = processed
                current.total_files = total
                current.progress_percent = max(0, min(100, percent))
                current.current_stage = stage

        return set_progress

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
            total_files=result.total_files,
            progress_percent=100,
            current_stage="Ready",
            chunk_count=result.chunk_count,
            unsupported_files=result.unsupported_files[:20],
            errors=result.errors,
            artefact_counts=result.artefact_counts,
        )
        self._statuses[repo_id] = status
        return IngestResponse(repo_id=repo_id, status=status.status, message=message)

    def get_status(self, repo_id: str) -> RepoStatusResponse | None:
        in_mem = self._statuses.get(repo_id)
        if in_mem is not None:
            return in_mem

        manifest_file = manifest_path(repo_id)
        if manifest_file.exists():
            try:
                data = json.loads(manifest_file.read_text(encoding="utf-8"))
                status = RepoStatusResponse(
                    repo_id=repo_id,
                    source=str(data.get("source") or f"repo:{repo_id}"),
                    branch_or_commit=str(data.get("branch_or_commit") or ""),
                    status=RepoStatusEnum.ready,
                    files_processed=int(data.get("files_processed", 0)),
                    files_skipped=int(data.get("files_skipped", 0)),
                    total_files=int(data.get("total_files", data.get("files_processed", 0))),
                    progress_percent=100,
                    current_stage="Ready",
                    chunk_count=int(data.get("chunk_count", 0)),
                    unsupported_files=list(data.get("unsupported_files", []))[:20],
                    errors=list(data.get("errors", []))[:20],
                    artefact_counts=dict(data.get("artefact_counts", {})),
                )
                self._statuses[repo_id] = status
                return status
            except (OSError, ValueError, TypeError):
                return None
        return None

    def _start_enrichment_if_needed(self, repo_id: str, root: Path, deferred_images: list[Path]) -> None:
        if not deferred_images:
            return
        prioritized = sorted(
            deferred_images,
            key=lambda p: (
                0
                if any(k in p.as_posix().lower() for k in ("doc", "img", "asset", "diagram", "arch", "screenshot"))
                else 1,
                p.as_posix(),
            ),
        )[:40]
        current = self._statuses.get(repo_id)
        if current is not None:
            current.enrichment_status = "enriching"
            current.enrichment_remaining = len(prioritized)

        def enrich_worker() -> None:
            try:
                extra_chunks: list[dict] = []
                for idx, img_path in enumerate(prioritized, start=1):
                    if repo_id not in self._statuses and not repo_dir(repo_id).exists():
                        return
                    try:
                        parsed = parse_image_file(img_path, root)
                        img_chunks = parsed.get("chunks", [])
                        if img_chunks:
                            extra_chunks.extend(img_chunks)
                    except Exception:
                        pass
                    st = self._statuses.get(repo_id)
                    if st is not None:
                        st.enrichment_remaining = max(0, len(prioritized) - idx)

                if extra_chunks and repo_dir(repo_id).exists():
                    hybrid_indexer.append_chunks(repo_id, extra_chunks)
                    _write_chunks(repo_id, hybrid_indexer.get_chunks(repo_id))
                    st = self._statuses.get(repo_id)
                    if st is not None:
                        st.chunk_count = len(hybrid_indexer.get_chunks(repo_id))
            finally:
                st = self._statuses.get(repo_id)
                if st is not None:
                    st.enrichment_status = "complete"
                    st.enrichment_remaining = 0

        thread = threading.Thread(target=enrich_worker, name=f"enrich-{repo_id}", daemon=True)
        thread.start()

    def list_repositories(self) -> list[RepoStatusResponse]:
        """List all known repositories from memory and ./data/*/manifest.json."""
        repos_by_id: dict[str, RepoStatusResponse] = dict(self._statuses)
        base = Path(get_settings().repo_storage_path)
        if base.exists():
            for entry in base.iterdir():
                if not entry.is_dir():
                    continue
                rid = entry.name
                if rid in {"qdrant_local", "repos", "indexes"}:
                    continue
                if rid not in repos_by_id:
                    status = self.get_status(rid)
                    if status is not None:
                        repos_by_id[rid] = status
        return sorted(repos_by_id.values(), key=lambda r: r.repo_id)

    def delete_repository(self, repo_id: str) -> bool:
        """Delete a repository workspace, its Qdrant index, graph handles, and files on disk."""
        existed = repo_id in self._statuses or repo_dir(repo_id).exists()
        if not existed:
            return False
        self._statuses.pop(repo_id, None)
        self._tasks.pop(repo_id, None)
        self._threads.pop(repo_id, None)
        release_graph_builder(repo_id)
        try:
            hybrid_indexer.clear_repo(repo_id)
        except Exception:
            pass
        target = repo_dir(repo_id)
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        return True


ingestion_manager = IngestionManager()
