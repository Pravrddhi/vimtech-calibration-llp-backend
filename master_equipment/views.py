"""API views for master equipment records."""

from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from role_permissions.permissions import HasAppActionPermission

from .models import MasterEquipment
from .pagination import MasterEquipmentPagination
from .permissions import HasMasterEquipmentStatusPermission
from .serializers import MasterEquipmentSerializer


class MasterEquipmentViewSet(viewsets.ModelViewSet):
    """List and manage master equipment records."""

    queryset = MasterEquipment.objects.select_related(
        "created_by",
        "updated_by",
    ).all()
    serializer_class = MasterEquipmentSerializer
    pagination_class = MasterEquipmentPagination
    filter_backends = [filters.SearchFilter]
    search_fields = [
        "equipment_name",
        "equipment_id_number",
        "model_type_make_year",
        "calibration_certificate_number",
        "calibration_from",
    ]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]
    app_action_map = {
        "list": ("master_equipment", "view_equipment"),
        "retrieve": ("master_equipment", "view_equipment"),
        "create": ("master_equipment", "create_equipment"),
        "update": ("master_equipment", "update_equipment"),
        "partial_update": ("master_equipment", "update_equipment"),
        "destroy": ("master_equipment", "delete_equipment"),
    }

    def get_permissions(self):
        if self.action == "status":
            permission_classes = [
                IsAuthenticated,
                HasMasterEquipmentStatusPermission,
            ]
        else:
            permission_classes = [IsAuthenticated, HasAppActionPermission]
        return [permission() for permission in permission_classes]

    def get_queryset(self):
        queryset = super().get_queryset()
        active_filter = self.request.query_params.get("is_active")

        if active_filter:
            active_filter = active_filter.lower()
            if active_filter not in {"true", "false", "all"}:
                raise ValidationError({
                    "is_active": "Use 'true', 'false', or 'all'."
                })
            if active_filter != "all":
                queryset = queryset.filter(is_active=active_filter == "true")

        equipment_name = self.request.query_params.get("equipment_name")
        if equipment_name:
            queryset = queryset.filter(equipment_name__icontains=equipment_name)

        calibration_from = self.request.query_params.get("calibration_from")
        if calibration_from:
            queryset = queryset.filter(
                calibration_from__icontains=calibration_from
            )

        calibration_due_date = self.request.query_params.get(
            "calibration_due_date"
        )
        if calibration_due_date:
            queryset = queryset.filter(
                calibration_due_date=calibration_due_date
            )
        return queryset

    def perform_create(self, serializer):
        serializer.save(
            created_by=self.request.user,
            updated_by=self.request.user,
            is_active=False,
        )

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def destroy(self, request, *args, **kwargs):
        equipment = self.get_object()
        equipment.is_active = False
        equipment.updated_by = request.user
        equipment.save(update_fields=["is_active", "updated_by", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["patch"], url_path="status")
    def status(self, request, pk=None):
        equipment = self.get_object()
        is_active = request.data.get("is_active")
        if not isinstance(is_active, bool):
            raise ValidationError({
                "is_active": "This field must be true or false."
            })

        equipment.is_active = is_active
        equipment.updated_by = request.user
        equipment.save(update_fields=["is_active", "updated_by", "updated_at"])
        return Response({
            "id": equipment.id,
            "is_active": equipment.is_active,
            "updated_by": equipment.updated_by_id,
            "updated_at": equipment.updated_at,
        })
