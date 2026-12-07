import base64

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.auth.dependencies import get_current_user
from app.auth.store import UserRecord
from app.rag.agent import rag_orchestrator
from app.schemas.chat import ChatRequest, ChatResponse

router = APIRouter(prefix="/api", tags=["chat"])

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_LOG_BYTES = 2 * 1024 * 1024     # 2 MB


@router.post("/chat", response_model=ChatResponse)
def chat_with_repo(
    payload: ChatRequest,
    _: tuple[UserRecord, str] = Depends(get_current_user),
) -> ChatResponse:
    return rag_orchestrator.answer_question(
        payload,
        uploaded_image_b64=payload.uploaded_image_b64,
        uploaded_log=payload.uploaded_log,
    )


@router.post("/chat/upload", response_model=ChatResponse)
async def chat_with_repo_upload(
    repo_id: str = Form(...),
    question: str = Form(..., min_length=1, max_length=4000),
    top_k: int = Form(8, ge=1, le=30),
    uploaded_log: str | None = Form(None),
    active_file: str | None = Form(None),
    context_paths: str | None = Form(None),
    image: UploadFile | None = File(None),
    log_file: UploadFile | None = File(None),
    _: tuple[UserRecord, str] = Depends(get_current_user),
) -> ChatResponse:
    """Multipart chat endpoint supporting optional screenshot and error-log file uploads."""
    image_b64: str | None = None
    if image is not None:
        img_bytes = await image.read()
        if len(img_bytes) > MAX_IMAGE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded image exceeds 10 MB limit.",
            )
        if img_bytes:
            image_b64 = base64.b64encode(img_bytes).decode("utf-8")

    log_parts: list[str] = []
    if uploaded_log and uploaded_log.strip():
        log_parts.append(uploaded_log.strip())
    if log_file is not None:
        log_bytes = await log_file.read()
        if len(log_bytes) > MAX_LOG_BYTES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded log file exceeds 2 MB limit.",
            )
        if log_bytes:
            log_parts.append(log_bytes.decode("utf-8", errors="ignore"))

    parsed_paths = [p.strip() for p in (context_paths or "").split(",") if p.strip()]
    combined_log = "\n\n".join(log_parts) if log_parts else None
    request_obj = ChatRequest(
        repo_id=repo_id,
        question=question,
        top_k=top_k,
        uploaded_log=combined_log,
        uploaded_image_b64=image_b64,
        active_file=active_file.strip() if active_file and active_file.strip() else None,
        context_paths=parsed_paths,
    )
    return rag_orchestrator.answer_question(
        request_obj,
        uploaded_image_b64=image_b64,
        uploaded_log=combined_log,
    )