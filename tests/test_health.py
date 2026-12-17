def test_health_returns_ok(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_unknown_path_returns_404(client):
    response = client.get("/no/such/page")

    assert response.status_code == 404
