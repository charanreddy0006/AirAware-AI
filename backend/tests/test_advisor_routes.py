"""AI endpoints stay available as well-described configuration errors without credentials."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.mark.parametrize("path", ["routine", "indoor", "explain", "chat"])
def test_advisor_route_reports_missing_key_without_crashing(path: str) -> None:
    app = create_app(settings=Settings(GEMINI_API_KEY=""))
    body = {
        "latitude": 22.3,
        "longitude": 70.8,
        "location_name": "Rajkot",
        "timezone": "Asia/Kolkata",
        "profile": {},
    }
    if path == "chat":
        body["question"] = "What does today's air mean?"
    with TestClient(app) as client:
        response = client.post(f"/api/advisor/{path}", json=body)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ai_not_configured"
    assert "GEMINI_API_KEY" in response.json()["error"]["message"]
