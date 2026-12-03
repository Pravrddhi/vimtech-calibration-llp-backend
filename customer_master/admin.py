"""Django Admin configuration for customer records."""

from django.contrib import admin

from .models import Customer


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    """Expose customer records with common search and audit details."""

    list_display = (
        "customer_identification",
        "customer_name",
        "gst_number",
        "state",
        "country",
        "is_active",
        "created_by",
        "updated_by",
        "created_at",
        "updated_at",
    )
    search_fields = (
        "customer_identification",
        "customer_name",
        "gst_number",
    )
    list_filter = ("state", "country", "is_active")
    readonly_fields = (
        "created_by",
        "updated_by",
        "created_at",
        "updated_at",
    )
