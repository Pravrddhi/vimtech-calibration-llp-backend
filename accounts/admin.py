"""Django Admin configuration for user accounts."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User, UserManagementAuditLog, UserTypeConfig


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    """Expose the application role, phone, and password flag in Django Admin."""

    fieldsets = UserAdmin.fieldsets + (
        (
            "Vimtech Calibration",
            {"fields": ("user_type", "phone_number", "must_change_password")},
        ),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            "Vimtech Calibration",
            {"fields": ("user_type", "phone_number", "must_change_password")},
        ),
    )
    list_display = (
        "username",
        "email",
        "phone_number",
        "user_type",
        "must_change_password",
        "is_active",
        "is_staff",
    )
    list_filter = ("user_type", "must_change_password", "is_active", "is_staff")


@admin.register(UserTypeConfig)
class UserTypeConfigAdmin(admin.ModelAdmin):
    """Admin interface for configuring registration user types and groups."""

    list_display = (
        "code",
        "name",
        "group",
        "is_active",
        "sort_order",
        "updated_at",
    )
    list_editable = ("name", "is_active", "sort_order")
    list_filter = ("is_active", "group")
    search_fields = ("code", "name", "group__name")
    ordering = ("sort_order", "id")
    readonly_fields = ("created_at", "updated_at")


@admin.register(UserManagementAuditLog)
class UserManagementAuditLogAdmin(admin.ModelAdmin):
    """Read-only Django Admin view of user-management audit entries."""

    list_display = (
        "timestamp",
        "action",
        "performed_by",
        "target_username_snapshot",
        "target_user_id_snapshot",
        "old_value",
        "new_value",
    )
    list_filter = ("action", "performed_by")
    search_fields = (
        "target_username_snapshot",
        "performed_by__username",
    )
    readonly_fields = (
        "performed_by",
        "target_user",
        "target_user_id_snapshot",
        "target_username_snapshot",
        "action",
        "old_value",
        "new_value",
        "timestamp",
    )
    ordering = ("-timestamp", "-id")

    def has_add_permission(self, request):
        """Audit records cannot be manually created in Django Admin."""
        return False

    def has_change_permission(self, request, obj=None):
        """Audit records are immutable in Django Admin."""
        return False

    def has_delete_permission(self, request, obj=None):
        """Audit records cannot be deleted through Django Admin."""
        return False
