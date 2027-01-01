"""Seed additional user_management actions for Admin user management."""

from django.db import migrations

from role_permissions.seed import seed_default_permissions


def seed_user_management_actions(apps, schema_editor):
    """Idempotently add new user_management actions and default permissions."""
    Group = apps.get_model("auth", "Group")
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


class Migration(migrations.Migration):
    """Data migration to add user-management actions."""

    dependencies = [
        ("role_permissions", "0002_seed_groups_and_permissions"),
    ]

    operations = [
        migrations.RunPython(
            seed_user_management_actions,
            migrations.RunPython.noop,
        ),
    ]
