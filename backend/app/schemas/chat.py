from pydantic import BaseModel, Field


class Citation(BaseModel):
    file_path: str
    start_line: int | None = None
    end_line: int | None = None
    modality: str = "code"
    snippet: str = ""
    page_or_asset: str | None = None


class ToolTrace(BaseModel):
    tool_name: str
    input_summary: str
    output_summary: str


class RelatedLink(BaseModel):
    label: str
    file_path: str
    kind: str = "file"


class ChatRequest(BaseModel):
    repo_id: str
    question: str = Field(min_length=1, max_length=4000)
    session_id: str | None = None
    top_k: int = Field(default=8, ge=1, le=30)
    uploaded_log: str | None = None
    uploaded_image_b64: str | None = None
    active_file: str | None = None
    context_paths: list[str] = Field(default_factory=list)


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    tool_trace: list[ToolTrace] = Field(default_factory=list)
    insufficient_evidence: bool = False
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    mermaid_diagram: str | None = None
    related_links: list[RelatedLink] = Field(default_factory=list)
    visual_artifacts: list[Citation] = Field(default_factory=list)