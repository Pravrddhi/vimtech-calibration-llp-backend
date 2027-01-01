"""Database models for Group-based module, action, and permission control."""

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.validators import RegexValidator
from django.db import models


CODE_VALIDATOR = RegexValidator(
    regex=r"^[a-z][a-z0-9_]*$",
    message=(
        "Use lowercase letters, digits, and underscores starting with a letter."
    ),
)


class AppModule(models.Model):
    """Registry of functional application modules."""

    code = models.CharField(
        max_length=100,
        unique=True,
        validators=[CODE_VALIDATOR],
    )
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    display_order = models.PositiveIntegerField(default=0, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "id"]
        verbose_name = "Application Module"
        verbose_name_plural = "Application Modules"

    def __str__(self):
        """Return module display name and code."""
        return f"{self.name} ({self.code})"


class AppAction(models.Model):
    """Registry of actions available within an application module."""

    class ActionType(models.TextChoices):
        """Descriptive action categories for admin filtering and organization."""

        VIEW = "view", "View"
        CREATE = "create", "Create"
        UPDATE = "update", "Update"
        DELETE = "delete", "Delete"
        ACTIVATE = "activate", "Activate"
        DEACTIVATE = "deactivate", "Deactivate"
        EXPORT = "export", "Export"
        APPROVE = "approve", "Approve"
        CUSTOM = "custom", "Custom"

    module = models.ForeignKey(
        AppModule,
        on_delete=models.PROTECT,
        related_name="actions",
    )
    code = models.CharField(
        max_length=100,
        db_index=True,
        validators=[CODE_VALIDATOR],
    )
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True, default="")
    action_type = models.CharField(
        max_length=32,
        choices=ActionType.choices,
        default=ActionType.CUSTOM,
        db_index=True,
    )
    is_active = models.BooleanField(default=True, db_index=True)
    display_order = models.PositiveIntegerField(default=0, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["module__display_order", "display_order", "id"]
        verbose_name = "Application Action"
        verbose_name_plural = "Application Actions"
        constraints = [
            models.UniqueConstraint(
                fields=["module", "code"],
                name="unique_app_action_code_per_module",
            ),
        ]

    def __str__(self):
        """Return module-qualified action display label."""
        return f"{self.module.name}: {self.name} ({self.code})"


class GroupActionPermission(models.Model):
    """Maps a Django Group (role) to an AppAction allow/deny decision."""

    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="action_permissions",
    )
    action = models.ForeignKey(
        AppAction,
        on_delete=models.PROTECT,
        related_name="group_permissions",
    )
    is_allowed = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="updated_group_permissions",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = [
            "group__name",
            "action__module__display_order",
            "action__display_order",
            "id",
        ]
        verbose_name = "Group Action Permission"
        verbose_name_plural = "Group Action Permissions"
        constraints = [
            models.UniqueConstraint(
                fields=["group", "action"],
                name="unique_group_action_permission",
            ),
        ]

    def __str__(self):
        """Return readable summary of group, action, and decision."""
        decision = "Allow" if self.is_allowed else "Deny"
        return (
            f"{self.group.name} | "
            f"{self.action.module.code}.{self.action.code} -> {decision}"
        )


class PermissionChangeLog(models.Model):
    """Immutable audit trail recording group permission changes."""

    group = models.ForeignKey(
        Group,
        on_delete=models.PROTECT,
        related_name="permission_change_logs",
    )
    action = models.ForeignKey(
        AppAction,
        on_delete=models.PROTECT,
        related_name="change_logs",
    )
    old_is_allowed = models.BooleanField(null=True, blank=True)
    new_is_allowed = models.BooleanField()
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="permission_change_logs",
        null=True,
        blank=True,
    )
    changed_at = models.DateTimeField(auto_now_add=True, db_index=True)
    reason = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-changed_at", "-id"]
        verbose_name = "Permission Change Log"
        verbose_name_plural = "Permission Change Logs"

    def __str__(self):
        """Return readable audit description."""
        return (
            f"{self.group.name} | "
            f"{self.action.module.code}.{self.action.code}: "
            f"{self.old_is_allowed} -> {self.new_is_allowed}"
        )
