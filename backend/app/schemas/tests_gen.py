from pydantic import BaseModel, Field

from app.schemas.chat import Citation


class GenerateTestsRequest(BaseModel):
    repo_id: str
    target_path: str = Field(min_length=1, max_length=500)
    symbol_name: str | None = None
    framework: str = "pytest"


class GenerateTestsResponse(BaseModel):
    target_path: str
    symbol_name: str | None = None
    framework: str
    explanation: str
    test_code: str
    citations: list[Citation] = Field(default_factory=list)
    review_notice: str = (
        "Generated tests are provided for human review only and are never executed automatically."
    )
