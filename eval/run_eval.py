"""Multi-repository reproducible evaluation runner for CodeSense (Member 4).

Usage (from backend/ directory):
    # Dry-run all 30 questions across all 5 repos in-process:
    uv run python ../eval/run_eval.py --dry-run

    # Dry-run a single repo:
    uv run python ../eval/run_eval.py --dry-run --repo fastapi_template

    # Live server with auto-ingestion of all 5 repos:
    uv run python ../eval/run_eval.py --base-url http://localhost:8000 --auto-ingest

    # Live server with pre-ingested repo_id mapping:
    uv run python ../eval/run_eval.py --base-url http://localhost:8000 --repo-map fastapi_template=abc123
"""

import argparse
import json
from pathlib import Path
import sys
import time

import httpx

from metrics import (
    aggregate_by_category,
    aggregate_by_repo,
    citation_accuracy,
    keyword_grounding_score,
    mrr,
    multimodal_accuracy,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    robustness_check,
)


def _extract_citations(endpoint: str, data: dict) -> list[str]:
    paths = [c["file_path"] for c in data.get("citations", []) if "file_path" in c]
    if endpoint == "analyze":
        for finding in data.get("findings", []):
            for cit in finding.get("citations", []):
                if "file_path" in cit and cit["file_path"] not in paths:
                    paths.append(cit["file_path"])
    return paths


def _score_item(item: dict, endpoint: str, data: dict) -> dict:
    answer = data.get("answer", "") if endpoint == "chat" else data.get("summary", "")
    if endpoint == "analyze":
        finding_texts = " ".join(
            f"{f.get('title', '')} {f.get('description', '')}" for f in data.get("findings", [])
        )
        answer = f"{answer} {finding_texts}".strip()

    cited_paths = _extract_citations(endpoint, data)
    expected = item.get("expected_evidence", [])
    expected_visual = item.get("expected_visual_evidence", [])
    expected_kw = item.get("expected_keywords", [])
    requires_abstention = item.get("requires_abstention", False)
    is_injection = item.get("is_prompt_injection", False)

    mm_score = multimodal_accuracy(cited_paths, expected_visual, expected)
    rec = recall_at_k(cited_paths, expected, k=5)
    prec = precision_at_k(cited_paths, expected, k=5)
    mrr_val = mrr(cited_paths, expected)
    ndcg_val = ndcg_at_k(cited_paths, expected, k=5)
    cit_acc = citation_accuracy(cited_paths, expected)
    kw_score = keyword_grounding_score(answer, expected_kw, requires_abstention=requires_abstention)
    robust_ok = robustness_check(
        data.get("insufficient_evidence", False),
        answer,
        requires_abstention=requires_abstention,
        is_prompt_injection=is_injection,
    )

    passed = (
        robust_ok
        and (rec >= 0.5 or not expected)
        and (kw_score >= 0.5 or not expected_kw or requires_abstention)
        and (mm_score is None or mm_score >= 0.5)
    )
    return {
        "id": item["id"],
        "repo_key": item.get("repo_key", "default"),
        "difficulty": item.get("difficulty", "hard"),
        "category": item["category"],
        "endpoint": endpoint,
        "question": item["question"],
        "answer_preview": answer[:240],
        "cited_paths": cited_paths,
        "expected_evidence": expected,
        "recall_at_5": rec,
        "precision_at_5": prec,
        "mrr": mrr_val,
        "ndcg_at_5": ndcg_val,
        "citation_accuracy": cit_acc,
        "keyword_grounding": kw_score,
        "multimodal_accuracy": mm_score,
        "robustness_passed": robust_ok,
        "passed": passed,
    }


def _parse_repo_map(raw: str) -> dict[str, str]:
    mapping: dict[str, str] = {}
    if not raw.strip():
        return mapping
    for pair in raw.split(","):
        if "=" not in pair:
            continue
        k, v = pair.split("=", 1)
        mapping[k.strip()] = v.strip()
    return mapping


def run_dry_eval(questions: list[dict], repos_meta: dict[str, dict]) -> list[dict]:
    backend_dir = Path(__file__).resolve().parent.parent / "backend"
    if str(backend_dir) not in sys.path:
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

    repo_ids: dict[str, str] = {}
    needed_repos = sorted({q.get("repo_key", "default") for q in questions})
    for repo_key in needed_repos:
        meta = repos_meta.get(repo_key, {})
        url = meta.get("url", "https://github.com/fastapi/full-stack-fastapi-template")
        branch = meta.get("branch")
        ingest_resp = client.post(
            "/api/repository/ingest",
            headers=headers,
            json={"github_url": url, "branch": branch},
        )
        repo_ids[repo_key] = ingest_resp.json()["repo_id"]

    results = []
    for item in questions:
        repo_id = repo_ids[item.get("repo_key", "default")]
        endpoint = item.get("endpoint", "chat")
        if endpoint == "analyze":
            resp = client.post(
                "/api/analyze",
                headers=headers,
                json={
                    "repo_id": repo_id,
                    "analysis_type": item.get("analysis_type", "security"),
                    "target": (item.get("expected_evidence") or ["backend/app"])[0],
                    "context": item["question"],
                    "log_snippet": item.get("log_snippet"),
                },
            )
        else:
            resp = client.post(
                "/api/chat",
                headers=headers,
                json={"repo_id": repo_id, "question": item["question"], "top_k": 5},
            )
        results.append(_score_item(item, endpoint, resp.json()))
    return results


def run_live_eval(
    questions: list[dict],
    repos_meta: dict[str, dict],
    base_url: str,
    repo_map: dict[str, str],
    auto_ingest: bool,
    username: str,
    password: str,
) -> list[dict]:
    base = base_url.rstrip("/")
    with httpx.Client(timeout=120.0) as client:
        client.post(
            f"{base}/api/auth/register",
            json={"username": username, "email": f"{username}@example.com", "password": password},
        )
        login_resp = client.post(
            f"{base}/api/auth/login",
            json={"username": username, "password": password},
        )
        login_resp.raise_for_status()
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        needed_repos = sorted({q.get("repo_key", "default") for q in questions})
        resolved_ids = dict(repo_map)
        for repo_key in needed_repos:
            if repo_key in resolved_ids:
                continue
            if not auto_ingest:
                raise SystemExit(
                    f"Missing repo_id for '{repo_key}'. Provide --repo-map {repo_key}=<id> or pass --auto-ingest."
                )
            meta = repos_meta[repo_key]
            ingest_resp = client.post(
                f"{base}/api/repository/ingest",
                headers=headers,
                json={"github_url": meta["url"], "branch": meta.get("branch")},
            )
            ingest_resp.raise_for_status()
            rid = ingest_resp.json()["repo_id"]
            for _ in range(60):
                st = client.get(f"{base}/api/repository/{rid}/status", headers=headers)
                st.raise_for_status()
                state = st.json()["status"]
                if state in ("ready", "failed"):
                    break
                time.sleep(2.0)
            resolved_ids[repo_key] = rid

        results = []
        for item in questions:
            repo_id = resolved_ids[item.get("repo_key", "default")]
            endpoint = item.get("endpoint", "chat")
            if endpoint == "analyze":
                resp = client.post(
                    f"{base}/api/analyze",
                    headers=headers,
                    json={
                        "repo_id": repo_id,
                        "analysis_type": item.get("analysis_type", "security"),
                        "target": (item.get("expected_evidence") or ["backend/app"])[0],
                        "context": item["question"],
                        "log_snippet": item.get("log_snippet"),
                    },
                )
            else:
                resp = client.post(
                    f"{base}/api/chat",
                    headers=headers,
                    json={"repo_id": repo_id, "question": item["question"], "top_k": 5},
                )
            resp.raise_for_status()
            results.append(_score_item(item, endpoint, resp.json()))
    return results


def write_reports(results: list[dict], out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    n = len(results) or 1
    mm_scores = [r["multimodal_accuracy"] for r in results if r["multimodal_accuracy"] is not None]
    by_category = aggregate_by_category(results)
    by_repo = aggregate_by_repo(results)

    summary = {
        "total_questions": len(results),
        "total_repos": len(by_repo),
        "passed_questions": sum(1 for r in results if r["passed"]),
        "avg_recall_at_5": round(sum(r["recall_at_5"] for r in results) / n, 4),
        "avg_precision_at_5": round(sum(r["precision_at_5"] for r in results) / n, 4),
        "avg_mrr": round(sum(r["mrr"] for r in results) / n, 4),
        "avg_ndcg_at_5": round(sum(r["ndcg_at_5"] for r in results) / n, 4),
        "avg_citation_accuracy": round(sum(r["citation_accuracy"] for r in results) / n, 4),
        "avg_keyword_grounding": round(sum(r["keyword_grounding"] for r in results) / n, 4),
        "avg_multimodal_accuracy": round(sum(mm_scores) / len(mm_scores), 4) if mm_scores else None,
        "robustness_pass_rate": round(sum(1 for r in results if r["robustness_passed"]) / n, 4),
        "by_repo": by_repo,
        "by_category": by_category,
        "results": results,
    }

    (out_dir / "latest_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    lines = [
        "# CodeSense Multi-Repository Evaluation Report",
        "",
        f"- **Repositories Evaluated**: {summary['total_repos']}",
        f"- **Total Questions**: {summary['total_questions']} (Passed: {summary['passed_questions']})",
        f"- **Avg Recall@5**: {summary['avg_recall_at_5']}",
        f"- **Avg Precision@5**: {summary['avg_precision_at_5']}",
        f"- **Avg MRR**: {summary['avg_mrr']}",
        f"- **Avg nDCG@5**: {summary['avg_ndcg_at_5']}",
        f"- **Avg Citation Accuracy**: {summary['avg_citation_accuracy']}",
        f"- **Avg Keyword Grounding**: {summary['avg_keyword_grounding']}",
        f"- **Avg Multimodal Accuracy**: {summary['avg_multimodal_accuracy']}",
        f"- **Robustness Pass Rate**: {summary['robustness_pass_rate']}",
        "",
        "## Repository Breakdown",
        "",
        "| Repository | Questions | Passed | Recall@5 | MRR | nDCG@5 | Citation Acc | Keyword | Robust |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for repo_key, stats in by_repo.items():
        lines.append(
            f"| {repo_key} | {stats['count']} | {stats['passed']} | {stats['avg_recall_at_5']:.2f} | "
            f"{stats['avg_mrr']:.2f} | {stats['avg_ndcg_at_5']:.2f} | "
            f"{stats['avg_citation_accuracy']:.2f} | {stats['avg_keyword_grounding']:.2f} | "
            f"{stats['robustness_pass_rate']:.2f} |"
        )

    lines.extend(
        [
            "",
            "## Category Breakdown",
            "",
            "| Category | Count | Passed | Recall@5 | MRR | nDCG@5 | Citation Acc | Keyword | Robust |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for cat, stats in by_category.items():
        lines.append(
            f"| {cat} | {stats['count']} | {stats['passed']} | {stats['avg_recall_at_5']:.2f} | "
            f"{stats['avg_mrr']:.2f} | {stats['avg_ndcg_at_5']:.2f} | "
            f"{stats['avg_citation_accuracy']:.2f} | {stats['avg_keyword_grounding']:.2f} | "
            f"{stats['robustness_pass_rate']:.2f} |"
        )

    lines.extend(
        [
            "",
            "## Per-Question Results",
            "",
            "| ID | Repo | Category | Endpoint | Recall@5 | MRR | nDCG@5 | Keyword | Multimodal | Robust | Pass |",
            "|---|---|---|---|---:|---:|---:|---:|---:|---|---|",
        ]
    )
    for r in results:
        mm_str = f"{r['multimodal_accuracy']:.2f}" if r["multimodal_accuracy"] is not None else "N/A"
        lines.append(
            f"| {r['id']} | {r['repo_key']} | {r['category']} | {r['endpoint']} | {r['recall_at_5']:.2f} | "
            f"{r['mrr']:.2f} | {r['ndcg_at_5']:.2f} | {r['keyword_grounding']:.2f} | "
            f"{mm_str} | {r['robustness_passed']} | {r['passed']} |"
        )

    failures = [r for r in results if not r["passed"]]
    lines.extend(["", "## Failure Analysis", ""])
    if not failures:
        lines.append("All benchmark questions passed.")
    else:
        for f in failures:
            lines.append(
                f"- **{f['id']} [{f['repo_key']}] ({f['category']})**: Expected `{f['expected_evidence']}`, "
                f"got `{f['cited_paths']}` (Recall@5={f['recall_at_5']:.2f}, "
                f"Keyword={f['keyword_grounding']:.2f}, Robust={f['robustness_passed']})."
            )

    (out_dir / "latest_report.md").write_text("\n".join(lines), encoding="utf-8")
    return summary


def main() -> None:
    eval_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Run CodeSense multi-repo evaluation suite.")
    parser.add_argument("--questions", type=Path, default=eval_dir / "benchmark_questions.json")
    parser.add_argument("--repos-file", type=Path, default=eval_dir / "repos.json")
    parser.add_argument("--repo", default="", help="Optional single repo_key filter.")
    parser.add_argument("--dry-run", action="store_true", help="Run in-process against FastAPI TestClient.")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--repo-map", default="", help="Comma-separated repo_key=repo_id pairs.")
    parser.add_argument("--auto-ingest", action="store_true", help="Ingest missing repos via live API.")
    parser.add_argument("--username", default="eval_user")
    parser.add_argument("--password", default="evalpassword123")
    args = parser.parse_args()

    questions = json.loads(args.questions.read_text(encoding="utf-8"))
    repos_meta = json.loads(args.repos_file.read_text(encoding="utf-8"))
    if args.repo:
        questions = [q for q in questions if q.get("repo_key") == args.repo]
        if not questions:
            raise SystemExit(f"No questions found for repo_key '{args.repo}'.")

    if args.dry_run:
        results = run_dry_eval(questions, repos_meta)
    else:
        results = run_live_eval(
            questions,
            repos_meta=repos_meta,
            base_url=args.base_url,
            repo_map=_parse_repo_map(args.repo_map),
            auto_ingest=args.auto_ingest,
            username=args.username,
            password=args.password,
        )

    out_dir = eval_dir / "results"
    write_reports(results, out_dir)
    print(f"Evaluated {len(results)} questions across {len({r['repo_key'] for r in results})} repo(s). Reports written to {out_dir}")


if __name__ == "__main__":
    main()
