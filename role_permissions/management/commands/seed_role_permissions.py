"""Management command to seed Groups, modules, actions, and permissions."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction

from role_permissions.models import (
    AppAction,
    AppModule,
    GroupActionPermission,
)
from role_permissions.seed import (
    seed_default_permissions,
    sync_existing_users_to_groups,
)


class Command(BaseCommand):
    """Idempotently seed groups, modules, actions, permissions, and user maps."""

    help = (
        "Seed default Django Groups, application modules, actions, initial "
        "group permissions, and map existing users from user_type to Groups."
    )

    def handle(self, *args, **options):
        """Run idempotent seeding without overwriting existing admin edits."""
        User = get_user_model()
        with transaction.atomic():
            seed_default_permissions(
                Group,
                AppModule,
                AppAction,
                GroupActionPermission,
                change_log_model=None,
            )
            unmapped_users = sync_existing_users_to_groups(User, Group)

        for user_id, bad_user_type in unmapped_users:
            self.stdout.write(
                self.style.WARNING(
                    f"Skipped user id={user_id}: unrecognized user_type "
                    f"'{bad_user_type}'."
                )
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Default groups, permissions, and user group memberships ensured."
            )
        )
