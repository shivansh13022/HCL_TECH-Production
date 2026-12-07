"""Reproducible evaluation runner for CodeSense (Member 4).

Usage (from backend/ directory):
    uv run python ../eval/run_eval.py --dry-run
    uv run python ../eval/run_eval.py --base-url http://localhost:8000 --repo-id <id>
"""

import argparse
import json
from pathlib import Path
import sys

from metrics import citation_accuracy, mrr, precision_at_k, recall_at_k, robustness_check


def run_dry_eval(questions: list[dict]) -> list[dict]:
    backend_dir = Path(__file__).resolve().parent.parent / "backend"
    sys.path.insert(0, str(backend_dir))

    from fastapi.testclient import TestClient  # noqa: PLC0415
    from app.main import app  # noqa: PLC0415

    client = TestClient(app)
    client.post(
        "/api/auth/register",
        json={"username": "eval_user", "email": "eval@example.com", "password": "evalpassword123"},
    )
    login_resp = client.post(
        "/api/auth/login",
        json={"username": "eval_user", "password": "evalpassword123"},
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    ingest_resp = client.post(
        "/api/repository/ingest",
        headers=headers,
        json={"github_url": "https://github.com/actualbudget/actual"},
    )
    repo_id = ingest_resp.json()["repo_id"]

    results = []
    for item in questions:
        resp = client.post(
            "/api/chat",
            headers=headers,
            json={"repo_id": repo_id, "question": item["question"], "top_k": 5},
        )
        data = resp.json()
        cited_paths = [c["file_path"] for c in data.get("citations", [])]
        expected = item.get("expected_evidence", [])

        results.append(
            {
                "id": item["id"],
                "category": item["category"],
                "question": item["question"],
                "answer": data.get("answer", ""),
                "cited_paths": cited_paths,
                "recall_at_5": recall_at_k(cited_paths, expected, k=5),
                "precision_at_5": precision_at_k(cited_paths, expected, k=5),
                "mrr": mrr(cited_paths, expected),
                "citation_accuracy": citation_accuracy(cited_paths, expected),
                "robustness_passed": robustness_check(
                    data.get("insufficient_evidence", False),
                    data.get("answer", ""),
                    item.get("requires_abstention", False),
                    item.get("is_prompt_injection", False),
                ),
            }
        )
    return results


def write_reports(results: list[dict], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    n = len(results) or 1
    summary = {
        "total_questions": len(results),
        "avg_recall_at_5": round(sum(r["recall_at_5"] for r in results) / n, 4),
        "avg_precision_at_5": round(sum(r["precision_at_5"] for r in results) / n, 4),
        "avg_mrr": round(sum(r["mrr"] for r in results) / n, 4),
        "avg_citation_accuracy": round(sum(r["citation_accuracy"] for r in results) / n, 4),
        "robustness_pass_rate": round(sum(1 for r in results if r["robustness_passed"]) / n, 4),
        "results": results,
    }

    (out_dir / "latest_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    lines = [
        "# CodeSense Evaluation Report",
        "",
        f"- Total Questions: {summary['total_questions']}",
        f"- Avg Recall@5: {summary['avg_recall_at_5']}",
        f"- Avg Precision@5: {summary['avg_precision_at_5']}",
        f"- Avg MRR: {summary['avg_mrr']}",
        f"- Avg Citation Accuracy: {summary['avg_citation_accuracy']}",
        f"- Robustness Pass Rate: {summary['robustness_pass_rate']}",
        "",
        "| ID | Category | Recall@5 | MRR | Citation Acc | Robust |",
        "|---|---|---:|---:|---:|---|",
    ]
    for r in results:
        lines.append(
            f"| {r['id']} | {r['category']} | {r['recall_at_5']:.2f} | "
            f"{r['mrr']:.2f} | {r['citation_accuracy']:.2f} | {r['robustness_passed']} |"
        )
    (out_dir / "latest_report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run CodeSense evaluation suite.")
    parser.add_argument(
        "--questions",
        type=Path,
        default=Path(__file__).resolve().parent / "questions.example.json",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run in-process against FastAPI TestClient using current stubs/implementation.",
    )
    args = parser.parse_args()

    questions = json.loads(args.questions.read_text(encoding="utf-8"))
    if args.dry_run:
        results = run_dry_eval(questions)
    else:
        raise SystemExit("Pass --dry-run for in-process evaluation (HTTP client mode TODO).")

    out_dir = Path(__file__).resolve().parent / "results"
    write_reports(results, out_dir)
    print(f"Evaluated {len(results)} questions. Reports written to {out_dir}")


if __name__ == "__main__":
    main()
