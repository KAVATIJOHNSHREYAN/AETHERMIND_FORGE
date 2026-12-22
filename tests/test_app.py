from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"


def test_all_pages_render():
    for path in ["/", "/dashboard", "/repositories", "/analytics", "/settings"]:
        response = client.get(path)
        assert response.status_code == 200, f"Failed on {path}"
        assert "Aethermind Forge" in response.text


def test_hero_stats_partial():
    response = client.get("/api/v1/partials/hero-stats")
    assert response.status_code == 200
    assert "Repositories Indexed" in response.text


def test_static_assets():
    css = client.get("/static/css/custom.css")
    assert css.status_code == 200
    js = client.get("/static/js/app.js")
    assert js.status_code == 200
