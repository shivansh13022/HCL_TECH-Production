import io
import time
import zipfile
from pathlib import Path

from app.ingestion import pipeline as pipeline_module
from app.rag.retriever import HybridRetriever


def _make_sample_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("sample-repo/README.md", "# Sample Repo\n")
        zf.writestr("sample-repo/src/main.py", "import os\n\ndef hello():\n    return os.getcwd()\n")
    return buf.getvalue()


def test_ingest_url_and_status(client, auth_headers, monkeypatch):
    def fake_clone(url: str, dest_dir: Path, branch: str | None = None) -> dict[str, str]:
        dest_dir.mkdir(parents=True, exist_ok=True)
        (dest_dir / "README.md").write_text("# Fake Repo\n", encoding="utf-8")
        (dest_dir / "app.py").write_text("def greet():\n    return 'hi'\n", encoding="utf-8")
        return {
            "source": url,
            "branch_or_commit": f"{branch or 'main'}@abc1234",
            "local_path": str(dest_dir),
        }

    monkeypatch.setattr(pipeline_module, "clone_github_repo", fake_clone)

    ingest = client.post(
        "/api/repository/ingest",
        headers=auth_headers,
        json={"github_url": "https://github.com/actualbudget/actual"},
    )
    assert ingest.status_code == 200
    repo_id = ingest.json()["repo_id"]
    try:
        status_resp = client.get(f"/api/repository/{repo_id}/status", headers=auth_headers)
        assert status_resp.status_code == 200
        body = status_resp.json()
        assert body["repo_id"] == repo_id
        assert body["progress_percent"] == 100
        assert body["files_processed"] == 2
        assert body["total_files"] == 2
    finally:
        client.delete(f"/api/repository/{repo_id}", headers=auth_headers)


def test_ingest_zip_upload_and_repo_viewer_endpoints(client, auth_headers):
    zip_bytes = _make_sample_zip()
    ingest = client.post(
        "/api/repository/ingest",
        headers=auth_headers,
        files={"file": ("sample-repo.zip", zip_bytes, "application/zip")},
    )
    assert ingest.status_code == 200
    repo_id = ingest.json()["repo_id"]
    try:
        status_resp = client.get(f"/api/repository/{repo_id}/status", headers=auth_headers)
        assert status_resp.status_code == 200
        assert status_resp.json()["files_processed"] == 2
        assert status_resp.json()["progress_percent"] == 100

        # List files endpoint should exclude internal artifacts (manifest.json, graph.json)
        files_resp = client.get(f"/api/repository/{repo_id}/files", headers=auth_headers)
        assert files_resp.status_code == 200
        file_paths = [entry["path"] for entry in files_resp.json()["files"]]
        assert "sample-repo/README.md" in file_paths
        assert "sample-repo/src/main.py" in file_paths
        assert "manifest.json" not in file_paths
        assert "graph.json" not in file_paths

        # Single file content endpoint
        file_resp = client.get(
            f"/api/repository/{repo_id}/file",
            headers=auth_headers,
            params={"path": "sample-repo/src/main.py"},
        )
        assert file_resp.status_code == 200
        assert "def hello():" in file_resp.json()["content"]

        # Path traversal must be rejected
        traversal_resp = client.get(
            f"/api/repository/{repo_id}/file",
            headers=auth_headers,
            params={"path": "../../etc/passwd"},
        )
        assert traversal_resp.status_code == 404

        # Graph endpoint
        graph_resp = client.get(f"/api/repository/{repo_id}/graph", headers=auth_headers)
        assert graph_resp.status_code == 200
        assert graph_resp.json()["repo_id"] == repo_id
        assert len(graph_resp.json()["nodes"]) >= 1

        # HybridRetriever should find real chunks and exclude artifact files
        retriever = HybridRetriever()
        listed = retriever.list_repo_structure(repo_id)
        assert "sample-repo/src/main.py" in listed
        assert "manifest.json" not in listed
        hits = retriever.retrieve(repo_id, "hello", top_k=5)
        assert any(h["file_path"] == "sample-repo/src/main.py" for h in hits)
    finally:
        client.delete(f"/api/repository/{repo_id}", headers=auth_headers)


def test_async_zip_ingestion_progress(client, auth_headers):
    zip_bytes = _make_sample_zip()
    ingest = client.post(
        "/api/repository/ingest?async_mode=true",
        headers=auth_headers,
        files={"file": ("async-repo.zip", zip_bytes, "application/zip")},
    )
    assert ingest.status_code == 200
    repo_id = ingest.json()["repo_id"]

    deadline = time.time() + 10.0
    final_status = None
    while time.time() < deadline:
        resp = client.get(f"/api/repository/{repo_id}/status", headers=auth_headers)
        assert resp.status_code == 200
        final_status = resp.json()
        if final_status["status"] in ("ready", "failed"):
            break
        time.sleep(0.1)

    assert final_status is not None
    assert final_status["status"] == "ready"
    assert final_status["progress_percent"] == 100
    assert final_status["files_processed"] == 2

    # Repository should appear in /list and be deletable via DELETE /{repo_id}
    list_resp = client.get("/api/repository/list", headers=auth_headers)
    assert list_resp.status_code == 200
    assert any(r["repo_id"] == repo_id for r in list_resp.json()["repos"])

    del_resp = client.delete(f"/api/repository/{repo_id}", headers=auth_headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True

    after_del = client.get(f"/api/repository/{repo_id}/status", headers=auth_headers)
    assert after_del.status_code == 404


def test_chat_analyze_and_generate_tests(client, auth_headers):
    chat = client.post(
        "/api/chat",
        headers=auth_headers,
        json={"repo_id": "demo-repo", "question": "How does routing work?"},
    )
    assert chat.status_code == 200
    assert "answer" in chat.json()
    assert isinstance(chat.json()["citations"], list)

    analyze = client.post(
        "/api/analyze",
        headers=auth_headers,
        json={"repo_id": "demo-repo", "analysis_type": "security", "target": "app/auth"},
    )
    assert analyze.status_code == 200
    assert analyze.json()["analysis_type"] == "security"

    gen = client.post(
        "/api/generate-tests",
        headers=auth_headers,
        json={
            "repo_id": "demo-repo",
            "target_path": "app/main.py",
            "symbol_name": "health_check",
            "framework": "pytest",
        },
    )
    assert gen.status_code == 200
    assert "test_code" in gen.json()
    assert "review" in gen.json()["review_notice"].lower()
