"""Phase 1 smoke tests for FastAPI app, settings, and /api/health."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_health_endpoint_returns_ok_without_exposing_secrets() -> None:
    """Verify /api/health returns expected metadata and never leaks API keys."""
    test_settings = Settings(GEMINI_API_KEY="dummy-secret-value")
    app = create_app(settings=test_settings)

    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["app_name"] == "AirAware AI"
    assert payload["gemini_configured"] is True
    assert payload["station_observations_enabled"] is False
    assert "dummy-secret-value" not in response.text


def test_health_endpoint_reports_unconfigured_gemini() -> None:
    """Verify gemini_configured is False when GEMINI_API_KEY is empty."""
    test_settings = Settings(GEMINI_API_KEY="")
    app = create_app(settings=test_settings)

    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["gemini_configured"] is False
