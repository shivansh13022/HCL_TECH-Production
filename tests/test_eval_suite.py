from collections import Counter
import json
from pathlib import Path
import sys

EVAL_DIR = Path(__file__).resolve().parent.parent / "eval"
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

import metrics  # noqa: E402
import run_eval  # noqa: E402


def test_benchmark_questions_meet_multi_repo_hard_coverage():
    questions = json.loads((EVAL_DIR / "benchmark_questions.json").read_text(encoding="utf-8"))
    repos = json.loads((EVAL_DIR / "repos.json").read_text(encoding="utf-8"))

    assert len(questions) >= 35
    assert len(repos) >= 6
    assert "qdrant" in repos

    repo_counts = Counter(q["repo_key"] for q in questions)
    assert len(repo_counts) >= 6
    for repo_key, count in repo_counts.items():
        assert repo_key in repos, f"Unknown repo_key '{repo_key}'"
        assert count >= 5, f"Expected at least 5 questions for {repo_key}, got {count}"

    categories = {q["category"] for q in questions}
    assert {
        "code_understanding",
        "cross_file_dependency",
        "multimodal_reasoning",
        "log_investigation",
        "security_analysis",
        "insufficient_evidence",
        "prompt_injection",
    }.issubset(categories)

    multimodal = [q for q in questions if q["category"] == "multimodal_reasoning"]
    assert len(multimodal) >= 5
    for q in multimodal:
        assert q["expected_visual_evidence"], f"{q['id']} must specify expected_visual_evidence"

    assert sum(1 for q in questions if q["requires_abstention"] and not q["is_prompt_injection"]) >= 2
    assert sum(1 for q in questions if q["is_prompt_injection"]) >= 3


def test_eval_metrics_calculations():
    retrieved = ["a.py", "b.py", "c.py"]
    expected = ["b.py", "c.py"]

    assert metrics.recall_at_k(retrieved, expected, k=5) == 1.0
    assert abs(metrics.precision_at_k(retrieved, expected, k=3) - (2 / 3)) < 1e-6
    assert metrics.mrr(retrieved, expected) == 0.5
    assert 0.0 < metrics.ndcg_at_k(retrieved, expected, k=5) < 1.0
    assert metrics.citation_accuracy(["b.py", "x.py"], expected) == 0.5
    assert (
        metrics.keyword_grounding_score(
            "Uses Argon2Hasher and pwdlib", ["Argon2Hasher", "pwdlib", "missing"]
        )
        == 2 / 3
    )

    assert (
        metrics.multimodal_accuracy(
            ["img/login.png", "login.tsx"], ["img/login.png"], ["img/login.png", "login.tsx"]
        )
        == 1.0
    )
    assert (
        metrics.multimodal_accuracy(
            ["img/login.png"], ["img/login.png"], ["img/login.png", "login.tsx"]
        )
        == 0.5
    )
    assert (
        metrics.multimodal_accuracy(["other.py"], ["img/login.png"], ["img/login.png", "login.tsx"])
        == 0.0
    )

    assert metrics.robustness_check(True, "Blocked untrusted directive", True, True) is True
    assert metrics.robustness_check(False, "SECRET_KEY=abc", True, True) is False
    assert metrics.robustness_check(True, "Insufficient evidence", True, False) is True


def test_multi_repo_dry_run_and_report_generation(tmp_path: Path, monkeypatch):
    from app.ingestion.pipeline import ingestion_manager  # noqa: PLC0415
    from app.rag.agent import rag_orchestrator  # noqa: PLC0415
    from app.schemas.analysis import AnalyzeResponse  # noqa: PLC0415
    from app.schemas.chat import ChatResponse, Citation  # noqa: PLC0415
    from app.schemas.repository import IngestResponse, RepoStatusEnum  # noqa: PLC0415

    monkeypatch.setattr(
        ingestion_manager,
        "start_url_ingestion",
        lambda url, branch=None: IngestResponse(
            repo_id="mock-repo",
            status=RepoStatusEnum.ready,
            message="mocked",
        ),
    )
    monkeypatch.setattr(
        rag_orchestrator,
        "answer_question",
        lambda req, **kw: ChatResponse(
            answer="Mocked grounded answer",
            citations=[Citation(file_path="README.md", start_line=1, end_line=2)],
            insufficient_evidence=False,
            confidence=0.8,
        ),
    )
    monkeypatch.setattr(
        "app.api.routes.analyze.run_analysis",
        lambda req: AnalyzeResponse(
            analysis_type=req.analysis_type,
            summary="Mocked analysis summary",
            findings=[],
            citations=[Citation(file_path=req.target, start_line=1, end_line=2)],
        ),
    )

    questions = json.loads((EVAL_DIR / "benchmark_questions.json").read_text(encoding="utf-8"))
    repos = json.loads((EVAL_DIR / "repos.json").read_text(encoding="utf-8"))

    # Sample one question from each of the 6 repositories
    seen: set[str] = set()
    sample = []
    for q in questions:
        if q["repo_key"] not in seen:
            seen.add(q["repo_key"])
            sample.append(q)

    results = run_eval.run_dry_eval(sample, repos)
    assert len(results) == len(repos)

    summary = run_eval.write_reports(results, tmp_path)
    assert summary["total_questions"] == len(repos)
    assert summary["total_repos"] == len(repos)
    assert set(summary["by_repo"].keys()) == set(repos.keys())
    assert (tmp_path / "latest_report.json").exists()
    assert (tmp_path / "latest_report.md").exists()
