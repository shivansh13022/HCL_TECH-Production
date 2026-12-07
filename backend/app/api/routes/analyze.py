from fastapi import APIRouter, Depends

from app.auth.dependencies import get_current_user
from app.auth.store import UserRecord
from app.rag.analyzers import run_analysis
from app.schemas.analysis import AnalyzeRequest, AnalyzeResponse

router = APIRouter(prefix="/api", tags=["analyze"])


@router.post("/analyze", response_model=AnalyzeResponse)
def analyze_repo(
    payload: AnalyzeRequest,
    _: tuple[UserRecord, str] = Depends(get_current_user),
) -> AnalyzeResponse:
    return run_analysis(payload)
