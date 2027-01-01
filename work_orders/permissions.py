"""Role-based permissions for work order and work order equipment APIs."""

from rest_framework.permissions import BasePermission

from accounts.models import User


class IsActiveWorkOrderUser(BasePermission):
    """Require an authenticated, active application user."""

    message = "An active authenticated user is required."

    def has_permission(self, request, view):
        """Reject inactive users independently of staff status."""
        user = request.user
        return bool(user and user.is_authenticated and user.is_active)


class CanManageWorkOrders(IsActiveWorkOrderUser):
    """Allow work order and equipment writes to admins and technical managers."""

    message = "Admin or Technical Manager access is required."

    def has_permission(self, request, view):
        """Check the application role rather than Django staff status."""
        return super().has_permission(request, view) and request.user.user_type in {
            User.UserType.ADMIN,
            User.UserType.TECHNICAL_MANAGER,
        }


class CanDeleteWorkOrders(IsActiveWorkOrderUser):
    """Allow soft deletion of work orders and equipment entries to admins only."""

    message = "Application admin access is required."

    def has_permission(self, request, view):
        """Check the application admin role."""
        return (
            super().has_permission(request, view)
            and request.user.user_type == User.UserType.ADMIN
        )
