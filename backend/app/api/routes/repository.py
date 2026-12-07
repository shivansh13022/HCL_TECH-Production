import json
import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import ValidationError
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.auth.dependencies import get_current_user
from app.auth.store import UserRecord
from app.core.config import graph_path, raw_dir, repo_dir
from app.ingestion.file_router import classify_file, is_ignored_path
from app.ingestion.pipeline import _ARTIFACT_FILES, ingestion_manager
from app.ingestion.zip_loader import UnsafeZipError
from app.rag.retriever import HybridRetriever
from app.schemas.repository import (
    IngestResponse,
    IngestUrlRequest,
    RepoFileContentResponse,
    RepoFileEntry,
    RepoFilesResponse,
    RepoGraphResponse,
    RepoStatusResponse,
)

router = APIRouter(prefix="/api/repository", tags=["repository"])

_MAX_FILE_PREVIEW_BYTES = 200 * 1024
_MAX_FILE_PREVIEW_LINES = 1500


@router.post("/ingest", response_model=IngestResponse)
async def ingest_repository(
    request: Request,
    async_mode: bool = Query(default=False),
    _: tuple[UserRecord, str] = Depends(get_current_user),
) -> IngestResponse:
    """Ingest a public GitHub repository URL (JSON) or a repository ZIP archive (multipart)."""
    content_type = request.headers.get("content-type", "")

    if "application/json" in content_type:
        body = await request.json()
        try:
            payload = IngestUrlRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.errors()) from exc
        try:
            if async_mode:
                return ingestion_manager.start_url_ingestion_async(payload.github_url, branch=payload.branch)
            return ingestion_manager.start_url_ingestion(payload.github_url, branch=payload.branch)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if "multipart/form-data" in content_type:
        form = await request.form()
        upload = form.get("file")
        if isinstance(upload, StarletteUploadFile):
            zip_bytes = await upload.read()
            try:
                if async_mode:
                    return ingestion_manager.start_zip_ingestion_async(upload.filename or "upload.zip", zip_bytes)
                return ingestion_manager.start_zip_ingestion(upload.filename or "upload.zip", zip_bytes)
            except UnsafeZipError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        github_url = form.get("github_url")
        branch = form.get("branch")
        if isinstance(github_url, str) and github_url.strip():
            try:
                if async_mode:
                    return ingestion_manager.start_url_ingestion_async(
                        github_url, branch=branch if isinstance(branch, str) else None
                    )
                return ingestion_manager.start_url_ingestion(
                    github_url, branch=branch if isinstance(branch, str) else None
                )
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Provide either JSON {'github_url': '...'} or multipart form-data with a ZIP 'file'.",
    )


@router.get("/{repo_id}/status", response_model=RepoStatusResponse)
def get_repository_status(
    repo_id: str,
    _: tuple[UserRecord, str] = Depends(get_current_user),
) -> RepoStatusResponse:
    status_obj = ingestion_manager.get_status(repo_id)
    if status_obj is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repo_id}' not found",
        )
    return status_obj


@router.get("/{repo_id}/files", response_model=RepoFilesResponse)
def list_repository_files(
    repo_id: str,
    _: tuple[UserRecord, str] = Depends(get_current_user),
) -> RepoFilesResponse:
    """List all repository source/document/image files (excluding internal index artifacts)."""
    raw = raw_dir(repo_id)
    root = raw if raw.exists() else repo_dir(repo_id)
    if not root.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repo_id}' not found",
        )

    entries: list[RepoFileEntry] = []
    for walk_root, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not is_ignored_path(Path(d)))
        for filename in sorted(files):
            if filename in _ARTIFACT_FILES:
                continue
            full_path = Path(walk_root) / filename
            rel = full_path.relative_to(root)
            if is_ignored_path(rel):
                continue
            category = classify_file(rel) or "other"
            try:
                size_bytes = full_path.stat().st_size
            except OSError:
                size_bytes = 0
            entries.append(
                RepoFileEntry(
                    path=rel.as_posix(),
                    category=category,
                    size_bytes=size_bytes,
                )
            )
            if len(entries) >= 2000:
                return RepoFilesResponse(repo_id=repo_id, total=len(entries), files=entries)

    return RepoFilesResponse(repo_id=repo_id, total=len(entries), files=entries)


@router.get("/{repo_id}/file", response_model=RepoFileContentResponse)
def get_repository_file(
    repo_id: str,
    path: str = Query(..., min_length=1),
    _: tuple[UserRecord, str] = Depends(get_current_user),
) -> RepoFileContentResponse:
    """Safely read a single repository file for the code viewer modal."""
    retriever = HybridRetriever()
    safe_path = retriever.resolve_safe_path(repo_id, path)
    if safe_path is None or not safe_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File '{path}' not found in repository '{repo_id}'",
        )
    if safe_path.name in _ARTIFACT_FILES:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File '{path}' is not part of repository source",
        )

    try:
        raw_bytes = safe_path.read_bytes()
    except OSError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot read file: {exc}") from exc

    if b"\x00" in raw_bytes[:4096]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Binary file preview is not supported in text mode.",
        )

    truncated = len(raw_bytes) > _MAX_FILE_PREVIEW_BYTES
    text = raw_bytes[:_MAX_FILE_PREVIEW_BYTES].decode("utf-8", errors="replace")
    lines = text.splitlines()
    total_lines = len(lines)
    if total_lines > _MAX_FILE_PREVIEW_LINES:
        lines = lines[:_MAX_FILE_PREVIEW_LINES]
        text = "\n".join(lines)
        truncated = True

    ext = safe_path.suffix.lstrip(".").lower() or "text"
    return RepoFileContentResponse(
        path=path,
        content=text,
        total_lines=total_lines,
        truncated=truncated,
        language=ext,
    )


@router.get("/{repo_id}/graph", response_model=RepoGraphResponse)
def get_repository_graph(
    repo_id: str,
    _: tuple[UserRecord, str] = Depends(get_current_user),
) -> RepoGraphResponse:
    """Return the parsed dependency graph nodes and edges for visualization."""
    gpath = graph_path(repo_id)
    if not gpath.exists():
        return RepoGraphResponse(repo_id=repo_id, nodes=[], edges=[])

    try:
        data = json.loads(gpath.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return RepoGraphResponse(repo_id=repo_id, nodes=[], edges=[])

    nodes = data.get("nodes", []) if isinstance(data, dict) else []
    edges = data.get("links") or data.get("edges") or []
    return RepoGraphResponse(
        repo_id=repo_id,
        nodes=nodes if isinstance(nodes, list) else [],
        edges=edges if isinstance(edges, list) else [],
    )
