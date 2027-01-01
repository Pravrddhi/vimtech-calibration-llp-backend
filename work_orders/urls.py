"""URL routes for work orders and nested work order equipment APIs."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import WorkOrderEquipmentViewSet, WorkOrderViewSet


router = DefaultRouter()
router.register("work-orders", WorkOrderViewSet, basename="work-order")

equipment_list = WorkOrderEquipmentViewSet.as_view(
    {
        "get": "list",
        "post": "create",
    }
)
equipment_detail = WorkOrderEquipmentViewSet.as_view(
    {
        "get": "retrieve",
        "put": "update",
        "patch": "partial_update",
        "delete": "destroy",
    }
)

urlpatterns = [
    path("", include(router.urls)),
    path(
        "work-orders/<int:work_order_pk>/equipment/",
        equipment_list,
        name="work-order-equipment-list",
    ),
    path(
        "work-orders/<int:work_order_pk>/equipment/<int:pk>/",
        equipment_detail,
        name="work-order-equipment-detail",
    ),
]
