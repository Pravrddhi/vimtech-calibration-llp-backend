"""Reusable DRF permission classes delegating to the central permission service."""

from rest_framework.permissions import BasePermission

from .services import has_action_permission


def _is_password_change_pending(user, request) -> bool:
    """Return True if the user or the presented JWT still requires setup."""
    if getattr(user, "must_change_password", False):
        return True
    auth = getattr(request, "auth", None)
    return bool(auth is not None and auth.get("must_change_password") is True)


class IsActiveApplicationUser(BasePermission):
    """Require an active user whose mandatory password setup is complete."""

    message = "An active authenticated user is required."

    def has_permission(self, request, view):
        """Reject unauthenticated, inactive, or password-setup-pending users."""
        user = request.user
        if not user or not user.is_authenticated or not user.is_active:
            self.message = "An active authenticated user is required."
            return False
        if _is_password_change_pending(user, request):
            self.message = (
                "Password change is required before accessing this resource."
            )
            return False
        return True


class CanCompletePasswordChange(BasePermission):
    """Allow active users to complete password setup, blocking stale tokens."""

    message = "An active authenticated user is required."

    def has_permission(self, request, view):
        """Allow active users unless replaying an expired pre-setup token."""
        user = request.user
        if not user or not user.is_authenticated or not user.is_active:
            self.message = "An active authenticated user is required."
            return False
        auth = getattr(request, "auth", None)
        if (
            not getattr(user, "must_change_password", False)
            and auth is not None
            and auth.get("must_change_password") is True
        ):
            self.message = "A fresh token is required after password setup."
            return False
        return True


class HasAppActionPermission(BasePermission):
    """Enforce GroupActionPermission rules for a view's module and action."""

    message = "You do not have permission to perform this action."
    module_code: str | None = None
    action_code: str | None = None

    def __init__(
        self,
        module_code: str | None = None,
        action_code: str | None = None,
    ):
        """Optionally configure module_code and action_code on an instance."""
        if module_code is not None:
            self.module_code = module_code
        if action_code is not None:
            self.action_code = action_code

    @classmethod
    def for_action(cls, module_code: str, action_code: str):
        """Return a BasePermission subclass bound to module_code and action_code."""
        class_name = f"HasPermission_{module_code}_{action_code}"
        return type(
            class_name,
            (cls,),
            {
                "module_code": module_code,
                "action_code": action_code,
            },
        )

    def _resolve_target(self, request, view):
        """Resolve the (module_code, action_code) pair for this request."""
        if self.module_code and self.action_code:
            return self.module_code, self.action_code

        permission_module = getattr(view, "permission_module", None)
        get_action = getattr(view, "get_permission_action", None)
        if permission_module and callable(get_action):
            return permission_module, get_action()

        action_map = getattr(view, "app_action_map", None)
        if action_map is not None:
            view_action = getattr(view, "action", None) or request.method.lower()
            target = action_map.get(view_action)
            if target:
                return target

        return getattr(view, "required_app_permission", (None, None))

    def has_permission(self, request, view):
        """Check active status, completed password setup, and Group permission."""
        user = request.user
        if not user or not user.is_authenticated or not user.is_active:
            self.message = "An active authenticated user is required."
            return False

        if _is_password_change_pending(user, request):
            self.message = (
                "Password change is required before accessing this resource."
            )
            return False

        self.message = "You do not have permission to perform this action."
        module_code, action_code = self._resolve_target(request, view)
        if not module_code or not action_code:
            return False

        return has_action_permission(
            user,
            module_code,
            action_code,
            request=request,
        )
