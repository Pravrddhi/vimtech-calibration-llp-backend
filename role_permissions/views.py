"""API views for retrieving the authenticated user's effective permissions."""

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import IsActiveApplicationUser
from .serializers import MyPermissionsResponseSerializer
from .services import get_effective_permissions_map


class MyPermissionsView(APIView):
    """Return effective module and action permissions for the current user."""

    permission_classes = [IsAuthenticated, IsActiveApplicationUser]

    @extend_schema(
        responses={
            200: MyPermissionsResponseSerializer,
            401: OpenApiResponse(description="Authentication is required."),
            403: OpenApiResponse(description="Active user account required."),
        },
        description=(
            "Return all active application modules and actions with boolean "
            "flags resolved from the authenticated user's Django Group "
            "memberships."
        ),
    )
    def get(self, request):
        """Return user summary and effective permissions map."""
        permissions = get_effective_permissions_map(
            request.user,
            request=request,
        )
        return Response(
            {
                "user": {
                    "id": request.user.pk,
                    "username": request.user.username,
                    "user_type": request.user.user_type,
                },
                "permissions": permissions,
            },
            status=status.HTTP_200_OK,
        )
