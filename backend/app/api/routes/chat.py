from fastapi import APIRouter, Depends

from app.auth.dependencies import get_current_user
from app.auth.store import UserRecord
from app.rag.agent import rag_orchestrator
from app.schemas.chat import ChatRequest, ChatResponse

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat_with_repo(
    payload: ChatRequest,
    _: tuple[UserRecord, str] = Depends(get_current_user),
) -> ChatResponse:
    return rag_orchestrator.answer_question(payload)
