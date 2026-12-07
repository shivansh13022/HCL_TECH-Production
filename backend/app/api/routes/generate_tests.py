from fastapi import APIRouter, Depends

from app.auth.dependencies import get_current_user
from app.auth.store import UserRecord
from app.rag.analyzers import generate_unit_tests
from app.schemas.tests_gen import GenerateTestsRequest, GenerateTestsResponse

router = APIRouter(prefix="/api", tags=["tests"])


@router.post("/generate-tests", response_model=GenerateTestsResponse)
def generate_tests_endpoint(
    payload: GenerateTestsRequest,
    _: tuple[UserRecord, str] = Depends(get_current_user),
) -> GenerateTestsResponse:
    return generate_unit_tests(payload)
