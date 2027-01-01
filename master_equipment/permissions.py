"""Role-based permissions for master equipment APIs."""

from rest_framework.permissions import BasePermission

from accounts.models import User
from role_permissions.permissions import HasAppActionPermission


class IsActiveEquipmentUser(BasePermission):
    """Require an authenticated active application user."""

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active)


class CanManageEquipment(IsActiveEquipmentUser):
    """Allow equipment writes to admins and technical managers."""

    message = "Admin or Technical Manager access is required."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.user_type in {
            User.UserType.ADMIN,
            User.UserType.TECHNICAL_MANAGER,
        }


class CanManageEquipmentStatus(IsActiveEquipmentUser):
    """Allow status changes and deletion only to application admins."""

    message = "Application admin access is required."

    def has_permission(self, request, view):
        return (
            super().has_permission(request, view)
            and request.user.user_type == User.UserType.ADMIN
        )


class HasMasterEquipmentStatusPermission(HasAppActionPermission):
    """Check activate_equipment or deactivate_equipment based on payload."""

    def _resolve_target(self, request, view):
        """Map is_active=False to deactivate_equipment and otherwise activate."""
        if request.data.get("is_active") is False:
            return "master_equipment", "deactivate_equipment"
        return "master_equipment", "activate_equipment"
