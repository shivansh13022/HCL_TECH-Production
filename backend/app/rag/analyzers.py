from app.schemas.analysis import AnalyzeRequest, AnalyzeResponse, Finding
from app.schemas.chat import Citation, ToolTrace
from app.schemas.tests_gen import GenerateTestsRequest, GenerateTestsResponse


def run_analysis(request: AnalyzeRequest) -> AnalyzeResponse:
    """Run targeted engineering investigation (architecture, logs, security, impact, flow).

    TODO (Member 3): Dispatch by request.analysis_type to specialized agentic tools.
    """
    return AnalyzeResponse(
        analysis_type=request.analysis_type,
        summary=(
            f"[Stub {request.analysis_type.value}] Analyzed target '{request.target}' "
            f"in repo '{request.repo_id}'."
        ),
        findings=[
            Finding(
                title="Stub analysis finding",
                severity="info",
                description="Replace this stub in app/rag/analyzers.py with real tool-backed findings.",
                citations=[
                    Citation(
                        file_path=request.target,
                        start_line=1,
                        end_line=1,
                        modality="code",
                        snippet="[Stub evidence]",
                    )
                ],
            )
        ],
        citations=[],
        tool_trace=[
            ToolTrace(
                tool_name=f"analyzer_{request.analysis_type.value}",
                input_summary=request.target,
                output_summary="Returned 1 stub finding",
            )
        ],
    )


def generate_unit_tests(request: GenerateTestsRequest) -> GenerateTestsResponse:
    """Generate suggested unit tests for human review (never executed automatically).

    TODO (Member 3): Retrieve target symbol AST/source and generate framework-specific tests.
    """
    symbol = request.symbol_name or "target_function"
    test_code = (
        f"def test_{symbol}_placeholder():\n"
        f'    """Suggested test for {request.target_path}::{symbol} (review before running)."""\n'
        f"    assert True\n"
    )
    return GenerateTestsResponse(
        target_path=request.target_path,
        symbol_name=request.symbol_name,
        framework=request.framework,
        explanation=(
            f"[Stub Test Generator] Generated a {request.framework} test template for "
            f"{request.target_path} ({symbol})."
        ),
        test_code=test_code,
        citations=[
            Citation(
                file_path=request.target_path,
                start_line=1,
                end_line=1,
                modality="code",
                snippet=f"Target symbol: {symbol}",
            )
        ],
    )
