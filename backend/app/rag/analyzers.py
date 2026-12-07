"""Specialized analysis modes and safe unit-test generation (strictly inside app/rag/)."""

import re

from app.rag.agent import rag_orchestrator
from app.rag.tools import static_security_scan
from app.schemas.analysis import AnalysisType, AnalyzeRequest, AnalyzeResponse, Finding
from app.schemas.chat import Citation, ToolTrace
from app.schemas.tests_gen import GenerateTestsRequest, GenerateTestsResponse

ANALYSIS_MODE_PROMPTS: dict[AnalysisType, str] = {
    AnalysisType.architecture_consistency: (
        "Mode: Architecture Consistency Check. "
        "1. Search for architecture/workflow/ERD images using `hybrid_search` with modality='image' and `list_repo_structure`. "
        "2. Inspect relevant diagram(s) directly with `inspect_visual_artifact`. "
        "3. Cross-check every component/service shown in the diagram against actual source code using `hybrid_search`, "
        "`get_dependency_graph`, and `read_file_lines`. "
        "4. Explicitly list what matches and any discrepancies or undocumented components."
    ),
    AnalysisType.log_rca: (
        "Mode: Log & Test Failure Root-Cause Analysis. "
        "1. Extract file paths, function/class names, and error messages from the attached log snippet. "
        "2. Locate and read the exact failing code with `hybrid_search` and `read_file_lines`. "
        "3. Check callers/dependencies with `get_dependency_graph` to explain why the failure happens and how to fix it."
    ),
    AnalysisType.security: (
        "Mode: Static Security Audit (NEVER execute code). "
        "1. Run `static_security_scan` on the target path. "
        "2. Read authentication, input validation, database query, and secret-handling code using `read_file_lines`. "
        "3. Report concrete security findings with severity (high/medium/low), exact file paths, and line numbers."
    ),
    AnalysisType.impact_analysis: (
        "Mode: Change Impact Analysis. "
        "1. Call `get_dependency_graph` (direction='both', depth=2) for the target file or symbol. "
        "2. Read key upstream callers and downstream callees using `read_file_lines`. "
        "3. Identify all modules, APIs, and tests that could break if the target changes."
    ),
    AnalysisType.flow_explanation: (
        "Mode: End-to-End Flow Trace. "
        "1. Locate the entry point for the target feature using `hybrid_search` or `list_repo_structure`. "
        "2. Follow the call chain step-by-step using `get_dependency_graph` and `read_file_lines`. "
        "3. Explain the data and control flow in chronological order with exact file and line citations."
    ),
}

TEST_GEN_MODE_PROMPT = (
    "Mode: Safe Unit Test Generation (NEVER execute repository code). "
    "1. Read the target file and symbol using `read_file_lines`. "
    "2. Inspect its dependencies via `get_dependency_graph`. "
    "3. Search for existing tests using `hybrid_search` with modality='test' to match the repo's testing conventions. "
    "4. Output a brief explanation of edge cases covered followed by a single fenced code block containing the complete unit tests."
)

CODE_BLOCK_RE = re.compile(r"```(?:python|py|javascript|typescript|ts|js)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)


def _extract_code_and_explanation(text: str, fallback_code: str) -> tuple[str, str]:
    """Split an LLM response into (explanation, test_code)."""
    match = CODE_BLOCK_RE.search(text)
    if not match:
        return text.strip(), fallback_code

    code = match.group(1).strip()
    explanation = (text[: match.start()] + text[match.end() :]).strip()
    if not explanation:
        explanation = "Generated unit tests based on the target implementation and its dependencies."
    return explanation, code


def run_analysis(request: AnalyzeRequest) -> AnalyzeResponse:
    """Run targeted engineering investigation using the LangGraph orchestrator."""
    context_parts: list[str] = []
    if request.context:
        context_parts.append(f"Additional Context:\n{request.context}")
    if request.log_snippet:
        context_parts.append(f"Log Snippet:\n{request.log_snippet}")
    uploaded_context = "\n\n".join(context_parts)

    question = (
        f"Perform a '{request.analysis_type.value}' analysis on target '{request.target}'. "
        + (f"Specific question: {request.context} " if request.context else "")
        + "Provide grounded findings with exact file paths and line numbers."
    )

    chat_res = rag_orchestrator.run_agent(
        repo_id=request.repo_id,
        question=question,
        mode=request.analysis_type.value,
        mode_instructions=ANALYSIS_MODE_PROMPTS[request.analysis_type],
        uploaded_context=uploaded_context,
        context_paths=[request.target] if request.target and request.target != "." else [],
    )

    findings: list[Finding] = []
    traces: list[ToolTrace] = list(chat_res.tool_trace)
    all_citations: list[Citation] = list(chat_res.citations)

    # For security mode, also include deterministic static scan findings directly
    if request.analysis_type == AnalysisType.security:
        scan_result = static_security_scan(repo_id=request.repo_id, target_path=request.target)
        raw_findings = scan_result.get("findings", [])
        traces.append(
            ToolTrace(
                tool_name="static_security_scan",
                input_summary=f"target={request.target}",
                output_summary=f"Found {len(raw_findings)} static security match(es)",
            )
        )
        for item in raw_findings:
            cite = Citation(
                file_path=item["file_path"],
                start_line=item["line"],
                end_line=item["line"],
                modality="code",
                snippet=item["snippet"],
            )
            all_citations.append(cite)
            findings.append(
                Finding(
                    title=f"Static check: {item['rule']}",
                    severity=item["severity"],
                    description=f"Matched security rule '{item['rule']}' at {item['file_path']}:{item['line']}.",
                    citations=[cite],
                )
            )

    # Always include the agent's primary synthesis as a finding if no granular findings were added
    if not findings:
        severity = "warning" if chat_res.insufficient_evidence else "info"
        findings.append(
            Finding(
                title=f"{request.analysis_type.value.replace('_', ' ').title()} Result",
                severity=severity,
                description=chat_res.answer,
                citations=chat_res.citations,
            )
        )

    verified_citations = rag_orchestrator._verify_citations(request.repo_id, all_citations)

    return AnalyzeResponse(
        analysis_type=request.analysis_type,
        summary=chat_res.answer,
        findings=findings,
        citations=verified_citations,
        tool_trace=traces,
    )


def generate_unit_tests(request: GenerateTestsRequest) -> GenerateTestsResponse:
    """Generate suggested unit tests for human review (never executed automatically)."""
    symbol = request.symbol_name or "target_function"

    # Read target file directly so even without an LLM key we ground the response in real code
    file_preview = rag_orchestrator.retriever.read_file_lines(
        repo_id=request.repo_id,
        file_path=request.target_path,
        start_line=1,
        end_line=120,
    )
    uploaded_context = ""
    if file_preview.get("content"):
        uploaded_context = f"Target file ({request.target_path}):\n{file_preview['content']}"

    question = (
        f"Generate {request.framework} unit tests for file '{request.target_path}'"
        + (f" focusing on symbol '{request.symbol_name}'." if request.symbol_name else ".")
        + " Return clear edge-case coverage and a single fenced code block. Do not execute code."
    )

    chat_res = rag_orchestrator.run_agent(
        repo_id=request.repo_id,
        question=question,
        mode="generate_tests",
        mode_instructions=TEST_GEN_MODE_PROMPT,
        uploaded_context=uploaded_context,
    )

    fallback_code = (
        f"# Suggested {request.framework} test template for {request.target_path}::{symbol}\n"
        f"# Review and adapt assertions before running locally.\n\n"
        f"def test_{re.sub(r'[^A-Za-z0-9_]', '_', symbol)}_basic():\n"
        f"    # TODO: Import {symbol} from {request.target_path} and assert expected behavior.\n"
        f"    assert True\n"
    )

    explanation, test_code = _extract_code_and_explanation(chat_res.answer, fallback_code)

    citations = list(chat_res.citations)
    if file_preview.get("content") and not citations:
        citations.append(
            Citation(
                file_path=request.target_path,
                start_line=file_preview.get("start_line", 1),
                end_line=file_preview.get("end_line", 1),
                modality="code",
                snippet=file_preview["content"][:300],
            )
        )

    verified_citations = rag_orchestrator._verify_citations(request.repo_id, citations)

    return GenerateTestsResponse(
        target_path=request.target_path,
        symbol_name=request.symbol_name,
        framework=request.framework,
        explanation=explanation,
        test_code=test_code,
        citations=verified_citations,
    )