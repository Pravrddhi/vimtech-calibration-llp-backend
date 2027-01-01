"""Django Admin interfaces for modules, actions, group permissions, and audits."""

import json

from django import forms
from django.contrib import admin, messages
from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.db import transaction
from django.template.response import TemplateResponse
from django.utils import timezone
from django.utils.html import format_html

from .models import (
    AppAction,
    AppModule,
    GroupActionPermission,
    PermissionChangeLog,
)


class AppActionInline(admin.TabularInline):
    """Manage actions inline from an Application Module page."""

    model = AppAction
    extra = 1
    fields = ("code", "name", "action_type", "is_active", "display_order")
    ordering = ("display_order", "id")


@admin.register(AppModule)
class AppModuleAdmin(admin.ModelAdmin):
    """Admin interface for application module registry."""

    list_display = (
        "code",
        "name",
        "is_active",
        "display_order",
        "updated_at",
    )
    list_editable = ("is_active", "display_order")
    list_filter = ("is_active",)
    search_fields = ("code", "name", "description")
    ordering = ("display_order", "id")
    readonly_fields = ("created_at", "updated_at")
    inlines = [AppActionInline]


@admin.register(AppAction)
class AppActionAdmin(admin.ModelAdmin):
    """Admin interface for module-scoped action registry."""

    list_display = (
        "module",
        "code",
        "name",
        "action_type",
        "is_active",
        "display_order",
        "updated_at",
    )
    list_editable = ("is_active", "display_order")
    list_filter = ("module", "action_type", "is_active")
    search_fields = (
        "code",
        "name",
        "description",
        "module__code",
        "module__name",
    )
    ordering = ("module__display_order", "display_order", "id")
    readonly_fields = ("created_at", "updated_at")


class GroupActionPermissionAdminForm(forms.ModelForm):
    """Admin form with group, module, action dropdowns and duplicate check."""

    module = forms.ModelChoiceField(
        queryset=AppModule.objects.order_by("display_order", "name"),
        required=False,
        help_text="Select a module to filter the available actions.",
    )

    class Meta:
        model = GroupActionPermission
        fields = ("group", "module", "action", "is_allowed")

    def __init__(self, *args, **kwargs):
        """Initialize module dropdown and action->module map for filtering."""
        super().__init__(*args, **kwargs)
        action_qs = AppAction.objects.select_related("module").order_by(
            "module__display_order",
            "display_order",
            "name",
        )
        self.fields["action"].queryset = action_qs

        selected_module_id = None
        if self.data.get("module"):
            selected_module_id = self.data.get("module")
        elif self.instance and self.instance.pk and self.instance.action_id:
            selected_module_id = self.instance.action.module_id
            self.fields["module"].initial = selected_module_id

        action_module_map = {
            str(action.pk): str(action.module_id) for action in action_qs
        }
        self.fields["action"].widget.attrs["data-action-module-map"] = (
            json.dumps(action_module_map)
        )
        if selected_module_id:
            self.fields["module"].widget.attrs["data-initial-module"] = str(
                selected_module_id
            )

    def clean(self):
        """Validate module/action consistency and unique (group, action)."""
        cleaned_data = super().clean()
        module = cleaned_data.get("module")
        action = cleaned_data.get("action")
        group = cleaned_data.get("group")

        if module and action and action.module_id != module.pk:
            self.add_error(
                "action",
                "Selected action does not belong to the chosen module.",
            )

        if group and action:
            existing = GroupActionPermission.objects.filter(
                group=group,
                action=action,
            )
            if self.instance and self.instance.pk:
                existing = existing.exclude(pk=self.instance.pk)
            if existing.exists():
                raise forms.ValidationError(
                    "A permission record already exists for this group and "
                    "action."
                )

        return cleaned_data


@admin.register(GroupActionPermission)
class GroupActionPermissionAdmin(admin.ModelAdmin):
    """Central Django Admin interface for GroupActionPermission management."""

    form = GroupActionPermissionAdminForm
    list_display = (
        "group",
        "module_display",
        "action",
        "permission_status",
        "is_allowed",
        "updated_by",
        "updated_at",
    )
    list_editable = ("is_allowed",)
    list_filter = (
        "group",
        "action__module",
        "is_allowed",
        "action__is_active",
    )
    search_fields = (
        "group__name",
        "action__module__name",
        "action__module__code",
        "action__name",
        "action__code",
    )
    list_select_related = ("group", "action", "action__module", "updated_by")
    readonly_fields = ("updated_by", "created_at", "updated_at")
    ordering = (
        "group__name",
        "action__module__display_order",
        "action__display_order",
        "id",
    )
    actions = ("bulk_allow_permissions", "bulk_deny_permissions")

    class Media:
        js = ("role_permissions/admin_module_action_filter.js",)

    @admin.display(description="Module", ordering="action__module__name")
    def module_display(self, obj):
        """Display the parent application module name."""
        return obj.action.module.name

    @admin.display(description="Status", ordering="is_allowed")
    def permission_status(self, obj):
        """Render a clear visual Allow / Deny badge."""
        if obj.is_allowed:
            return format_html(
                '<span style="color:#0a7d32;font-weight:600;">Allowed</span>'
            )
        return format_html(
            '<span style="color:#b42318;font-weight:600;">Denied</span>'
        )

    def save_model(self, request, obj, form, change):
        """Record which Django administrator saved the permission."""
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)

    def delete_model(self, request, obj):
        """Attach deleter identity for audit logging before removing mapping."""
        obj._deleted_by = request.user
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        """Ensure bulk deletes emit PermissionChangeLog entries with actor."""
        with transaction.atomic():
            for obj in queryset.select_related("group", "action"):
                obj._deleted_by = request.user
                obj.delete()

    def _bulk_update_with_confirmation(
        self,
        request,
        queryset,
        target_allowed: bool,
        action_name: str,
    ):
        """Show a confirmation page before applying bulk allow/deny updates."""
        action_label = "Allow" if target_allowed else "Deny"

        if request.POST.get("apply") == "yes":
            reason = (request.POST.get("reason") or "").strip()
            with transaction.atomic():
                rows = list(
                    queryset.select_related("group", "action").order_by("id")
                )
                logs = [
                    PermissionChangeLog(
                        group=row.group,
                        action=row.action,
                        old_is_allowed=row.is_allowed,
                        new_is_allowed=target_allowed,
                        changed_by=request.user,
                        reason=reason or f"Bulk {action_label.lower()} via Django Admin",
                    )
                    for row in rows
                    if row.is_allowed != target_allowed
                ]
                updated_count = queryset.update(
                    is_allowed=target_allowed,
                    updated_by=request.user,
                    updated_at=timezone.now(),
                )
                if logs:
                    PermissionChangeLog.objects.bulk_create(logs)

            self.message_user(
                request,
                f"{action_label}ed {updated_count} group permission record(s).",
                level=messages.SUCCESS,
            )
            return None

        context = {
            **self.admin_site.each_context(request),
            "title": f"Confirm bulk {action_label.lower()} permissions",
            "permissions": queryset.select_related(
                "group", "action", "action__module"
            ),
            "action_label": action_label,
            "action_name": action_name,
            "action_checkbox_name": ACTION_CHECKBOX_NAME,
            "opts": self.model._meta,
        }
        return TemplateResponse(
            request,
            "admin/role_permissions/confirm_bulk_permission_update.html",
            context,
        )

    @admin.action(description="Allow selected group action permissions")
    def bulk_allow_permissions(self, request, queryset):
        """Bulk-grant selected group permissions after confirmation."""
        return self._bulk_update_with_confirmation(
            request,
            queryset,
            target_allowed=True,
            action_name="bulk_allow_permissions",
        )

    @admin.action(description="Deny selected group action permissions")
    def bulk_deny_permissions(self, request, queryset):
        """Bulk-revoke selected group permissions after confirmation."""
        return self._bulk_update_with_confirmation(
            request,
            queryset,
            target_allowed=False,
            action_name="bulk_deny_permissions",
        )


@admin.register(PermissionChangeLog)
class PermissionChangeLogAdmin(admin.ModelAdmin):
    """Read-only audit log of all permission modifications."""

    list_display = (
        "changed_at",
        "group",
        "module_display",
        "action",
        "old_is_allowed",
        "new_is_allowed",
        "changed_by",
        "reason",
    )
    list_filter = (
        "group",
        "action__module",
        "new_is_allowed",
        "changed_by",
    )
    search_fields = (
        "group__name",
        "action__module__code",
        "action__module__name",
        "action__code",
        "action__name",
        "reason",
    )
    list_select_related = ("group", "action", "action__module", "changed_by")
    readonly_fields = (
        "group",
        "action",
        "old_is_allowed",
        "new_is_allowed",
        "changed_by",
        "changed_at",
        "reason",
    )
    ordering = ("-changed_at", "-id")

    @admin.display(description="Module", ordering="action__module__name")
    def module_display(self, obj):
        """Display the module name for the audited action."""
        return obj.action.module.name

    def has_add_permission(self, request):
        """Audit records cannot be manually created in Django Admin."""
        return False

    def has_change_permission(self, request, obj=None):
        """Audit records are immutable in Django Admin."""
        return False

    def has_delete_permission(self, request, obj=None):
        """Audit records cannot be deleted through Django Admin."""
        return False
