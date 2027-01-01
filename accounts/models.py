"""Database models for authenticated users and user-type configuration."""

from django.conf import settings
from django.contrib.auth.models import AbstractUser, Group
from django.core.validators import RegexValidator
from django.db import models


USER_TYPE_CODE_VALIDATOR = RegexValidator(
    regex=r"^[a-z][a-z0-9_]*$",
    message=(
        "Use lowercase letters, digits, and underscores starting with a letter."
    ),
)


class User(AbstractUser):
    """User account with an application-specific role."""

    class UserType(models.TextChoices):
        """Default user role identifiers for the calibration application."""

        ADMIN = "admin", "Admin"
        TECHNICAL_MANAGER = "technical_manager", "Technical Manager"
        CALIBRATION_ENGINEER = (
            "calibration_engineer",
            "Calibration Engineer",
        )

    user_type = models.CharField(
        max_length=32,
        default=UserType.CALIBRATION_ENGINEER,
        db_index=True,
    )
    phone_number = models.CharField(max_length=10, blank=True, default="")
    must_change_password = models.BooleanField(default=False, db_index=True)
    token_version = models.PositiveIntegerField(default=1)

    def __str__(self):
        """Return a readable label for the account."""
        return f"{self.username} ({self.user_type})"


class UserTypeConfig(models.Model):
    """Backend-driven registration user types and Django Group mappings."""

    code = models.CharField(
        max_length=32,
        unique=True,
        validators=[USER_TYPE_CODE_VALIDATOR],
    )
    name = models.CharField(max_length=100)
    group = models.ForeignKey(
        Group,
        on_delete=models.PROTECT,
        related_name="user_type_configs",
        null=True,
        blank=True,
    )
    is_active = models.BooleanField(default=True, db_index=True)
    sort_order = models.PositiveIntegerField(default=0, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "id"]
        verbose_name = "User Type Configuration"
        verbose_name_plural = "User Type Configurations"

    def __str__(self):
        """Return display name and code."""
        return f"{self.name} ({self.code})"


class UserManagementAuditLog(models.Model):
    """Immutable audit log for admin user-management actions."""

    class Action(models.TextChoices):
        """Tracked admin user-management operation types."""

        CREATE = "create", "Create"
        UPDATE = "update", "Update"
        ACTIVATE = "activate", "Activate"
        DEACTIVATE = "deactivate", "Deactivate"
        DELETE = "delete", "Delete"
        RESET_PASSWORD = "reset_password", "Reset Password"

    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="performed_user_management_audits",
        null=True,
        blank=True,
    )
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="targeted_user_management_audits",
        null=True,
        blank=True,
    )
    target_user_id_snapshot = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        db_index=True,
    )
    target_username_snapshot = models.CharField(
        max_length=150,
        blank=True,
        default="",
    )
    action = models.CharField(
        max_length=32,
        choices=Action.choices,
        db_index=True,
    )
    old_value = models.JSONField(null=True, blank=True)
    new_value = models.JSONField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-timestamp", "-id"]
        verbose_name = "User Management Audit Log"
        verbose_name_plural = "User Management Audit Logs"

    def __str__(self):
        """Return a readable summary of the audited user operation."""
        return (
            f"{self.action} -> {self.target_username_snapshot or self.target_user_id_snapshot}"
        )
