import io
import zipfile


def _make_sample_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("sample-repo/README.md", "# Sample Repo\n")
        zf.writestr("sample-repo/src/main.py", "def hello():\n    return 'world'\n")
    return buf.getvalue()


def test_ingest_url_and_status(client, auth_headers):
    ingest = client.post(
        "/api/repository/ingest",
        headers=auth_headers,
        json={"github_url": "https://github.com/actualbudget/actual"},
    )
    assert ingest.status_code == 200
    repo_id = ingest.json()["repo_id"]

    status_resp = client.get(f"/api/repository/{repo_id}/status", headers=auth_headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["repo_id"] == repo_id


def test_ingest_zip_upload(client, auth_headers):
    zip_bytes = _make_sample_zip()
    ingest = client.post(
        "/api/repository/ingest",
        headers=auth_headers,
        files={"file": ("sample-repo.zip", zip_bytes, "application/zip")},
    )
    assert ingest.status_code == 200
    repo_id = ingest.json()["repo_id"]

    status_resp = client.get(f"/api/repository/{repo_id}/status", headers=auth_headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["files_processed"] == 2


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
