"""Application configuration for customer records."""

from django.apps import AppConfig


class CustomerMasterConfig(AppConfig):
    """Configure the customer master application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "customer_master"
