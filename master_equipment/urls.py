"""URL routes for master equipment APIs."""

from rest_framework.routers import DefaultRouter

from .views import MasterEquipmentViewSet


router = DefaultRouter()
router.register("equipment", MasterEquipmentViewSet, basename="equipment")

urlpatterns = router.urls
