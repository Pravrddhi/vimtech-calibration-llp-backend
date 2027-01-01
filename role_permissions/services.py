"""Centralized service for resolving Group-backed module/action permissions."""

from .models import AppAction, AppModule, GroupActionPermission


def get_effective_permissions_map(
    user,
    request=None,
) -> dict[str, dict[str, bool]]:
    """Resolve active modules and actions for the authenticated user's groups.

    Uses only Django Group membership (union of allows) and omits inactive
    modules or actions. Caches on the request object for intra-request reuse.
    """
    if (
        not user
        or not user.is_authenticated
        or not user.is_active
        or getattr(user, "must_change_password", False)
    ):
        return {}

    if request is not None:
        cached = getattr(request, "_effective_permissions_cache", None)
        if cached is not None and cached[0] == user.pk:
            return cached[1]

    group_ids = list(user.groups.values_list("id", flat=True))
    modules = list(
        AppModule.objects.filter(is_active=True).order_by("display_order", "id")
    )
    active_actions = list(
        AppAction.objects.filter(is_active=True, module__is_active=True)
        .select_related("module")
        .order_by("module__display_order", "display_order", "id")
    )

    if group_ids:
        allowed_action_ids = set(
            GroupActionPermission.objects.filter(
                group_id__in=group_ids,
                is_allowed=True,
                action__is_active=True,
                action__module__is_active=True,
            ).values_list("action_id", flat=True)
        )
    else:
        allowed_action_ids = set()

    matrix: dict[str, dict[str, bool]] = {
        module.code: {} for module in modules
    }
    for action in active_actions:
        matrix.setdefault(action.module.code, {})[action.code] = (
            action.pk in allowed_action_ids
        )

    if request is not None:
        request._effective_permissions_cache = (user.pk, matrix)

    return matrix


def has_action_permission(
    user,
    module_code: str,
    action_code: str,
    request=None,
) -> bool:
    """Return True only if at least one of the user's groups allows the action."""
    if (
        not user
        or not user.is_authenticated
        or not user.is_active
        or getattr(user, "must_change_password", False)
    ):
        return False
    if not module_code or not action_code:
        return False

    matrix = get_effective_permissions_map(user, request=request)
    return bool(matrix.get(module_code, {}).get(action_code, False))
