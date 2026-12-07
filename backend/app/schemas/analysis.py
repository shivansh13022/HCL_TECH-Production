from enum import Enum
from pydantic import BaseModel, Field

from app.schemas.chat import Citation, ToolTrace


class AnalysisType(str, Enum):
    architecture_consistency = "architecture_consistency"
    log_rca = "log_rca"
    security = "security"
    impact_analysis = "impact_analysis"
    flow_explanation = "flow_explanation"


class AnalyzeRequest(BaseModel):
    repo_id: str
    analysis_type: AnalysisType
    target: str = Field(min_length=1, max_length=500)
    context: str | None = None
    log_snippet: str | None = None


class Finding(BaseModel):
    title: str
    severity: str = "info"
    description: str
    citations: list[Citation] = Field(default_factory=list)


class AnalyzeResponse(BaseModel):
    analysis_type: AnalysisType
    summary: str
    findings: list[Finding] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    tool_trace: list[ToolTrace] = Field(default_factory=list)
