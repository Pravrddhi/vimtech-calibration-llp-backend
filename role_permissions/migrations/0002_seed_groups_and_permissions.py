"""Seed Django Groups, modules, actions, default permissions, and user maps."""

from django.conf import settings
from django.db import migrations

from role_permissions.seed import (
    seed_default_permissions,
    sync_existing_users_to_groups,
)


def apply_initial_group_permissions(apps, schema_editor):
    """Create default groups, registry, permissions, and map existing users."""
    Group = apps.get_model("auth", "Group")
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    AppModule = apps.get_model("role_permissions", "AppModule")
    AppAction = apps.get_model("role_permissions", "AppAction")
    GroupActionPermission = apps.get_model(
        "role_permissions",
        "GroupActionPermission",
    )
    PermissionChangeLog = apps.get_model(
        "role_permissions",
        "PermissionChangeLog",
    )

    seed_default_permissions(
        Group,
        AppModule,
        AppAction,
        GroupActionPermission,
        change_log_model=PermissionChangeLog,
    )
    sync_existing_users_to_groups(User, Group)


class Migration(migrations.Migration):
    """Data migration for Group-based centralized role permissions."""

    dependencies = [
        ("role_permissions", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(
            apply_initial_group_permissions,
            migrations.RunPython.noop,
        ),
    ]
