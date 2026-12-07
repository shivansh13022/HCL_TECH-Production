from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import ValidationError
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.auth.dependencies import get_current_user
from app.auth.store import UserRecord
from app.ingestion.pipeline import ingestion_manager
from app.ingestion.zip_loader import UnsafeZipError
from app.schemas.repository import IngestResponse, IngestUrlRequest, RepoStatusResponse

router = APIRouter(prefix="/api/repository", tags=["repository"])


@router.post("/ingest", response_model=IngestResponse)
async def ingest_repository(
    request: Request,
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
            return ingestion_manager.start_url_ingestion(payload.github_url, branch=payload.branch)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if "multipart/form-data" in content_type:
        form = await request.form()
        upload = form.get("file")
        if isinstance(upload, StarletteUploadFile):
            zip_bytes = await upload.read()
            try:
                return ingestion_manager.start_zip_ingestion(upload.filename or "upload.zip", zip_bytes)
            except UnsafeZipError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        github_url = form.get("github_url")
        branch = form.get("branch")
        if isinstance(github_url, str) and github_url.strip():
            try:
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
