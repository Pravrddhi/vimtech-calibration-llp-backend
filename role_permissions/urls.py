"""URL routes for centralized role permissions APIs."""

from django.urls import path

from .views import MyPermissionsView


urlpatterns = [
    path(
        "me/permissions/",
        MyPermissionsView.as_view(),
        name="my-permissions",
    ),
]
