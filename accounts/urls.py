"""URL routes for authentication and user management APIs."""

from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView, TokenVerifyView

from .views import (
    AccountPasswordSetupView,
    AdminUserActivateView,
    AdminUserCreateView,
    AdminUserDeactivateView,
    AdminUserDetailView,
    AdminUserResetPasswordView,
    AvailableUserTypesView,
    ChangePasswordView,
    LoginView,
    UserDetailsView,
    UsernameAvailabilityView,
)


urlpatterns = [
    path("login/", LoginView.as_view(), name="login"),
    path(
        "users/user-types/",
        AvailableUserTypesView.as_view(),
        name="user-types",
    ),
    path(
        "users/check-username/",
        UsernameAvailabilityView.as_view(),
        name="check-username",
    ),
    path("users/", AdminUserCreateView.as_view(), name="user-create"),
    path(
        "users/<int:pk>/",
        AdminUserDetailView.as_view(),
        name="user-detail",
    ),
    path(
        "users/<int:pk>/activate/",
        AdminUserActivateView.as_view(),
        name="user-activate",
    ),
    path(
        "users/<int:pk>/deactivate/",
        AdminUserDeactivateView.as_view(),
        name="user-deactivate",
    ),
    path(
        "users/<int:pk>/reset-password/",
        AdminUserResetPasswordView.as_view(),
        name="user-reset-password",
    ),
    path(
        "userdetails/",
        UserDetailsView.as_view(),
        name="userdetails",
    ),
    path(
        "accounts/change-password/",
        AccountPasswordSetupView.as_view(),
        name="account-change-password",
    ),
    path(
        "userdetails/change-password/",
        ChangePasswordView.as_view(),
        name="change-password",
    ),
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("token/verify/", TokenVerifyView.as_view(), name="token_verify"),
]
