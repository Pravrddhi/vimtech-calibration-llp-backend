"""API views for work orders and nested work order equipment entries."""

from datetime import date

from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from rest_framework import filters, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from role_permissions.permissions import HasAppActionPermission

from .models import WorkOrder, WorkOrderEquipment
from .pagination import WorkOrderPagination
from .serializers import WorkOrderEquipmentSerializer, WorkOrderSerializer


def _parse_active_filter(request):
    """Validate and normalize the is_active query parameter."""
    active_filter = request.query_params.get("is_active", "true").lower()
    if active_filter not in {"true", "false", "all"}:
        raise ValidationError({"is_active": "Use 'true', 'false', or 'all'."})
    return active_filter


def _validate_iso_date(value, param_name):
    """Validate that a date query parameter uses ISO YYYY-MM-DD formatting."""
    try:
        date.fromisoformat(value)
    except ValueError as error:
        raise ValidationError(
            {param_name: "Use ISO date format YYYY-MM-DD."}
        ) from error


class WorkOrderViewSet(viewsets.ModelViewSet):
    """List, create, update, and soft-delete work orders."""

    queryset = (
        WorkOrder.objects.select_related(
            "customer",
            "created_by",
            "updated_by",
        )
        .prefetch_related(
            Prefetch(
                "equipment_items",
                queryset=WorkOrderEquipment.objects.filter(
                    is_active=True
                ).select_related("master_equipment", "created_by", "updated_by"),
            )
        )
        .all()
    )
    serializer_class = WorkOrderSerializer
    pagination_class = WorkOrderPagination
    filter_backends = [filters.SearchFilter]
    search_fields = [
        "certificate_customer_name",
        "billing_customer_name",
        "work_order_customer_name",
        "customer__customer_name",
        "challan_number",
        "vo_number",
    ]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]
    permission_classes = [IsAuthenticated, HasAppActionPermission]
    app_action_map = {
        "list": ("work_orders", "view_work_order"),
        "retrieve": ("work_orders", "view_work_order"),
        "create": ("work_orders", "create_work_order"),
        "update": ("work_orders", "update_work_order"),
        "partial_update": ("work_orders", "update_work_order"),
        "destroy": ("work_orders", "delete_work_order"),
    }

    def get_queryset(self):
        """Apply status, active-state, customer, and date filters on list."""
        queryset = super().get_queryset()
        if self.action != "list":
            return queryset

        active_filter = _parse_active_filter(self.request)
        if active_filter != "all":
            queryset = queryset.filter(is_active=(active_filter == "true"))

        status_filter = self.request.query_params.get("status")
        if status_filter:
            status_filter = status_filter.lower()
            if status_filter not in WorkOrder.Status.values:
                raise ValidationError({
                    "status": (
                        "Use one of: "
                        + ", ".join(WorkOrder.Status.values)
                        + "."
                    )
                })
            queryset = queryset.filter(status=status_filter)

        customer_id = self.request.query_params.get("customer")
        if customer_id:
            if not customer_id.isdigit():
                raise ValidationError({"customer": "Must be a numeric ID."})
            queryset = queryset.filter(customer_id=int(customer_id))

        for date_param in ("challan_date", "receipt_date"):
            date_value = self.request.query_params.get(date_param)
            if date_value:
                _validate_iso_date(date_value, date_param)
                queryset = queryset.filter(**{date_param: date_value})

        return queryset

    def perform_create(self, serializer):
        """Save work order and nested equipment items via serializer.create."""
        serializer.save()

    def perform_update(self, serializer):
        """Update audit metadata from the authenticated request."""
        serializer.save(updated_by=self.request.user)

    def destroy(self, request, *args, **kwargs):
        """Soft-delete a work order while preserving historical records."""
        work_order = self.get_object()
        work_order.is_active = False
        work_order.updated_by = request.user
        work_order.save(update_fields=["is_active", "updated_by", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkOrderEquipmentViewSet(viewsets.ModelViewSet):
    """List, add, update, and soft-delete equipment entries for a work order."""

    serializer_class = WorkOrderEquipmentSerializer
    pagination_class = WorkOrderPagination
    filter_backends = [filters.SearchFilter]
    search_fields = [
        "equipment_name",
        "equipment_certificate_name",
        "equipment_reference_code",
        "id_number",
        "serial_number",
        "work_order_number",
    ]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]
    lookup_url_kwarg = "pk"
    permission_classes = [IsAuthenticated, HasAppActionPermission]
    app_action_map = {
        "list": ("work_orders", "view_equipment"),
        "retrieve": ("work_orders", "view_equipment"),
        "create": ("work_orders", "add_equipment"),
        "update": ("work_orders", "update_equipment"),
        "partial_update": ("work_orders", "update_equipment"),
        "destroy": ("work_orders", "delete_equipment"),
    }

    def get_work_order(self):
        """Fetch the parent work order referenced by the URL."""
        return get_object_or_404(WorkOrder, pk=self.kwargs["work_order_pk"])

    def get_queryset(self):
        """Return equipment entries scoped to the parent work order."""
        if getattr(self, "swagger_fake_view", False):
            return WorkOrderEquipment.objects.none()

        work_order = self.get_work_order()
        queryset = WorkOrderEquipment.objects.select_related(
            "work_order",
            "master_equipment",
            "created_by",
            "updated_by",
        ).filter(work_order=work_order)

        if self.action == "list":
            active_filter = _parse_active_filter(self.request)
            if active_filter != "all":
                queryset = queryset.filter(is_active=(active_filter == "true"))

        return queryset

    def perform_create(self, serializer):
        """Enforce quantity limits atomically when adding an equipment entry."""
        with transaction.atomic():
            work_order = get_object_or_404(
                WorkOrder.objects.select_for_update(),
                pk=self.kwargs["work_order_pk"],
            )
            if not work_order.is_active:
                raise ValidationError({
                    "detail": "Cannot add equipment to a deactivated work order."
                })
            if work_order.status in {
                WorkOrder.Status.COMPLETED,
                WorkOrder.Status.CANCELLED,
            }:
                raise ValidationError({
                    "detail": (
                        f"Cannot add equipment when work order status is "
                        f"'{work_order.status}'."
                    )
                })

            active_count = work_order.equipment_items.filter(
                is_active=True
            ).count()
            if active_count >= work_order.quantity:
                raise ValidationError({
                    "detail": (
                        "Cannot add more equipment entries than the work "
                        f"order quantity ({work_order.quantity})."
                    )
                })

            serializer.save(
                work_order=work_order,
                created_by=self.request.user,
                updated_by=self.request.user,
            )

    def perform_update(self, serializer):
        """Update audit metadata from the authenticated request."""
        serializer.save(updated_by=self.request.user)

    def destroy(self, request, *args, **kwargs):
        """Soft-delete an equipment entry while preserving history."""
        equipment_entry = self.get_object()
        equipment_entry.is_active = False
        equipment_entry.updated_by = request.user
        equipment_entry.save(
            update_fields=["is_active", "updated_by", "updated_at"]
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
