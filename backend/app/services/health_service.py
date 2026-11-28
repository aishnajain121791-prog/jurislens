"""Health service providing live application readiness metadata."""

from datetime import UTC, datetime

from app.core.config import Settings
from app.schemas.health import HealthResponse


def get_health_status(settings: Settings) -> HealthResponse:
    """Build current API health response from active settings."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC),
        disclaimer="Informational research assistant only; not legal advice.",
    )
