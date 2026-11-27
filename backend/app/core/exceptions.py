"""Domain exceptions and FastAPI exception handlers."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class AirAwareError(Exception):
    """Base exception for AirAware AI domain errors."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "internal_error",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class UpstreamUnavailableError(AirAwareError):
    """Raised when an external telemetry or geocoding provider cannot be reached."""

    def __init__(self, provider: str, message: str) -> None:
        super().__init__(
            message=message,
            code="upstream_unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details={"provider": provider},
        )


class AIRateLimitError(AirAwareError):
    """Raised when Gemini AI quota/rate limits are temporarily exhausted."""

    def __init__(self, message: str = "AI advisor is temporarily rate-limited.") -> None:
        super().__init__(
            message=message,
            code="ai_rate_limited",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details={"provider": "gemini"},
        )


class AIConfigurationError(AirAwareError):
    """Raised when Gemini AI is requested without a configured API key."""

    def __init__(self, message: str = "Gemini AI is not configured on the server.") -> None:
        super().__init__(
            message=message,
            code="ai_not_configured",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details={"provider": "gemini"},
        )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach structured JSON exception handlers to the FastAPI app."""

    @app.exception_handler(AirAwareError)
    async def handle_airaware_error(_: Request, exc: AirAwareError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )
