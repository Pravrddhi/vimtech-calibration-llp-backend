"""JWT authentication backend enforcing per-user token_version."""

from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed


class VersionedJWTAuthentication(JWTAuthentication):
    """Reject access tokens issued before password reset or deactivation."""

    def get_user(self, validated_token):
        """Return active user only when token_version matches DB state."""
        user = super().get_user(validated_token)
        token_version = validated_token.get("token_version")
        if token_version is not None and token_version != user.token_version:
            raise AuthenticationFailed(
                "Session is no longer valid. Please log in again.",
                code="token_version_mismatch",
            )
        return user


class VersionedJWTAuthenticationScheme(OpenApiAuthenticationExtension):
    """Register VersionedJWTAuthentication as Bearer JWT in OpenAPI."""

    target_class = "accounts.authentication.VersionedJWTAuthentication"
    name = "jwtAuth"

    def get_security_definition(self, auto_schema):
        """Return standard HTTP Bearer JWT security definition."""
        return {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
        }
