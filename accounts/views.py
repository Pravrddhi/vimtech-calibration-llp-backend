"""Views for authentication, user registration, and admin user management."""

import logging

from django.contrib.auth import authenticate, update_session_auth_hash
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)
from rest_framework_simplejwt.tokens import RefreshToken

from role_permissions.permissions import (
    CanCompletePasswordChange,
    HasAppActionPermission,
)
from role_permissions.seed import ADMIN_GROUP

from .models import User, UserManagementAuditLog, UserTypeConfig
from .pagination import UserPagination
from .serializers import (
    AccountPasswordSetupResponseSerializer,
    AccountPasswordSetupSerializer,
    AdminUserCreateResponseSerializer,
    AdminUserCreateSerializer,
    AdminUserDetailSerializer,
    AdminUserListSerializer,
    AdminUserResetPasswordResponseSerializer,
    AdminUserUpdateResponseSerializer,
    AdminUserUpdateSerializer,
    AdminUserUpdateSummarySerializer,
    ChangePasswordSerializer,
    LoginInputSerializer,
    LoginResponseSerializer,
    MissingRoleGroupError,
    UsernameAvailabilitySerializer,
    UserSerializer,
    UserStatusResponseSerializer,
    UserTypeOptionSerializer,
    UserTypesResponseSerializer,
    generate_temporary_password,
)

logger = logging.getLogger(__name__)


def _issue_jwt_pair(user: User) -> tuple[str, str]:
    """Generate signed access and refresh tokens with session version."""
    refresh = RefreshToken.for_user(user)
    refresh["user_type"] = user.user_type
    refresh["username"] = user.username
    refresh["token_version"] = user.token_version
    if user.must_change_password:
        refresh["must_change_password"] = True
    return str(refresh.access_token), str(refresh)


def _revoke_refresh_tokens(user: User) -> None:
    """Blacklist every outstanding refresh token issued to the user."""
    for outstanding_token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=outstanding_token)


def _record_user_audit(
    *,
    performed_by: User | None,
    target_user: User | None,
    action: str,
    old_value: dict | None = None,
    new_value: dict | None = None,
    target_id: int | None = None,
    target_username: str | None = None,
) -> None:
    """Create a secret-free UserManagementAuditLog record."""
    UserManagementAuditLog.objects.create(
        performed_by=performed_by,
        target_user=target_user,
        target_user_id_snapshot=(
            target_id if target_id is not None else getattr(target_user, "pk", None)
        ),
        target_username_snapshot=(
            target_username
            if target_username is not None
            else getattr(target_user, "username", "")
        ),
        action=action,
        old_value=old_value,
        new_value=new_value,
    )


def _is_last_active_admin(user: User) -> bool:
    """Return True if user is the only active member of the Admin group."""
    if not user.is_active or not user.groups.filter(name=ADMIN_GROUP).exists():
        return False
    return (
        User.objects.filter(is_active=True, groups__name=ADMIN_GROUP)
        .distinct()
        .count()
        <= 1
    )


def _has_business_or_audit_references(user: User) -> bool:
    """Check whether deleting user would impact historical business records."""
    relation_names = (
        "created_customers",
        "updated_customers",
        "created_master_equipment",
        "updated_master_equipment",
        "created_work_orders",
        "updated_work_orders",
        "created_work_order_equipment",
        "updated_work_order_equipment",
        "updated_group_permissions",
        "permission_change_logs",
    )
    return any(
        getattr(user, rel).exists()
        for rel in relation_names
        if hasattr(user, rel)
    )


class LoginView(APIView):
    """Authenticate a user and return a refresh/access token pair."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(
        request=LoginInputSerializer,
        responses={
            200: LoginResponseSerializer,
            400: OpenApiResponse(description="Invalid request data."),
            401: OpenApiResponse(description="Invalid username or password."),
        },
        description="Authenticate with username and password to receive JWTs.",
    )
    def post(self, request):
        """Validate credentials and return user details with signed JWTs."""
        serializer = LoginInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = authenticate(
            request=request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None:
            logger.warning("authentication_failed event=login")
            return Response(
                {"detail": "Invalid username or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        logger.info(
            "authentication_succeeded event=login user_id=%s",
            user.pk,
        )
        access_token, refresh_token = _issue_jwt_pair(user)

        return Response(
            {
                "message": "Login successful.",
                "user": UserSerializer(user).data,
                "access": access_token,
                "refresh": refresh_token,
                "must_change_password": user.must_change_password,
            },
            status=status.HTTP_200_OK,
        )


class AvailableUserTypesView(APIView):
    """Return active registration user types ordered by backend config."""

    permission_classes = [
        IsAuthenticated,
        HasAppActionPermission.for_action("user_management", "create_user"),
    ]

    @extend_schema(
        responses={
            200: UserTypesResponseSerializer,
            401: OpenApiResponse(description="Authentication is required."),
            403: OpenApiResponse(
                description="user_management.create_user permission required."
            ),
        },
        description=(
            "Return active registration user types ordered by sort_order."
        ),
    )
    def get(self, request):
        """Return ordered active user types without exposing group internals."""
        user_types = UserTypeConfig.objects.filter(is_active=True).order_by(
            "sort_order", "id"
        )
        return Response(
            {
                "user_types": UserTypeOptionSerializer(
                    user_types, many=True
                ).data
            },
            status=status.HTTP_200_OK,
        )


class AdminUserCreateView(APIView):
    """List registered users and create accounts with temporary passwords."""

    throttle_scope = "user_create"

    def get_permissions(self):
        """Require view_users for GET and create_user for POST."""
        if self.request.method == "GET":
            return [
                IsAuthenticated(),
                HasAppActionPermission.for_action(
                    "user_management", "view_users"
                )(),
            ]
        return [
            IsAuthenticated(),
            HasAppActionPermission.for_action(
                "user_management", "create_user"
            )(),
        ]

    def get_throttles(self):
        """Apply user_create rate limiting only on POST creation requests."""
        if self.request.method == "POST":
            return [ScopedRateThrottle()]
        return []

    @extend_schema(
        parameters=[
            OpenApiParameter(name="search", type=str, required=False),
            OpenApiParameter(name="user_type", type=str, required=False),
            OpenApiParameter(name="is_active", type=str, required=False),
            OpenApiParameter(name="page", type=int, required=False),
            OpenApiParameter(name="page_size", type=int, required=False),
        ],
        responses={
            200: AdminUserListSerializer(many=True),
            401: OpenApiResponse(description="Authentication is required."),
            403: OpenApiResponse(
                description="user_management.view_users permission required."
            ),
        },
        description="List registered users with search, filtering, and pagination.",
    )
    def get(self, request):
        """Return paginated registered users filtered by query params."""
        queryset = User.objects.all().order_by("-date_joined", "-id")

        search = (request.query_params.get("search") or "").strip()
        if search:
            queryset = queryset.filter(
                Q(username__icontains=search)
                | Q(email__icontains=search)
                | Q(phone_number__icontains=search)
            )

        user_type = (request.query_params.get("user_type") or "").strip()
        if user_type:
            queryset = queryset.filter(user_type=user_type)

        active_param = request.query_params.get("is_active")
        if active_param is not None:
            active_normalized = active_param.lower()
            if active_normalized not in {"true", "false", "all"}:
                raise ValidationError(
                    {"is_active": "Use 'true', 'false', or 'all'."}
                )
            if active_normalized != "all":
                queryset = queryset.filter(
                    is_active=(active_normalized == "true")
                )

        paginator = UserPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = AdminUserListSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    @extend_schema(
        request=AdminUserCreateSerializer,
        responses={
            201: AdminUserCreateResponseSerializer,
            400: OpenApiResponse(description="Invalid user registration data."),
            401: OpenApiResponse(description="Authentication is required."),
            403: OpenApiResponse(
                description="user_management.create_user permission required."
            ),
        },
        description=(
            "Create an account with username, email, phone_number, and "
            "user_type. Generates a secure one-time temporary password, sets "
            "must_change_password=true, and assigns the mapped Django Group."
        ),
    )
    def post(self, request):
        """Create a new user and return the one-time temporary password."""
        serializer = AdminUserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            user = serializer.save()
            _record_user_audit(
                performed_by=request.user,
                target_user=user,
                action=UserManagementAuditLog.Action.CREATE,
                old_value=None,
                new_value={
                    "username": user.username,
                    "email": user.email,
                    "phone_number": user.phone_number,
                    "user_type": user.user_type,
                    "is_active": user.is_active,
                    "must_change_password": user.must_change_password,
                },
            )

        logger.info(
            "user_created actor_id=%s user_id=%s user_type=%s",
            request.user.pk,
            user.pk,
            user.user_type,
        )
        return Response(
            {
                "message": "User created successfully.",
                "user": UserSerializer(user).data,
                "temporary_password": serializer.temporary_password,
            },
            status=status.HTTP_201_CREATED,
        )


class AdminUserDetailView(APIView):
    """Retrieve, update, or delete an existing user account."""

    def get_permissions(self):
        """Enforce method-specific centralized user_management permissions."""
        action_by_method = {
            "GET": "view_users",
            "PATCH": "update_user",
            "DELETE": "delete_user",
        }
        action_code = action_by_method.get(self.request.method, "view_users")
        return [
            IsAuthenticated(),
            HasAppActionPermission.for_action("user_management", action_code)(),
        ]

    @extend_schema(
        responses={
            200: AdminUserDetailSerializer,
            401: OpenApiResponse(description="Authentication is required."),
            403: OpenApiResponse(
                description="user_management.view_users permission required."
            ),
            404: OpenApiResponse(description="User not found."),
        },
        description="Retrieve details for a selected user account.",
    )
    def get(self, request, pk: int):
        """Return safe profile details for the requested user."""
        target_user = get_object_or_404(User, pk=pk)
        return Response(
            AdminUserDetailSerializer(target_user).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=AdminUserUpdateSerializer,
        responses={
            200: AdminUserUpdateResponseSerializer,
            400: OpenApiResponse(description="Invalid update payload."),
            401: OpenApiResponse(description="Authentication is required."),
            403: OpenApiResponse(
                description="user_management.update_user permission required."
            ),
            404: OpenApiResponse(description="User not found."),
        },
        description=(
            "Update email, phone_number, or user_type and synchronize Django "
            "Group membership atomically."
        ),
    )
    def patch(self, request, pk: int):
        """Update user attributes and synchronize role Group transactionally."""
        with transaction.atomic():
            target_user = get_object_or_404(
                User.objects.select_for_update(),
                pk=pk,
            )
            serializer = AdminUserUpdateSerializer(
                instance=target_user,
                data=request.data,
                partial=True,
            )
            serializer.is_valid(raise_exception=True)
            validated = serializer.validated_data

            old_snapshot = {}
            new_snapshot = {}
            update_fields = []

            for field_name in ("email", "phone_number"):
                if field_name in validated:
                    old_val = getattr(target_user, field_name)
                    new_val = validated[field_name]
                    if old_val != new_val:
                        old_snapshot[field_name] = old_val
                        new_snapshot[field_name] = new_val
                        setattr(target_user, field_name, new_val)
                        update_fields.append(field_name)

            if "user_type" in validated:
                new_type = validated["user_type"]
                if new_type != target_user.user_type:
                    old_snapshot["user_type"] = target_user.user_type
                    new_snapshot["user_type"] = new_type

                    new_config = (
                        UserTypeConfig.objects.select_related("group")
                        .filter(code=new_type, is_active=True)
                        .first()
                    )
                    if new_config is None or new_config.group is None:
                        raise MissingRoleGroupError()

                    role_group_ids = set(
                        UserTypeConfig.objects.exclude(group__isnull=True)
                        .values_list("group_id", flat=True)
                    )
                    old_role_groups = list(
                        target_user.groups.filter(id__in=role_group_ids)
                        .exclude(pk=new_config.group_id)
                        .values_list("name", flat=True)
                    )
                    if old_role_groups:
                        old_snapshot["groups"] = old_role_groups
                        target_user.groups.remove(
                            *(role_group_ids - {new_config.group_id})
                        )

                    target_user.groups.add(new_config.group)
                    new_snapshot["groups"] = [new_config.group.name]
                    target_user.user_type = new_type
                    update_fields.append("user_type")

            if update_fields:
                target_user.save(update_fields=update_fields)
                _record_user_audit(
                    performed_by=request.user,
                    target_user=target_user,
                    action=UserManagementAuditLog.Action.UPDATE,
                    old_value=old_snapshot,
                    new_value=new_snapshot,
                )

        return Response(
            {
                "message": "User updated successfully.",
                "user": AdminUserUpdateSummarySerializer(target_user).data,
            },
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        responses={
            200: OpenApiResponse(
                response={
                    "type": "object",
                    "properties": {"message": {"type": "string"}},
                    "required": ["message"],
                },
                description="User deleted or soft-deactivated.",
            ),
            400: OpenApiResponse(
                description="Self-deletion or last active Admin protection."
            ),
            401: OpenApiResponse(description="Authentication is required."),
            403: OpenApiResponse(
                description="user_management.delete_user permission required."
            ),
            404: OpenApiResponse(description="User not found."),
        },
        description=(
            "Delete a user account when no historical business references exist, "
            "or deactivate to preserve historical calibration records."
        ),
    )
    def delete(self, request, pk: int):
        """Safely delete or soft-deactivate a user with audit logging."""
        with transaction.atomic():
            target_user = get_object_or_404(
                User.objects.select_for_update(),
                pk=pk,
            )
            if target_user.pk == request.user.pk:
                return Response(
                    {"detail": "You cannot delete your own account."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if _is_last_active_admin(target_user):
                return Response(
                    {"detail": "Cannot delete the last active Admin account."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            target_id = target_user.pk
            target_username = target_user.username
            old_snapshot = {
                "username": target_user.username,
                "email": target_user.email,
                "phone_number": target_user.phone_number,
                "user_type": target_user.user_type,
                "is_active": target_user.is_active,
            }

            if _has_business_or_audit_references(target_user):
                target_user.is_active = False
                target_user.token_version += 1
                target_user.save(update_fields=["is_active", "token_version"])
                _revoke_refresh_tokens(target_user)
                _record_user_audit(
                    performed_by=request.user,
                    target_user=target_user,
                    action=UserManagementAuditLog.Action.DELETE,
                    old_value=old_snapshot,
                    new_value={"is_active": False, "soft_deleted": True},
                )
                return Response(
                    {
                        "message": (
                            "User deactivated to preserve historical business "
                            "records."
                        )
                    },
                    status=status.HTTP_200_OK,
                )

            _revoke_refresh_tokens(target_user)
            target_user.delete()
            _record_user_audit(
                performed_by=request.user,
                target_user=None,
                action=UserManagementAuditLog.Action.DELETE,
                old_value=old_snapshot,
                new_value=None,
                target_id=target_id,
                target_username=target_username,
            )

        return Response(
            {"message": "User deleted successfully."},
            status=status.HTTP_200_OK,
        )


class AdminUserActivateView(APIView):
    """Activate an inactive user account."""

    permission_classes = [
        IsAuthenticated,
        HasAppActionPermission.for_action("user_management", "activate_user"),
    ]

    @extend_schema(
        request=None,
        responses={
            200: UserStatusResponseSerializer,
            401: OpenApiResponse(description="Authentication is required."),
            403: OpenApiResponse(
                description="user_management.activate_user permission required."
            ),
            404: OpenApiResponse(description="User not found."),
        },
        description="Activate a user account (idempotent if already active).",
    )
    def patch(self, request, pk: int):
        """Set is_active=True and record an audit log when state changes."""
        with transaction.atomic():
            target_user = get_object_or_404(
                User.objects.select_for_update(),
                pk=pk,
            )
            if target_user.is_active:
                return Response(
                    {
                        "message": "User is already active.",
                        "user": {"id": target_user.pk, "is_active": True},
                    },
                    status=status.HTTP_200_OK,
                )

            target_user.is_active = True
            target_user.save(update_fields=["is_active"])
            _record_user_audit(
                performed_by=request.user,
                target_user=target_user,
                action=UserManagementAuditLog.Action.ACTIVATE,
                old_value={"is_active": False},
                new_value={"is_active": True},
            )

        return Response(
            {
                "message": "User activated successfully.",
                "user": {"id": target_user.pk, "is_active": True},
            },
            status=status.HTTP_200_OK,
        )


class AdminUserDeactivateView(APIView):
    """Deactivate a user account and revoke active tokens."""

    permission_classes = [
        IsAuthenticated,
        HasAppActionPermission.for_action("user_management", "deactivate_user"),
    ]

    @extend_schema(
        request=None,
        responses={
            200: UserStatusResponseSerializer,
            400: OpenApiResponse(
                description="Self-deactivation or last active Admin error."
            ),
            401: OpenApiResponse(description="Authentication is required."),
            403: OpenApiResponse(
                description="user_management.deactivate_user permission required."
            ),
            404: OpenApiResponse(description="User not found."),
        },
        description="Deactivate a user account and revoke outstanding tokens.",
    )
    def patch(self, request, pk: int):
        """Set is_active=False, bump token_version, and revoke tokens."""
        with transaction.atomic():
            target_user = get_object_or_404(
                User.objects.select_for_update(),
                pk=pk,
            )
            if target_user.pk == request.user.pk:
                return Response(
                    {"detail": "You cannot deactivate your own account."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if _is_last_active_admin(target_user):
                return Response(
                    {
                        "detail": (
                            "Cannot deactivate the last active Admin account."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not target_user.is_active:
                return Response(
                    {
                        "message": "User is already inactive.",
                        "user": {"id": target_user.pk, "is_active": False},
                    },
                    status=status.HTTP_200_OK,
                )

            target_user.is_active = False
            target_user.token_version += 1
            target_user.save(update_fields=["is_active", "token_version"])
            _revoke_refresh_tokens(target_user)
            _record_user_audit(
                performed_by=request.user,
                target_user=target_user,
                action=UserManagementAuditLog.Action.DEACTIVATE,
                old_value={"is_active": True},
                new_value={"is_active": False},
            )

        return Response(
            {
                "message": "User deactivated successfully.",
                "user": {"id": target_user.pk, "is_active": False},
            },
            status=status.HTTP_200_OK,
        )


class AdminUserResetPasswordView(APIView):
    """Reset another user's password to a one-time temporary password."""

    permission_classes = [
        IsAuthenticated,
        HasAppActionPermission.for_action(
            "user_management", "reset_user_password"
        ),
    ]

    @extend_schema(
        request=None,
        responses={
            200: AdminUserResetPasswordResponseSerializer,
            401: OpenApiResponse(description="Authentication is required."),
            403: OpenApiResponse(
                description=(
                    "user_management.reset_user_password permission required."
                )
            ),
            404: OpenApiResponse(description="User not found."),
        },
        description=(
            "Generate a one-time temporary password for a user, set "
            "must_change_password=true, and invalidate all existing sessions."
        ),
    )
    def post(self, request, pk: int):
        """Reset password, bump token_version, blacklist tokens, audit."""
        with transaction.atomic():
            target_user = get_object_or_404(
                User.objects.select_for_update(),
                pk=pk,
            )
            previous_flag = target_user.must_change_password
            temporary_password = generate_temporary_password(target_user)
            target_user.set_password(temporary_password)
            target_user.must_change_password = True
            target_user.token_version += 1
            target_user.save(
                update_fields=[
                    "password",
                    "must_change_password",
                    "token_version",
                ]
            )
            _revoke_refresh_tokens(target_user)
            _record_user_audit(
                performed_by=request.user,
                target_user=target_user,
                action=UserManagementAuditLog.Action.RESET_PASSWORD,
                old_value={"must_change_password": previous_flag},
                new_value={"must_change_password": True},
            )

        logger.info(
            "user_password_reset actor_id=%s target_user_id=%s",
            request.user.pk,
            target_user.pk,
        )
        return Response(
            {
                "message": "User password reset successfully.",
                "user": {
                    "id": target_user.pk,
                    "username": target_user.username,
                    "must_change_password": True,
                },
                "temporary_password": temporary_password,
            },
            status=status.HTTP_200_OK,
        )


class UsernameAvailabilityView(APIView):
    """Check username availability for authorized account administrators."""

    permission_classes = [
        IsAuthenticated,
        HasAppActionPermission.for_action("user_management", "create_user"),
    ]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "username_check"

    @extend_schema(
        parameters=[UsernameAvailabilitySerializer],
        responses={
            200: OpenApiResponse(
                response={
                    "type": "object",
                    "properties": {
                        "username": {"type": "string"},
                        "available": {"type": "boolean"},
                    },
                    "required": ["username", "available"],
                },
                description="Username availability result.",
            ),
            400: OpenApiResponse(description="A valid username is required."),
            401: OpenApiResponse(description="Authentication is required."),
            403: OpenApiResponse(
                description="user_management.create_user permission required."
            ),
        },
        description=(
            "Check whether a username can be used when creating an account."
        ),
    )
    def get(self, request):
        """Return whether the supplied username is currently available."""
        serializer = UsernameAvailabilitySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        username = serializer.validated_data["username"]
        available = not User.objects.filter(username=username).exists()
        return Response(
            {"username": username, "available": available},
            status=status.HTTP_200_OK,
        )


class UserDetailsView(APIView):
    """Return details for only the authenticated user."""

    permission_classes = [
        IsAuthenticated,
        HasAppActionPermission.for_action("user_management", "view_profile"),
    ]

    @extend_schema(
        responses=UserSerializer,
        description="Return the profile for the authenticated user.",
    )
    def get(self, request):
        """Serialize the authenticated user's profile."""
        return Response(
            UserSerializer(request.user).data,
            status=status.HTTP_200_OK,
        )


class AccountPasswordSetupView(APIView):
    """Complete mandatory first-login password setup and rotate JWT tokens."""

    permission_classes = [IsAuthenticated, CanCompletePasswordChange]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_change"

    @extend_schema(
        request=AccountPasswordSetupSerializer,
        responses={
            200: AccountPasswordSetupResponseSerializer,
            400: OpenApiResponse(
                description="New password or confirmation is invalid."
            ),
            401: OpenApiResponse(description="Authentication is required."),
            403: OpenApiResponse(
                description="Account inactive or stale pre-setup token."
            ),
        },
        description=(
            "Set a permanent password for an authenticated user, clear "
            "must_change_password, revoke prior refresh tokens, and issue "
            "a fresh JWT pair."
        ),
    )
    def post(self, request):
        """Set the new password, clear must_change_password, and issue JWTs."""
        serializer = AccountPasswordSetupSerializer(
            data=request.data,
            context={"request": request},
        )
        try:
            serializer.is_valid(raise_exception=True)
        except serializers.ValidationError:
            logger.warning(
                "password_setup_failed user_id=%s",
                request.user.pk,
            )
            raise

        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.must_change_password = False
        user.token_version += 1
        with transaction.atomic():
            user.save(
                update_fields=[
                    "password",
                    "must_change_password",
                    "token_version",
                ]
            )
            update_session_auth_hash(request, user)
            _revoke_refresh_tokens(user)

        access_token, refresh_token = _issue_jwt_pair(user)
        logger.info("password_setup_completed user_id=%s", user.pk)
        return Response(
            {
                "message": "Password updated successfully.",
                "must_change_password": False,
                "access": access_token,
                "refresh": refresh_token,
            },
            status=status.HTTP_200_OK,
        )


class ChangePasswordView(APIView):
    """Change the authenticated user's password and revoke refresh tokens."""

    permission_classes = [IsAuthenticated, CanCompletePasswordChange]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_change"

    @extend_schema(
        request=ChangePasswordSerializer,
        responses={
            200: OpenApiResponse(description="Password updated successfully."),
            400: OpenApiResponse(
                description="Current password or new password is invalid."
            ),
            401: OpenApiResponse(description="Authentication is required."),
        },
        description=(
            "Change the authenticated user's password. Outstanding refresh "
            "tokens are blacklisted; current access tokens expire normally."
        ),
    )
    def post(self, request):
        """Verify the current password and store a validated new password."""
        serializer = ChangePasswordSerializer(
            data=request.data,
            context={"request": request},
        )
        try:
            serializer.is_valid(raise_exception=True)
        except serializers.ValidationError:
            logger.warning(
                "password_change_failed user_id=%s",
                request.user.pk,
            )
            raise

        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.must_change_password = False
        user.token_version += 1
        with transaction.atomic():
            user.save(
                update_fields=[
                    "password",
                    "must_change_password",
                    "token_version",
                ]
            )
            update_session_auth_hash(request, user)
            _revoke_refresh_tokens(user)

        logger.info("password_changed user_id=%s", user.pk)
        return Response(
            {"message": "Password updated successfully."},
            status=status.HTTP_200_OK,
        )
