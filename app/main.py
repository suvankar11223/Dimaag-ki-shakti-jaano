import logging
import re
import time
import uuid
from collections import defaultdict, deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.logging_config import configure_logging
from app.routers.prediction import router as prediction_router
from app.schemas import (
    DetailedHealthResponse,
    HealthResponse,
    LivenessResponse,
    ReadinessResponse,
)
from app.services.predictor import (
    ModelNotReadyError,
    PredictionError,
    is_model_loaded,
    load_model,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_DOCS_PATHS = {"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}
_RATE_LIMITED_PATHS = {"/api/predict", "/predict"}


class InMemoryRateLimiter:
    """Thread-safe sliding-window rate limiter keyed by client IP."""

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, client_key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[client_key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    cfg = settings or get_settings()
    logger = configure_logging(cfg.log_level)
    rate_limiter = InMemoryRateLimiter(
        max_requests=cfg.rate_limit_requests,
        window_seconds=cfg.rate_limit_window_seconds,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logger.info("Application starting in %s environment", cfg.environment)
        try:
            load_model(cfg.model_path)
            logger.info("ML model loaded successfully from %s", cfg.model_path.name)
        except ModelNotReadyError as exc:
            logger.error("Failed to load ML model during startup: %s", exc)
        yield
        logger.info("Application shutting down")

    docs_url = "/docs" if cfg.expose_docs else None
    redoc_url = "/redoc" if cfg.expose_docs else None
    openapi_url = "/openapi.json" if cfg.expose_docs else None

    application = FastAPI(
        title=cfg.app_name,
        description="A student wellness estimate from the project's trained regression model.",
        version=cfg.app_version,
        lifespan=lifespan,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
    )

    if cfg.allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=cfg.allowed_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Content-Type", "Accept", "X-Request-ID"],
        )

    @application.middleware("http")
    async def security_and_observability_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming_id = request.headers.get("x-request-id", "")
        request_id = incoming_id if _REQUEST_ID_PATTERN.match(incoming_id) else uuid.uuid4().hex
        request.state.request_id = request_id
        start = time.perf_counter()

        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > cfg.max_request_body_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": "Request body exceeds maximum allowed size."},
                        headers={"X-Request-ID": request_id},
                    )
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={"detail": "Invalid Content-Length header."},
                    headers={"X-Request-ID": request_id},
                )

        if request.method in {"POST", "PUT", "PATCH"}:
            body = await request.body()
            if len(body) > cfg.max_request_body_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Request body exceeds maximum allowed size."},
                    headers={"X-Request-ID": request_id},
                )

        if (
            cfg.rate_limit_enabled
            and request.method == "POST"
            and request.url.path in _RATE_LIMITED_PATHS
        ):
            allowed, retry_after = rate_limiter.allow(_extract_client_ip(request))
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please retry shortly."},
                    headers={
                        "Retry-After": str(retry_after),
                        "X-Request-ID": request_id,
                    },
                )

        response = await call_next(request)

        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"

        if request.url.path not in _DOCS_PATHS:
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "img-src 'self' data:; "
                "style-src 'self'; "
                "script-src 'self'; "
                "object-src 'none'; "
                "base-uri 'self'; "
                "frame-ancestors 'none'"
            )

        forwarded_proto = request.headers.get("x-forwarded-proto", "")
        if request.url.scheme == "https" or forwarded_proto == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        logger.info(
            "http_request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
                "client_ip": _extract_client_ip(request),
            },
        )
        return response

    @application.exception_handler(ModelNotReadyError)
    async def model_not_ready_handler(
        request: Request,
        _exc: ModelNotReadyError,
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Prediction model is not ready.",
                "request_id": request_id,
            },
        )

    @application.exception_handler(PredictionError)
    async def prediction_error_handler(
        request: Request,
        exc: PredictionError,
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logging.getLogger("mental_health_pulse").error(
            "Prediction error: %s",
            exc,
            extra={"request_id": request_id},
        )
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Unable to complete prediction.",
                "request_id": request_id,
            },
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logging.getLogger("mental_health_pulse").exception(
            "Unhandled server error: %s",
            type(exc).__name__,
            extra={"request_id": request_id},
        )
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error.",
                "request_id": request_id,
            },
        )

    application.include_router(prediction_router)
    application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @application.get("/", include_in_schema=False)
    def home() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @application.get("/api/health", response_model=HealthResponse, tags=["health"])
    def api_health() -> JSONResponse:
        loaded = is_model_loaded()
        payload = HealthResponse(status="ok" if loaded else "degraded", model_loaded=loaded)
        return JSONResponse(
            status_code=200 if loaded else 503,
            content=payload.model_dump(),
        )

    @application.get("/health", response_model=DetailedHealthResponse, tags=["health"])
    def health() -> JSONResponse:
        loaded = is_model_loaded()
        payload = DetailedHealthResponse(
            status="ok" if loaded else "degraded",
            model_loaded=loaded,
            environment=cfg.environment,
            version=cfg.app_version,
        )
        return JSONResponse(
            status_code=200 if loaded else 503,
            content=payload.model_dump(),
        )

    @application.get("/health/live", response_model=LivenessResponse, tags=["health"])
    def health_live() -> LivenessResponse:
        return LivenessResponse()

    @application.get("/health/ready", response_model=ReadinessResponse, tags=["health"])
    def health_ready() -> JSONResponse:
        loaded = is_model_loaded()
        payload = ReadinessResponse(
            status="ready" if loaded else "not_ready",
            model_loaded=loaded,
        )
        return JSONResponse(
            status_code=200 if loaded else 503,
            content=payload.model_dump(),
        )

    return application


app = create_app()
