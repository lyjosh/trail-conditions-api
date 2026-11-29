from fastapi.testclient import TestClient

from trail_conditions.main import create_app


def test_openapi_is_available() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/openapi.json")

    assert response.status_code == 200
    assert response.json()["info"]["title"] == "Trail Conditions API"
