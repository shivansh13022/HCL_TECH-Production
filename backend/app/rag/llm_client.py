"""Centralized LLM & Vision client factory (strictly inside app/rag/)."""

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI

from app.core.config import get_settings

# Load .env from repo root AND backend/ so it works regardless of working directory
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_DIR.parent
load_dotenv(_REPO_ROOT / ".env", override=False)
load_dotenv(_BACKEND_DIR / ".env", override=False)


def _clean_model_name(model_name: str) -> str:
    """Strip LiteLLM-style provider prefixes like 'gemini/' or 'vertex_ai/'."""
    for prefix in ("gemini/", "vertex_ai/", "google/"):
        if model_name.startswith(prefix):
            return model_name[len(prefix):]
    return model_name


def get_llm(model_name: str | None = None, temperature: float = 0.0) -> BaseChatModel:
    """Return a LangChain chat model configured for Vertex AI Express, Gemini AI Studio, or OpenAI-compatible APIs."""
    settings = get_settings()
    api_key = (os.getenv("LLM_API_KEY") or settings.llm_api_key or "").strip()
    raw_model = (model_name or os.getenv("LLM_MODEL") or settings.llm_model or "").strip()
    model = _clean_model_name(raw_model)
    provider = (os.getenv("LLM_PROVIDER") or settings.llm_provider or "").lower()

    if not api_key:
        raise ValueError(
            f"LLM_API_KEY is empty. Checked {_REPO_ROOT / '.env'} and {_BACKEND_DIR / '.env'}."
        )

    # 1. Vertex AI Express Mode (keys starting with 'AQ.' or explicit vertex provider)
    if api_key.startswith("AQ.") or provider == "vertexai":
        return ChatGoogleGenerativeAI(
            model=model,
            api_key=api_key,
            vertexai=False,
            temperature=temperature,
        )

    # 2. Google AI Studio / Gemini Developer API (keys starting with 'AIza' or gemini provider)
    if api_key.startswith("AIza") or provider in ("gemini", "google"):
        return ChatGoogleGenerativeAI(
            model=model,
            api_key=api_key,
            temperature=temperature,
        )

    # 3. OpenAI / Groq / OpenRouter / any OpenAI-compatible endpoint
    kwargs: dict[str, Any] = {
        "model": model,
        "api_key": api_key,
        "temperature": temperature,
    }
    base_url = os.getenv("LLM_BASE_URL") or settings.llm_base_url
    if base_url:
        kwargs["base_url"] = base_url
    return ChatOpenAI(**kwargs)


def get_chat_llm(temperature: float = 0.0) -> BaseChatModel:
    """Primary reasoning LLM for LangGraph planning and synthesis."""
    model = os.getenv("LLM_MODEL") or get_settings().llm_model
    return get_llm(model_name=model, temperature=temperature)


def get_vision_llm(temperature: float = 0.0) -> BaseChatModel:
    """Vision-capable LLM for diagram/screenshot inspection."""
    model = os.getenv("VISION_MODEL") or get_settings().vision_model
    return get_llm(model_name=model, temperature=temperature)