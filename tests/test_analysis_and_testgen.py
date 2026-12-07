import pytest


@pytest.mark.parametrize(
    "analysis_type",
    [
        "architecture_consistency",
        "log_rca",
        "security",
        "impact_analysis",
        "flow_explanation",
    ],
)
def test_all_analysis_types_supported(client, auth_headers, analysis_type: str):
    resp = client.post(
        "/api/analyze",
        headers=auth_headers,
        json={
            "repo_id": "demo-repo",
            "analysis_type": analysis_type,
            "target": "backend/app/core/security.py",
            "log_snippet": "AssertionError: example" if analysis_type == "log_rca" else None,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["analysis_type"] == analysis_type
    assert isinstance(body["findings"], list)
    assert isinstance(body["tool_trace"], list)


@pytest.mark.parametrize("framework", ["pytest", "vitest"])
def test_generate_tests_never_auto_executes(client, auth_headers, framework: str):
    resp = client.post(
        "/api/generate-tests",
        headers=auth_headers,
        json={
            "repo_id": "demo-repo",
            "target_path": "backend/app/core/security.py",
            "symbol_name": "verify_password",
            "framework": framework,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["framework"] == framework
    assert "verify_password" in body["test_code"]
    assert "never executed automatically" in body["review_notice"].lower()
