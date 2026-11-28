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

    def __init__(
        self,
        provider: str,
        message: str,
        *,
        retry_after_seconds: int | None = None,
        rate_limited: bool = False,
    ) -> None:
        details: dict[str, str | int | bool] = {"provider": provider}
        if retry_after_seconds is not None:
            details["retry_after_seconds"] = retry_after_seconds
        if rate_limited:
            details["rate_limited"] = True
        super().__init__(
            message=message,
            code="upstream_unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=details,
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
        headers = {}
        retry_after = exc.details.get("retry_after_seconds")
        if isinstance(retry_after, int):
            headers["Retry-After"] = str(retry_after)
        return JSONResponse(
            status_code=exc.status_code,
            headers=headers,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )
