import uuid
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"


def test_public_pages_render():
    for path in ["/", "/login", "/register"]:
        response = client.get(path)
        assert response.status_code == 200, f"Failed on {path}"
        assert "Aethermind Forge" in response.text


def test_protected_routes_redirect_when_unauthenticated():
    for path in ["/dashboard", "/repositories", "/analytics", "/settings", "/profile"]:
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 303, f"Expected redirect on {path}"
        assert "/login" in response.headers["location"]


def test_hero_stats_partial_and_static_assets():
    assert client.get("/api/v1/partials/hero-stats").status_code == 200
    assert client.get("/static/css/custom.css").status_code == 200
    assert client.get("/static/js/app.js").status_code == 200


def test_full_auth_lifecycle():
    unique = uuid.uuid4().hex[:8]
    email = f"dev_{unique}@example.com"
    username = f"dev_{unique}"
    password = "StrongPassword123!"

    with TestClient(app) as auth_client:
        # 1. Register
        reg = auth_client.post(
            "/register",
            data={
                "email": email,
                "username": username,
                "full_name": "Test Engineer",
                "password": password,
            },
            follow_redirects=False,
        )
        assert reg.status_code == 303
        assert reg.headers["location"] == "/dashboard"

        # 2. Access protected pages while authenticated
        for path in ["/dashboard", "/repositories", "/analytics", "/settings", "/profile"]:
            res = auth_client.get(path)
            assert res.status_code == 200, f"Authenticated access failed on {path}"
            assert username in res.text

        # 3. Update profile
        prof = auth_client.post(
            "/profile",
            data={"username": username, "full_name": "Updated Engineer"},
        )
        assert prof.status_code == 200
        assert "Profile updated successfully." in prof.text

        # 4. Logout
        out = auth_client.post("/logout", follow_redirects=False)
        assert out.status_code == 303
        assert out.headers["location"] == "/login"

        # 5. Protected route blocked after logout
        blocked = auth_client.get("/dashboard", follow_redirects=False)
        assert blocked.status_code == 303

        # 6. Invalid login rejected
        bad_login = auth_client.post(
            "/login",
            data={"email": email, "password": "WrongPassword"},
        )
        assert bad_login.status_code == 400
        assert "Invalid email or password." in bad_login.text

        # 7. Valid login succeeds
        good_login = auth_client.post(
            "/login",
            data={"email": email, "password": password},
            follow_redirects=False,
        )
        assert good_login.status_code == 303
        assert good_login.headers["location"] == "/dashboard"
