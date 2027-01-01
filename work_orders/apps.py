"""App configuration for work order management."""

from django.apps import AppConfig


class WorkOrdersConfig(AppConfig):
    """Configuration for the work_orders Django application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "work_orders"
