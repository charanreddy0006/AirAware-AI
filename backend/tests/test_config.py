"""Runtime configuration parsing tests."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_app_environment_defaults_to_render_production_and_local_development(monkeypatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("RENDER", raising=False)

    local_settings = Settings(_env_file=None)

    monkeypatch.setenv("RENDER", "true")
    render_settings = Settings(_env_file=None)

    assert local_settings.APP_ENV == "development"
    assert local_settings.DEBUG is False
    assert render_settings.APP_ENV == "production"
    assert render_settings.DEBUG is False


def test_explicit_production_environment_values_are_loaded(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DEBUG", "false")

    settings = Settings(_env_file=None)

    assert settings.APP_ENV == "production"
    assert settings.DEBUG is False


def test_gemini_model_defaults_to_supported_flash_lite_and_is_configurable(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    assert Settings(_env_file=None).GEMINI_MODEL == "gemini-3.5-flash-lite"

    monkeypatch.setenv("GEMINI_MODEL", "gemini-account-selected-model")
    assert Settings(_env_file=None).GEMINI_MODEL == "gemini-account-selected-model"


def test_open_meteo_rate_limit_cooldown_is_configurable_and_bounded(monkeypatch) -> None:
    monkeypatch.delenv("OPEN_METEO_429_COOLDOWN_SECONDS", raising=False)
    assert Settings(_env_file=None).OPEN_METEO_429_COOLDOWN_SECONDS == 180

    monkeypatch.setenv("OPEN_METEO_429_COOLDOWN_SECONDS", "240")
    assert Settings(_env_file=None).OPEN_METEO_429_COOLDOWN_SECONDS == 240

    with pytest.raises(ValueError):
        Settings(_env_file=None, OPEN_METEO_429_COOLDOWN_SECONDS=60)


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
