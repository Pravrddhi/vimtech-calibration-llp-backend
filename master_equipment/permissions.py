"""Role-based permissions for master equipment APIs."""

from rest_framework.permissions import BasePermission

from accounts.models import User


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
