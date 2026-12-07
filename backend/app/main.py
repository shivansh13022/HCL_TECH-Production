from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import analyze, auth, chat, generate_tests, health, repository
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title="CodeSense API",
    description="Multimodal Agentic RAG AI Software Engineering Assistant",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(repository.router)
app.include_router(chat.router)
app.include_router(analyze.router)
app.include_router(generate_tests.router)
