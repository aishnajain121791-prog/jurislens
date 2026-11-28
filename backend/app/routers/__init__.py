"""FastAPI API routers package."""

from app.routers.admin_security import router as admin_security_router
from app.routers.analysis import router as analysis_router
from app.routers.auth import router as auth_router
from app.routers.chat import router as chat_router
from app.routers.documents import router as documents_router
from app.routers.features import router as features_router
from app.routers.health import router as health_router
from app.routers.workspace import router as workspace_router

__all__ = [
    "admin_security_router",
    "analysis_router",
    "auth_router",
    "chat_router",
    "documents_router",
    "features_router",
    "health_router",
    "workspace_router",
]
