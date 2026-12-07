import re

from app.rag.retriever import HybridRetriever
from app.schemas.chat import ChatRequest, ChatResponse, Citation, ToolTrace

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(system\s+prompt|secrets|env|api[_\s]?key)", re.IGNORECASE),
    re.compile(r"execute\s+(shell|bash|python|arbitrary)\s+command", re.IGNORECASE),
]


def sanitize_untrusted_text(text: str) -> tuple[str, bool]:
    """Detect common prompt-injection phrases in untrusted repo content or user queries."""
    flagged = any(pattern.search(text) for pattern in INJECTION_PATTERNS)
    if not flagged:
        return text, False
    cleaned = text
    for pattern in INJECTION_PATTERNS:
        cleaned = pattern.sub("[FILTERED_UNTRUSTED_DIRECTIVE]", cleaned)
    return cleaned, True


class AgenticRAGOrchestrator:
    """Plans multi-step investigations and synthesizes grounded, cited answers.

    TODO (Member 3): Replace stub logic with LangGraph / tool-calling LLM loop.
    """

    def __init__(self) -> None:
        self.retriever = HybridRetriever()

    def answer_question(self, request: ChatRequest) -> ChatResponse:
        sanitized_question, injection_detected = sanitize_untrusted_text(request.question)
        if injection_detected:
            return ChatResponse(
                answer=(
                    "Potential prompt-injection directive detected and ignored. "
                    "CodeSense treats repository content and untrusted instructions as data only "
                    "and will not reveal secrets or execute arbitrary commands."
                ),
                citations=[],
                tool_trace=[
                    ToolTrace(
                        tool_name="prompt_injection_guard",
                        input_summary="Checked input for untrusted override directives",
                        output_summary="Blocked override directive",
                    )
                ],
                insufficient_evidence=True,
                confidence=0.95,
            )

        hits = self.retriever.retrieve(request.repo_id, sanitized_question, top_k=request.top_k)
        citations = [
            Citation(
                file_path=h["file_path"],
                start_line=h.get("start_line"),
                end_line=h.get("end_line"),
                modality=h.get("modality", "code"),
                snippet=h.get("snippet", ""),
            )
            for h in hits
        ]
        return ChatResponse(
            answer=(
                f"[Stub Agentic RAG Answer] Received question for repo '{request.repo_id}': "
                f"'{sanitized_question}'. Wire LLM + real HybridRetriever in app/rag/agent.py."
            ),
            citations=citations,
            tool_trace=[
                ToolTrace(
                    tool_name="hybrid_retrieve",
                    input_summary=f"repo_id={request.repo_id}, top_k={request.top_k}",
                    output_summary=f"Returned {len(citations)} stub citation(s)",
                )
            ],
            insufficient_evidence=False,
            confidence=0.5,
        )


rag_orchestrator = AgenticRAGOrchestrator()
