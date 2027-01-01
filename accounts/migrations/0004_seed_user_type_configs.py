"""Seed initial backend-driven UserTypeConfig entries idempotently."""

from django.db import migrations


INITIAL_USER_TYPES = (
    ("admin", "Admin", "Admin", 1),
    ("technical_manager", "Technical Manager", "Technical Manager", 2),
    (
        "calibration_engineer",
        "Calibration Engineer",
        "Calibration Engineer",
        3,
    ),
)


def seed_user_type_configs(apps, schema_editor):
    """Ensure default active user types exist with mapped Django Groups."""
    Group = apps.get_model("auth", "Group")
    UserTypeConfig = apps.get_model("accounts", "UserTypeConfig")

    for code, name, group_name, sort_order in INITIAL_USER_TYPES:
        group, _ = Group.objects.get_or_create(name=group_name)
        UserTypeConfig.objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "group": group,
                "is_active": True,
                "sort_order": sort_order,
            },
        )


class Migration(migrations.Migration):
    """Data migration to seed default UserTypeConfig records."""

    dependencies = [
        ("accounts", "0003_alter_user_user_type_usertypeconfig"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(
            seed_user_type_configs,
            migrations.RunPython.noop,
        ),
    ]
