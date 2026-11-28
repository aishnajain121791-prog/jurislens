"""Security headers, double-submit CSRF protection, request size limits, and safe errors."""

import logging
import secrets
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.config import Settings, get_settings

logger = logging.getLogger("jurislens.security")

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_CSRF_HEADER = "x-csrf-token"


def _resolve_settings(request: Request, fallback: Settings) -> Settings:
    override = request.app.dependency_overrides.get(get_settings)
    if override is not None:
        return override()
    return fallback


def _allowed_origins_set(settings: Settings) -> set[str]:
    return {origin.rstrip("/").lower() for origin in settings.cors_origins if origin.strip()}


def _is_trusted_origin(origin_or_referer: str, request: Request, settings: Settings) -> bool:
    parsed = urlparse(origin_or_referer)
    if not parsed.scheme or not parsed.netloc:
        return False
    origin_norm = f"{parsed.scheme}://{parsed.netloc}".lower()
    if origin_norm in _allowed_origins_set(settings):
        return True
    req_host = (request.headers.get("host") or request.url.netloc or "").lower()
    return bool(req_host and parsed.netloc.lower() == req_host)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach CSP, HSTS, X-Content-Type-Options, and frame protections to all responses."""

    def __init__(self, app, *, settings: Settings) -> None:
        super().__init__(app)
        self._settings = settings

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        settings = _resolve_settings(request, self._settings)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")

        is_inline_download = (
            request.url.path.endswith("/download")
            and request.query_params.get("inline", "").lower() == "true"
        )
        if is_inline_download:
            ancestors = " ".join(["'self'", *settings.cors_origins])
            response.headers["Content-Security-Policy"] = (
                f"default-src 'none'; frame-ancestors {ancestors}; object-src 'self'"
            )
            if "X-Frame-Options" in response.headers:
                del response.headers["X-Frame-Options"]
        else:
            response.headers.setdefault("X-Frame-Options", "DENY")
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; "
                "script-src 'self'; "
                "style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; "
                "font-src 'self' data:; "
                "connect-src 'self'; "
                "object-src 'none'; "
                "base-uri 'self'; "
                "form-action 'self'; "
                "frame-ancestors 'none'",
            )

        if settings.enable_hsts and (
            settings.app_env == "production" or request.url.scheme == "https"
        ):
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response


class CSRFMiddleware(BaseHTTPMiddleware):
    """Enforce Origin allowlist and double-submit X-CSRF-Token on cookie-authenticated writes."""

    def __init__(self, app, *, settings: Settings) -> None:
        super().__init__(app)
        self._settings = settings

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method.upper() in _SAFE_METHODS:
            return await call_next(request)

        settings = _resolve_settings(request, self._settings)
        origin = request.headers.get("origin")
        if origin and not _is_trusted_origin(origin, request, settings):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Untrusted request origin."},
            )

        if not origin:
            referer = request.headers.get("referer")
            if referer and not _is_trusted_origin(referer, request, settings):
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={"detail": "Untrusted request referer."},
                )

        has_session_cookie = bool(request.cookies.get(settings.session_cookie_name))
        if has_session_cookie:
            cookie_csrf = request.cookies.get(settings.csrf_cookie_name, "")
            header_csrf = request.headers.get(_CSRF_HEADER, "")
            if (
                not cookie_csrf
                or not header_csrf
                or not secrets.compare_digest(cookie_csrf, header_csrf)
            ):
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={"detail": "CSRF validation failed."},
                )

        return await call_next(request)


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Enforce global request payload size ceilings before downstream route execution."""

    def __init__(self, app, *, settings: Settings) -> None:
        super().__init__(app)
        self._settings = settings

    def _max_bytes_for_path(self, path: str, settings: Settings) -> int:
        if path.endswith("/documents/upload"):
            return (settings.max_upload_size_mb + 1) * 1024 * 1024
        return settings.max_request_body_bytes

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method.upper() in _SAFE_METHODS:
            return await call_next(request)

        settings = _resolve_settings(request, self._settings)
        max_bytes = self._max_bytes_for_path(request.url.path, settings)
        content_len_raw = request.headers.get("content-length")
        if content_len_raw:
            try:
                content_len = int(content_len_raw)
            except ValueError:
                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={"detail": "Invalid Content-Length header."},
                )
            if content_len > max_bytes:
                return JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content={"detail": "Request payload exceeds maximum allowed size."},
                )

        if not request.url.path.endswith("/documents/upload"):
            body = await request.body()
            if len(body) > max_bytes:
                return JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content={"detail": "Request payload exceeds maximum allowed size."},
                )

        return await call_next(request)


def register_exception_handlers(app: FastAPI, settings: Settings) -> None:
    """Register global handlers ensuring stack traces and secrets are never leaked."""

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        if settings.app_env == "production":
            safe_fields = [
                {
                    "loc": err.get("loc", ()),
                    "msg": err.get("msg", "Invalid value."),
                    "type": err.get("type", "validation_error"),
                }
                for err in exc.errors()
            ]
            return JSONResponse(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                content={"detail": safe_fields},
            )
        sanitized = []
        for err in exc.errors():
            entry = dict(err)
            entry.pop("input", None)
            sanitized.append(entry)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": sanitized},
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        correlation_id = uuid4().hex[:12]
        logger.error(
            "Unhandled application error [%s]: %s",
            correlation_id,
            type(exc).__name__,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "An internal server error occurred.",
                "request_id": correlation_id,
            },
        )
