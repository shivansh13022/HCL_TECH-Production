from enum import Enum
from typing import Any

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
    total_files: int = 0
    progress_percent: int = 0
    current_stage: str = ""
    chunk_count: int = 0
    unsupported_files: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    artefact_counts: dict[str, int] = Field(default_factory=dict)
    enrichment_status: str = "idle"
    enrichment_remaining: int = 0


class RepoListResponse(BaseModel):
    repos: list[RepoStatusResponse] = Field(default_factory=list)


class RepoFileEntry(BaseModel):
    path: str
    category: str
    size_bytes: int = 0


class RepoFilesResponse(BaseModel):
    repo_id: str
    total: int
    files: list[RepoFileEntry] = Field(default_factory=list)


class RepoFileContentResponse(BaseModel):
    path: str
    content: str
    total_lines: int
    truncated: bool = False
    language: str = "text"


class RepoGraphResponse(BaseModel):
    repo_id: str
    nodes: list[dict[str, Any]] = Field(default_factory=list)
    edges: list[dict[str, Any]] = Field(default_factory=list)
