from enum import Enum
from pydantic import BaseModel, Field


class RepoStatusEnum(str, Enum):
    queued = "queued"
    cloning = "cloning"
    parsing = "parsing"
    indexing = "indexing"
    ready = "ready"
    failed = "failed"


class IngestUrlRequest(BaseModel):
    github_url: str = Field(..., description="Public HTTPS GitHub repository URL")
    branch: str | None = Field(default=None, description="Optional branch or tag")


class IngestResponse(BaseModel):
    repo_id: str
    status: RepoStatusEnum
    message: str


class RepoStatusResponse(BaseModel):
    repo_id: str
    source: str
    branch_or_commit: str
    status: RepoStatusEnum
    files_processed: int = 0
    files_skipped: int = 0
    unsupported_files: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    artefact_counts: dict[str, int] = Field(default_factory=dict)
