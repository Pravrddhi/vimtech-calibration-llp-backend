"""Idempotent seeding of Django Groups, modules, actions, and permissions."""

import logging

from accounts.models import User


logger = logging.getLogger(__name__)

ADMIN_GROUP = "Admin"
TECHNICAL_MANAGER_GROUP = "Technical Manager"
CALIBRATION_ENGINEER_GROUP = "Calibration Engineer"

USER_TYPE_TO_GROUP_NAME = {
    User.UserType.ADMIN: ADMIN_GROUP,
    User.UserType.TECHNICAL_MANAGER: TECHNICAL_MANAGER_GROUP,
    User.UserType.CALIBRATION_ENGINEER: CALIBRATION_ENGINEER_GROUP,
}

INITIAL_GROUPS = (
    ADMIN_GROUP,
    TECHNICAL_MANAGER_GROUP,
    CALIBRATION_ENGINEER_GROUP,
)

DEFAULT_MODULES = [
    {
        "code": "dashboard",
        "name": "Dashboard",
        "description": "Main dashboard summary and navigation overview.",
        "display_order": 1,
        "actions": [
            {
                "code": "view_dashboard",
                "name": "View Dashboard",
                "action_type": "view",
                "display_order": 1,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: True,
                    CALIBRATION_ENGINEER_GROUP: True,
                },
            },
        ],
    },
    {
        "code": "user_management",
        "name": "User Management",
        "description": "User registration and authenticated profile actions.",
        "display_order": 2,
        "actions": [
            {
                "code": "view_profile",
                "name": "View Profile",
                "action_type": "view",
                "display_order": 1,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: True,
                    CALIBRATION_ENGINEER_GROUP: True,
                },
            },
            {
                "code": "create_user",
                "name": "Create User",
                "action_type": "create",
                "display_order": 2,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "view_users",
                "name": "View Registered Users",
                "action_type": "view",
                "display_order": 3,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "update_user",
                "name": "Update User",
                "action_type": "update",
                "display_order": 4,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "activate_user",
                "name": "Activate User",
                "action_type": "activate",
                "display_order": 5,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "deactivate_user",
                "name": "Deactivate User",
                "action_type": "deactivate",
                "display_order": 6,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "delete_user",
                "name": "Delete User",
                "action_type": "delete",
                "display_order": 7,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "reset_user_password",
                "name": "Reset User Password",
                "action_type": "custom",
                "display_order": 8,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
        ],
    },
    {
        "code": "customer_master",
        "name": "Customer Master",
        "description": "Customer master records and billing/contact management.",
        "display_order": 3,
        "actions": [
            {
                "code": "view_customer",
                "name": "View Customers",
                "action_type": "view",
                "display_order": 1,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: True,
                    CALIBRATION_ENGINEER_GROUP: True,
                },
            },
            {
                "code": "create_customer",
                "name": "Create Customer",
                "action_type": "create",
                "display_order": 2,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "update_customer",
                "name": "Update Customer",
                "action_type": "update",
                "display_order": 3,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: True,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "delete_customer",
                "name": "Delete Customer",
                "action_type": "delete",
                "display_order": 4,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
        ],
    },
    {
        "code": "master_equipment",
        "name": "Master Equipment",
        "description": "Master and reference calibration equipment registry.",
        "display_order": 4,
        "actions": [
            {
                "code": "view_equipment",
                "name": "View Equipment",
                "action_type": "view",
                "display_order": 1,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: True,
                    CALIBRATION_ENGINEER_GROUP: True,
                },
            },
            {
                "code": "create_equipment",
                "name": "Create Equipment",
                "action_type": "create",
                "display_order": 2,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "update_equipment",
                "name": "Update Equipment",
                "action_type": "update",
                "display_order": 3,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: True,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "delete_equipment",
                "name": "Delete Equipment",
                "action_type": "delete",
                "display_order": 4,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "activate_equipment",
                "name": "Activate Equipment",
                "action_type": "activate",
                "display_order": 5,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "deactivate_equipment",
                "name": "Deactivate Equipment",
                "action_type": "deactivate",
                "display_order": 6,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
        ],
    },
    {
        "code": "work_orders",
        "name": "Work Orders",
        "description": "Work orders and associated work order equipment entries.",
        "display_order": 5,
        "actions": [
            {
                "code": "view_work_order",
                "name": "View Work Orders",
                "action_type": "view",
                "display_order": 1,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: True,
                    CALIBRATION_ENGINEER_GROUP: True,
                },
            },
            {
                "code": "create_work_order",
                "name": "Create Work Order",
                "action_type": "create",
                "display_order": 2,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "update_work_order",
                "name": "Update Work Order",
                "action_type": "update",
                "display_order": 3,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: True,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "delete_work_order",
                "name": "Delete Work Order",
                "action_type": "delete",
                "display_order": 4,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "view_equipment",
                "name": "View Work Order Equipment",
                "action_type": "view",
                "display_order": 5,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: True,
                    CALIBRATION_ENGINEER_GROUP: True,
                },
            },
            {
                "code": "add_equipment",
                "name": "Add Work Order Equipment",
                "action_type": "create",
                "display_order": 6,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "update_equipment",
                "name": "Update Work Order Equipment",
                "action_type": "update",
                "display_order": 7,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: True,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
            {
                "code": "delete_equipment",
                "name": "Delete Work Order Equipment",
                "action_type": "delete",
                "display_order": 8,
                "groups": {
                    ADMIN_GROUP: True,
                    TECHNICAL_MANAGER_GROUP: False,
                    CALIBRATION_ENGINEER_GROUP: False,
                },
            },
        ],
    },
]


def ensure_default_groups(group_model) -> dict[str, object]:
    """Idempotently ensure the initial Django Groups exist."""
    groups_by_name = {}
    for group_name in INITIAL_GROUPS:
        group_obj, _ = group_model.objects.get_or_create(name=group_name)
        groups_by_name[group_name] = group_obj
    return groups_by_name


def seed_default_permissions(
    group_model,
    app_module_model,
    app_action_model,
    group_perm_model,
    change_log_model=None,
):
    """Create missing groups, modules, actions, and permissions safely."""
    groups_by_name = ensure_default_groups(group_model)

    for module_spec in DEFAULT_MODULES:
        module_obj, _ = app_module_model.objects.get_or_create(
            code=module_spec["code"],
            defaults={
                "name": module_spec["name"],
                "description": module_spec["description"],
                "is_active": True,
                "display_order": module_spec["display_order"],
            },
        )
        for action_spec in module_spec["actions"]:
            action_obj, _ = app_action_model.objects.get_or_create(
                module=module_obj,
                code=action_spec["code"],
                defaults={
                    "name": action_spec["name"],
                    "description": "",
                    "action_type": action_spec["action_type"],
                    "is_active": True,
                    "display_order": action_spec["display_order"],
                },
            )
            for group_name, is_allowed in action_spec["groups"].items():
                group_obj = groups_by_name[group_name]
                perm_obj, created = group_perm_model.objects.get_or_create(
                    group=group_obj,
                    action=action_obj,
                    defaults={"is_allowed": is_allowed},
                )
                if created and change_log_model is not None:
                    change_log_model.objects.create(
                        group=group_obj,
                        action=action_obj,
                        old_is_allowed=None,
                        new_is_allowed=perm_obj.is_allowed,
                        changed_by=None,
                        reason="Initial permission seed",
                    )


def sync_existing_users_to_groups(user_model, group_model) -> list[tuple[int, str]]:
    """Map existing users from user_type to Django Groups idempotently."""
    groups_by_name = ensure_default_groups(group_model)
    unmapped_users: list[tuple[int, str]] = []

    for user in user_model.objects.all().iterator():
        group_name = USER_TYPE_TO_GROUP_NAME.get(user.user_type)
        if not group_name:
            unmapped_users.append((user.pk, str(user.user_type)))
            logger.warning(
                "user_group_sync_skipped user_id=%s unrecognized_user_type=%s",
                user.pk,
                user.user_type,
            )
            continue

        target_group = groups_by_name[group_name]
        if not user.groups.filter(pk=target_group.pk).exists():
            user.groups.add(target_group)

    return unmapped_users
