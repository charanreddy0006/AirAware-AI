"""Runtime configuration parsing tests."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.mark.parametrize(
    "cors_value",
    [
        "https://airaware.example, https://preview.airaware.example/",
        '["https://airaware.example", "https://preview.airaware.example/"]',
    ],
)
def test_cors_origins_load_from_process_environment(monkeypatch, cors_value) -> None:
    monkeypatch.setenv("CORS_ORIGINS", cors_value)

    settings = Settings(_env_file=None)

    assert settings.CORS_ORIGINS == [
        "https://airaware.example",
        "https://preview.airaware.example",
    ]
    with TestClient(create_app(settings=settings)) as client:
        response = client.options(
            "/api/health",
            headers={
                "Origin": "https://airaware.example",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://airaware.example"
