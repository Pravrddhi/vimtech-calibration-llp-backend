"""Views for the customer master API."""

from rest_framework import filters, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from role_permissions.permissions import HasAppActionPermission

from .models import Customer
from .pagination import CustomerPagination
from .serializers import CustomerSerializer


class CustomerViewSet(viewsets.ModelViewSet):
    """List and manage customer records under role-based authorization."""

    queryset = Customer.objects.select_related("created_by", "updated_by").all()
    serializer_class = CustomerSerializer
    pagination_class = CustomerPagination
    filter_backends = [filters.SearchFilter]
    search_fields = ["customer_name"]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]
    permission_classes = [IsAuthenticated, HasAppActionPermission]
    app_action_map = {
        "list": ("customer_master", "view_customer"),
        "retrieve": ("customer_master", "view_customer"),
        "create": ("customer_master", "create_customer"),
        "update": ("customer_master", "update_customer"),
        "partial_update": ("customer_master", "update_customer"),
        "destroy": ("customer_master", "delete_customer"),
    }

    def list(self, request, *args, **kwargs):
        """Filter active records by default, with explicit status filtering."""
        active_filter = request.query_params.get("is_active", "true").lower()
        if active_filter not in {"true", "false", "all"}:
            raise ValidationError(
                {"is_active": "Use 'true', 'false', or 'all'."}
            )

        queryset = self.filter_queryset(self.get_queryset())
        if active_filter != "all":
            queryset = queryset.filter(is_active=active_filter == "true")
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    def perform_create(self, serializer):
        """Set creator and updater from the authenticated request."""
        serializer.save(
            created_by=self.request.user,
            updated_by=self.request.user,
        )

    def perform_update(self, serializer):
        """Set updater from the authenticated request."""
        serializer.save(updated_by=self.request.user)

    def destroy(self, request, *args, **kwargs):
        """Deactivate a customer while preserving its historical record."""
        customer = self.get_object()
        customer.is_active = False
        customer.updated_by = request.user
        customer.save(update_fields=["is_active", "updated_by", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)
