import uuid


def test_register_login_me_logout_flow(client):
    username = f"alice_{uuid.uuid4().hex[:6]}"
    payload = {"username": username, "email": f"{username}@example.com", "password": "secretpassword"}

    reg = client.post("/api/auth/register", json=payload)
    assert reg.status_code == 201
    assert reg.json()["username"] == username

    dup = client.post("/api/auth/register", json=payload)
    assert dup.status_code == 409

    bad_login = client.post("/api/auth/login", json={"username": username, "password": "wrong"})
    assert bad_login.status_code == 401

    login = client.post("/api/auth/login", json={"username": username, "password": "secretpassword"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == username

    logout = client.post("/api/auth/logout", headers=headers)
    assert logout.status_code == 200

    after_logout = client.get("/api/auth/me", headers=headers)
    assert after_logout.status_code == 401


def test_protected_routes_require_auth(client):
    assert client.post("/api/chat", json={"repo_id": "x", "question": "hi"}).status_code == 401
    assert client.post("/api/repository/ingest", json={"github_url": "https://github.com/a/b"}).status_code == 401
