"""Health endpoint router."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.health import HealthResponse
from app.services.health_service import get_health_status

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, summary="Check backend health")
def read_health(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    """Return live backend health status."""
    return get_health_status(settings)
