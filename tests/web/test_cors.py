"""Browser CORS contract for the separately served Vite frontend."""

from fastapi.testclient import TestClient

from web.backend.main import app


def test_vite_origin_can_preflight_every_frontend_mutation_method():
    client = TestClient(app)

    for method in ("POST", "PUT", "PATCH", "DELETE"):
        response = client.options(
            "/api/portfolio/subcategories/1",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": method,
                "Access-Control-Request-Headers": "content-type",
            },
        )

        assert response.status_code == 200
        allowed = response.headers["access-control-allow-methods"]
        assert method in {item.strip() for item in allowed.split(",")}
