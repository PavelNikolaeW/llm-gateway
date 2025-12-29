"""SQLAdmin setup and configuration."""

from pathlib import Path

from fastapi import FastAPI
from sqladmin import Admin

from src.admin.auth import JWTAdminAuth
from src.admin.views import (
    AuditLogAdmin,
    DialogAdmin,
    HelpView,
    MessageAdmin,
    ModelAdmin,
    ProviderStatusView,
    SystemConfigAdmin,
    TokenBalanceAdmin,
    TokenTransactionAdmin,
    UsersAdmin,
)
from src.config.logging import get_logger
from src.config.settings import settings
from src.data.database import get_engine

# Path to custom templates
TEMPLATES_DIR = Path(__file__).parent / "templates"

logger = get_logger(__name__)


def setup_admin(app: FastAPI) -> Admin:
    """Setup SQLAdmin panel on the FastAPI app.

    Note: SessionMiddleware is configured internally by SQLAdmin's
    AuthenticationBackend, which creates its own Starlette sub-application.

    Args:
        app: FastAPI application instance

    Returns:
        Configured Admin instance
    """
    # Create admin with JWT authentication
    authentication_backend = JWTAdminAuth(secret_key=settings.jwt_secret)

    admin = Admin(
        app,
        get_engine(),
        title="LLM Gateway Admin",
        base_url="/admin",
        authentication_backend=authentication_backend,
        templates_dir=str(TEMPLATES_DIR),
    )

    # Register custom views (must be first for menu order)
    admin.add_view(UsersAdmin)
    admin.add_view(ProviderStatusView)

    # Register model views
    admin.add_view(ModelAdmin)
    admin.add_view(TokenBalanceAdmin)
    admin.add_view(TokenTransactionAdmin)
    admin.add_view(DialogAdmin)
    admin.add_view(MessageAdmin)
    admin.add_view(AuditLogAdmin)
    admin.add_view(SystemConfigAdmin)

    # Register help view (at the end of menu)
    admin.add_view(HelpView)

    logger.info("Admin panel configured at /admin")

    return admin
