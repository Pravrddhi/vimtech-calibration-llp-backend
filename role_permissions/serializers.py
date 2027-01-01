"""Serializers for exposing the authenticated user's effective permissions."""

from rest_framework import serializers


class PermissionUserSummarySerializer(serializers.Serializer):
    """Minimal authenticated user identity returned alongside permissions."""

    id = serializers.IntegerField()
    username = serializers.CharField()
    user_type = serializers.CharField()


class MyPermissionsResponseSerializer(serializers.Serializer):
    """OpenAPI schema serializer for GET /api/me/permissions/."""

    user = PermissionUserSummarySerializer()
    permissions = serializers.DictField(
        child=serializers.DictField(child=serializers.BooleanField())
    )
