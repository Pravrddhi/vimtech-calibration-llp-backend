"""Validation and serialization for authentication and user management."""

import re
import secrets
import string

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers, status
from rest_framework.exceptions import APIException
from rest_framework.validators import UniqueValidator

from role_permissions.seed import ADMIN_GROUP

from .models import User, UserTypeConfig


PHONE_NUMBER_PATTERN = re.compile(r"^[0-9]{10}$")
TEMP_PASSWORD_SYMBOLS = "!@#$%^&*-_"
TEMP_PASSWORD_ALPHABET = (
    string.ascii_uppercase
    + string.ascii_lowercase
    + string.digits
    + TEMP_PASSWORD_SYMBOLS
)
FORBIDDEN_USER_UPDATE_FIELDS = (
    "groups",
    "is_staff",
    "is_superuser",
    "password",
    "must_change_password",
    "is_active",
)


def generate_temporary_password(user: User, length: int = 16) -> str:
    """Generate a cryptographically random password passing Django rules."""
    rng = secrets.SystemRandom()
    for _ in range(10):
        chars = [
            secrets.choice(string.ascii_uppercase),
            secrets.choice(string.ascii_lowercase),
            secrets.choice(string.digits),
            secrets.choice(TEMP_PASSWORD_SYMBOLS),
        ]
        chars.extend(
            secrets.choice(TEMP_PASSWORD_ALPHABET)
            for _ in range(max(length, 12) - 4)
        )
        rng.shuffle(chars)
        candidate = "".join(chars)
        try:
            validate_password(candidate, user=user)
            return candidate
        except DjangoValidationError:
            continue

    raise RuntimeError("Unable to generate a policy-compliant temporary password.")


class MissingRoleGroupError(APIException):
    """Controlled error raised when a required Django Group is missing."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = (
        "Configured role group does not exist. Contact an administrator."
    )
    default_code = "missing_role_group"


class UserSerializer(serializers.ModelSerializer):
    """Serialize user details without exposing sensitive password fields."""

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "phone_number",
            "user_type",
            "is_staff",
            "is_active",
            "must_change_password",
        )
        read_only_fields = fields


class AdminUserListSerializer(serializers.ModelSerializer):
    """Serialize registered users for the admin user-management table."""

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "phone_number",
            "user_type",
            "is_active",
            "must_change_password",
            "date_joined",
        )
        read_only_fields = fields


class AdminUserDetailSerializer(serializers.ModelSerializer):
    """Serialize detailed user fields without authentication secrets."""

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "phone_number",
            "user_type",
            "is_active",
            "must_change_password",
            "date_joined",
        )
        read_only_fields = fields


class LoginInputSerializer(serializers.Serializer):
    """Validate username and password submitted to the login endpoint."""

    username = serializers.CharField()
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )


class LoginResponseSerializer(serializers.Serializer):
    """Describe the successful login response including JWTs and setup flag."""

    message = serializers.CharField()
    user = UserSerializer()
    access = serializers.CharField()
    refresh = serializers.CharField()
    must_change_password = serializers.BooleanField()


class UserTypeOptionSerializer(serializers.ModelSerializer):
    """Serialize an active user type option for registration dropdowns."""

    class Meta:
        model = UserTypeConfig
        fields = ("code", "name")
        read_only_fields = fields


class UserTypesResponseSerializer(serializers.Serializer):
    """OpenAPI schema serializer for GET /api/users/user-types/."""

    user_types = UserTypeOptionSerializer(many=True)


class AdminUserCreateSerializer(serializers.Serializer):
    """Validate admin-only user registration with backend temporary password."""

    username = serializers.CharField(
        max_length=150,
        validators=[
            User.username_validator,
            UniqueValidator(queryset=User.objects.all()),
        ],
    )
    email = serializers.EmailField(required=True, allow_blank=False)
    phone_number = serializers.CharField(
        max_length=10,
        required=True,
        allow_blank=False,
    )
    user_type = serializers.CharField(required=True, allow_blank=False)

    def validate_email(self, value):
        """Normalize email and enforce case-insensitive uniqueness."""
        normalized = value.strip()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError(
                "A user with this email already exists."
            )
        return normalized

    def validate_phone_number(self, value):
        """Require a 10-digit numeric phone number string."""
        cleaned = value.strip()
        if not PHONE_NUMBER_PATTERN.fullmatch(cleaned):
            raise serializers.ValidationError(
                "Phone number must contain exactly 10 digits."
            )
        return cleaned

    def validate_user_type(self, value):
        """Validate user_type against active backend UserTypeConfig rows."""
        config = (
            UserTypeConfig.objects.select_related("group")
            .filter(code=value, is_active=True)
            .first()
        )
        if config is None:
            raise serializers.ValidationError(
                "Invalid or inactive user type."
            )
        self._user_type_config = config
        return value

    def create(self, validated_data):
        """Create user with generated temporary password and mapped Group."""
        user_type = validated_data["user_type"]
        config = getattr(self, "_user_type_config", None) or (
            UserTypeConfig.objects.select_related("group")
            .filter(code=user_type, is_active=True)
            .first()
        )
        if config is None:
            raise serializers.ValidationError(
                {"user_type": ["Invalid or inactive user type."]}
            )

        candidate_user = User(
            username=validated_data["username"],
            email=validated_data["email"],
            phone_number=validated_data["phone_number"],
            user_type=user_type,
        )
        temporary_password = generate_temporary_password(candidate_user)

        with transaction.atomic():
            user = User.objects.create_user(
                username=validated_data["username"],
                email=validated_data["email"],
                password=temporary_password,
                phone_number=validated_data["phone_number"],
                user_type=user_type,
                is_staff=False,
                is_superuser=False,
                must_change_password=True,
            )
            if config.group is None:
                raise MissingRoleGroupError()
            user.groups.add(config.group)

        self.temporary_password = temporary_password
        return user


class AdminUserCreateResponseSerializer(serializers.Serializer):
    """Describe the one-time response returned when an Admin creates a user."""

    message = serializers.CharField()
    user = UserSerializer()
    temporary_password = serializers.CharField()


class AdminUserUpdateSerializer(serializers.Serializer):
    """Validate partial updates to email, phone_number, and user_type."""

    email = serializers.EmailField(required=False, allow_blank=False)
    phone_number = serializers.CharField(
        max_length=10,
        required=False,
        allow_blank=False,
    )
    user_type = serializers.CharField(required=False, allow_blank=False)

    def validate_email(self, value):
        """Normalize email and enforce uniqueness excluding current user."""
        normalized = value.strip()
        if (
            User.objects.filter(email__iexact=normalized)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise serializers.ValidationError(
                "A user with this email already exists."
            )
        return normalized

    def validate_phone_number(self, value):
        """Require a 10-digit numeric phone number string."""
        cleaned = value.strip()
        if not PHONE_NUMBER_PATTERN.fullmatch(cleaned):
            raise serializers.ValidationError(
                "Phone number must contain exactly 10 digits."
            )
        return cleaned

    def validate_user_type(self, value):
        """Validate user_type against active backend UserTypeConfig rows."""
        config = (
            UserTypeConfig.objects.select_related("group")
            .filter(code=value, is_active=True)
            .first()
        )
        if config is None:
            raise serializers.ValidationError(
                "Invalid or inactive user type."
            )
        self._user_type_config = config
        return value

    def validate(self, attrs):
        """Reject forbidden privilege fields and protect last active Admin."""
        forbidden = {
            field: "This field cannot be modified directly."
            for field in FORBIDDEN_USER_UPDATE_FIELDS
            if field in self.initial_data
        }
        if forbidden:
            raise serializers.ValidationError(forbidden)

        new_user_type = attrs.get("user_type")
        if new_user_type and new_user_type != self.instance.user_type:
            config = getattr(self, "_user_type_config", None)
            if config is None or config.group is None:
                raise MissingRoleGroupError()
            if (
                self.instance.is_active
                and self.instance.groups.filter(name=ADMIN_GROUP).exists()
                and config.group.name != ADMIN_GROUP
                and User.objects.filter(
                    is_active=True,
                    groups__name=ADMIN_GROUP,
                )
                .distinct()
                .count()
                <= 1
            ):
                raise serializers.ValidationError(
                    {
                        "user_type": (
                            "Cannot remove the last active Admin from the "
                            "Admin group."
                        )
                    }
                )

        return attrs


class AdminUserUpdateSummarySerializer(serializers.ModelSerializer):
    """Serialize updated user fields returned by PATCH /api/users/{id}/."""

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "phone_number",
            "user_type",
            "is_active",
        )
        read_only_fields = fields


class AdminUserUpdateResponseSerializer(serializers.Serializer):
    """OpenAPI schema serializer for PATCH /api/users/{id}/."""

    message = serializers.CharField()
    user = AdminUserUpdateSummarySerializer()


class UserStatusSummarySerializer(serializers.Serializer):
    """Serialize id and is_active for activate/deactivate responses."""

    id = serializers.IntegerField()
    is_active = serializers.BooleanField()


class UserStatusResponseSerializer(serializers.Serializer):
    """OpenAPI schema serializer for activate/deactivate responses."""

    message = serializers.CharField()
    user = UserStatusSummarySerializer()


class AdminUserResetPasswordSummarySerializer(serializers.Serializer):
    """Serialize user summary returned after admin password reset."""

    id = serializers.IntegerField()
    username = serializers.CharField()
    must_change_password = serializers.BooleanField()


class AdminUserResetPasswordResponseSerializer(serializers.Serializer):
    """OpenAPI schema serializer for POST /api/users/{id}/reset-password/."""

    message = serializers.CharField()
    user = AdminUserResetPasswordSummarySerializer()
    temporary_password = serializers.CharField()


class UsernameAvailabilitySerializer(serializers.Serializer):
    """Validate the username query parameter for the availability API."""

    username = serializers.CharField(max_length=150, trim_whitespace=True)


class AccountPasswordSetupSerializer(serializers.Serializer):
    """Validate new_password and confirm_password for first-login setup."""

    new_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )
    confirm_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )

    def validate(self, attrs):
        """Verify matching confirmation and enforce Django password validators."""
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {"confirm_password": "Passwords do not match."}
            )

        user = self.context["request"].user
        if user.check_password(attrs["new_password"]):
            raise serializers.ValidationError(
                {
                    "new_password": (
                        "The new password must be different from your current "
                        "password."
                    )
                }
            )

        try:
            validate_password(attrs["new_password"], user=user)
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                {"new_password": error.messages}
            ) from error

        return attrs


class AccountPasswordSetupResponseSerializer(serializers.Serializer):
    """Describe the response after completing mandatory password setup."""

    message = serializers.CharField()
    must_change_password = serializers.BooleanField()
    access = serializers.CharField()
    refresh = serializers.CharField()


class ChangePasswordSerializer(serializers.Serializer):
    """Validate a user's current password and proposed replacement."""

    current_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )
    new_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )

    def validate(self, attrs):
        """Verify the current password and enforce the password policy."""
        user = self.context["request"].user
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError(
                {"current_password": "The current password is incorrect."}
            )
        if attrs["current_password"] == attrs["new_password"]:
            raise serializers.ValidationError(
                {"new_password": "The new password must be different."}
            )

        try:
            validate_password(attrs["new_password"], user=user)
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                {"new_password": error.messages}
            ) from error

        return attrs
