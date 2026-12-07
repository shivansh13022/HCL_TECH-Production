from pathlib import Path
import uuid

from app.core.config import get_settings
from app.ingestion.file_router import classify_file
from app.ingestion.git_loader import clone_github_repo
from app.ingestion.zip_loader import safe_extract_zip
from app.schemas.repository import IngestResponse, RepoStatusEnum, RepoStatusResponse


class IngestionManager:
    """Coordinates repository ingestion and tracks per-repository status.

    TODO (Member 2): Move parsing/indexing into background tasks and wire real parsers + indexer.
    """

    def __init__(self) -> None:
        self._statuses: dict[str, RepoStatusResponse] = {}

    def start_url_ingestion(self, github_url: str, branch: str | None = None) -> IngestResponse:
        repo_id = uuid.uuid4().hex[:12]
        settings = get_settings()
        dest_dir = Path(settings.repo_storage_path) / repo_id

        meta = clone_github_repo(github_url, dest_dir, branch=branch)
        self._statuses[repo_id] = RepoStatusResponse(
            repo_id=repo_id,
            source=meta["source"],
            branch_or_commit=meta["branch_or_commit"],
            status=RepoStatusEnum.ready,
            files_processed=0,
            files_skipped=0,
            unsupported_files=[],
            errors=[],
            artefact_counts={"code": 0, "docs": 0, "image": 0, "log": 0},
        )
        return IngestResponse(
            repo_id=repo_id,
            status=RepoStatusEnum.ready,
            message="Stub ingestion complete for GitHub URL. Replace with background parser.",
        )

    def start_zip_ingestion(self, filename: str, zip_bytes: bytes) -> IngestResponse:
        repo_id = uuid.uuid4().hex[:12]
        settings = get_settings()
        dest_dir = Path(settings.repo_storage_path) / repo_id

        resolved_dest = dest_dir.resolve()
        extracted = safe_extract_zip(zip_bytes, resolved_dest, max_bytes=settings.max_upload_bytes)
        counts: dict[str, int] = {}
        unsupported: list[str] = []
        processed = 0
        skipped = 0

        for path in extracted:
            rel_path = path.relative_to(resolved_dest)
            category = classify_file(rel_path)
            if category is None:
                skipped += 1
                unsupported.append(rel_path.as_posix())
            else:
                processed += 1
                counts[category] = counts.get(category, 0) + 1

        self._statuses[repo_id] = RepoStatusResponse(
            repo_id=repo_id,
            source=f"zip:{filename}",
            branch_or_commit="uploaded-archive",
            status=RepoStatusEnum.ready,
            files_processed=processed,
            files_skipped=skipped,
            unsupported_files=unsupported[:20],
            errors=[],
            artefact_counts=counts,
        )
        return IngestResponse(
            repo_id=repo_id,
            status=RepoStatusEnum.ready,
            message=f"Extracted {processed} supported files ({skipped} skipped).",
        )

    def get_status(self, repo_id: str) -> RepoStatusResponse | None:
        return self._statuses.get(repo_id)


ingestion_manager = IngestionManager()
