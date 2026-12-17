from app import create_app


def test_health_returns_ok(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "redis": "ok"}


def test_health_reports_unreachable_redis():
    # Nothing listens on port 1, so this acts like Redis being down.
    app = create_app({"TESTING": True, "REDIS_URL": "redis://localhost:1/0"})

    response = app.test_client().get("/health")

    assert response.status_code == 503
    assert response.get_json() == {"status": "error", "redis": "unreachable"}


def test_unknown_path_returns_404(client):
    response = client.get("/no/such/page")

    assert response.status_code == 404
