"""Health check response schema."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Payload returned by the backend health check endpoint."""

    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: datetime
    disclaimer: str
