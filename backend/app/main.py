"""FastAPI application factory for AirAware AI."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.routes.advisor import router as advisor_router
from app.api.routes.air_quality import router as air_quality_router
from app.api.routes.health import router as health_router
from app.api.routes.locations import router as locations_router
from app.clients.open_meteo import OpenMeteoClient
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.rate_limit import limiter
from app.schemas.air_quality import AirQualityReport, LocationSearchResponse
from app.services.advisor_service import GeminiAdvisorService
from app.services.air_quality_service import AirQualityService, ProviderSnapshot
from app.services.cache_service import TTLStore


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage shared async HTTP client, caches, and domain services."""
    settings: Settings = app.state.settings
    http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(settings.HTTP_TIMEOUT_SECONDS),
        headers={"User-Agent": f"{settings.APP_NAME}/{settings.APP_VERSION}"},
    )
    app.state.http_client = http_client

    open_meteo_client = OpenMeteoClient(http_client=http_client, settings=settings)
    app.state.open_meteo_client = open_meteo_client
    telemetry_cache: TTLStore[AirQualityReport] = TTLStore(
        maxsize=256,
        ttl_seconds=settings.TELEMETRY_CACHE_TTL_SECONDS,
    )
    geocoding_cache: TTLStore[LocationSearchResponse] = TTLStore(
        maxsize=256,
        ttl_seconds=settings.TELEMETRY_CACHE_TTL_SECONDS,
    )
    app.state.telemetry_cache = telemetry_cache
    air_quality_cache: TTLStore[ProviderSnapshot] = TTLStore(
        maxsize=256, ttl_seconds=settings.TELEMETRY_CACHE_TTL_SECONDS
    )
    stale_air_quality_cache: TTLStore[ProviderSnapshot] = TTLStore(
        maxsize=256, ttl_seconds=86400
    )
    weather_cache: TTLStore[ProviderSnapshot] = TTLStore(
        maxsize=256, ttl_seconds=settings.TELEMETRY_CACHE_TTL_SECONDS
    )
    stale_weather_cache: TTLStore[ProviderSnapshot] = TTLStore(
        maxsize=256, ttl_seconds=86400
    )
    app.state.air_quality_service = AirQualityService(
        geocoding_provider=open_meteo_client,
        air_quality_provider=open_meteo_client,
        telemetry_cache=telemetry_cache,
        geocoding_cache=geocoding_cache,
        air_quality_cache=air_quality_cache,
        stale_air_quality_cache=stale_air_quality_cache,
        weather_cache=weather_cache,
        stale_weather_cache=stale_weather_cache,
    )
    app.state.advisor_service = GeminiAdvisorService(
        settings=settings,
        cache=TTLStore(
            maxsize=512,
            ttl_seconds=settings.AI_CACHE_TTL_SECONDS,
        ),
    )

    try:
        yield
    finally:
        await app.state.advisor_service.close()
        await http_client.aclose()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()

    app = FastAPI(
        title=resolved_settings.APP_NAME,
        version=resolved_settings.APP_VERSION,
        description="Urban Air Quality & Winter Smog Intelligence API",
        lifespan=lifespan,
    )

    app.state.settings = resolved_settings
    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: resolved_settings

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.CORS_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
        expose_headers=["Retry-After", "X-Provider-Rate-Limited"],
    )

    register_exception_handlers(app)

    app.include_router(health_router, prefix="/api")
    app.include_router(locations_router, prefix="/api")
    app.include_router(air_quality_router, prefix="/api")
    app.include_router(advisor_router, prefix="/api")

    return app


app = create_app()
