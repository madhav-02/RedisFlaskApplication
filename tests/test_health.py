from app import create_app


def test_health_returns_ok(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "redis": "ok", "postgres": "ok"}


# Nothing listens on port 1, so using it below acts like a server being down.


def test_health_reports_unreachable_redis():
    app = create_app({"TESTING": True, "REDIS_URL": "redis://localhost:1/0"})

    response = app.test_client().get("/health")

    assert response.status_code == 503
    assert response.get_json() == {
        "status": "error",
        "redis": "unreachable",
        "postgres": "ok",
    }


def test_health_reports_unreachable_postgres():
    app = create_app(
        {"TESTING": True, "DATABASE_URL": "postgresql://x:x@localhost:1/x"}
    )

    response = app.test_client().get("/health")

    assert response.status_code == 503
    assert response.get_json() == {
        "status": "error",
        "redis": "ok",
        "postgres": "unreachable",
    }


def test_unknown_path_returns_404(client):
    response = client.get("/no/such/page")

    assert response.status_code == 404
