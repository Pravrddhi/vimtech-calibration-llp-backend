"""App configuration for centralized role and action permissions."""

from django.apps import AppConfig


class RolePermissionsConfig(AppConfig):
    """Register signal handlers when the role_permissions app is ready."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "role_permissions"
    verbose_name = "Role & Action Permissions"

    def ready(self):
        """Wire cache invalidation signals for permission model updates."""
        from . import signals  # noqa: F401
