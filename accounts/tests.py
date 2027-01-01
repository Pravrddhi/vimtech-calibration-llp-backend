"""Tests for account authentication and profile API behavior."""

import json
import logging
import tempfile
from datetime import datetime, timezone as datetime_timezone
from pathlib import Path
from unittest.mock import patch

from django.contrib import admin as django_admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from config.logging_handlers import DailyFileHandler
from customer_master.models import Customer
from role_permissions.seed import sync_existing_users_to_groups

from .models import UserManagementAuditLog, UserTypeConfig


User = get_user_model()


class DailyFileHandlerTests(SimpleTestCase):
    """Verify application log records are written to dated files."""

    def test_handler_writes_records_to_date_named_file(self):
        """Write formatted application events to the current day's file."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch(
                "config.logging_handlers.LOG_DIRECTORY",
                Path(temporary_directory),
            ):
                handler = DailyFileHandler()
                handler.setFormatter(logging.Formatter("%(message)s"))
                record = logging.LogRecord(
                    name="accounts.views",
                    level=logging.INFO,
                    pathname=__file__,
                    lineno=1,
                    msg="authentication_succeeded user_id=%s",
                    args=(123,),
                    exc_info=None,
                )

                handler.emit(record)

                log_date = timezone.localtime(
                    datetime.fromtimestamp(
                        record.created,
                        tz=datetime_timezone.utc,
                    )
                ).strftime("%Y-%m-%d")
                log_path = (
                    Path(temporary_directory) / f"app-{log_date}.log"
                )
                log_content = log_path.read_text(encoding="utf-8")
                handler.close()

        self.assertIn("authentication_succeeded user_id=123", log_content)


class AuthenticationAPITests(APITestCase):
    """Verify login, JWT-protected profile access, and role safety."""

    def setUp(self):
        """Create engineer and admin accounts for API tests."""
        cache.clear()
        self.password = "safe-test-password-123"
        self.user = User.objects.create_user(
            username="engineer01",
            password=self.password,
            user_type=User.UserType.CALIBRATION_ENGINEER,
        )
        self.admin = User.objects.create_user(
            username="admin01",
            password="safe-admin-password-123",
            user_type=User.UserType.ADMIN,
            is_staff=True,
        )
        sync_existing_users_to_groups(User, Group)

    def test_login_returns_tokens_and_user_type(self):
        """Successful login returns both tokens and the database role."""
        response = self.client.post(
            reverse("login"),
            {"username": self.user.username, "password": self.password},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(
            response.data["user"]["user_type"],
            User.UserType.CALIBRATION_ENGINEER,
        )

    def test_login_ignores_client_supplied_role_and_uses_db_role(self):
        """Client-supplied role fields cannot override or block database roles."""
        response = self.client.post(
            reverse("login"),
            {
                "username": self.user.username,
                "password": self.password,
                "role": User.UserType.ADMIN,
                "user_type": User.UserType.ADMIN,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["user"]["user_type"],
            User.UserType.CALIBRATION_ENGINEER,
        )

    def test_login_logs_success_without_tokens_or_password(self):
        """Log successful authentication without recording credentials."""
        with self.assertLogs("accounts.views", level="INFO") as captured:
            response = self.client.post(
                reverse("login"),
                {"username": self.user.username, "password": self.password},
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        log_output = "\n".join(captured.output)
        self.assertIn(f"user_id={self.user.pk}", log_output)
        self.assertNotIn(self.password, log_output)
        self.assertNotIn(response.data["access"], log_output)

    def test_login_rejects_invalid_credentials(self):
        """Reject invalid credentials without exposing account status."""
        with self.assertLogs("accounts.views", level="WARNING") as captured:
            response = self.client.post(
                reverse("login"),
                {"username": self.user.username, "password": "incorrect"},
                format="json",
            )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertIn("authentication_failed", captured.output[0])

    def test_public_registration_is_not_available(self):
        """Reject unauthenticated attempts to create user accounts."""
        response = self.client.post(
            reverse("user-create"),
            {
                "username": "new-engineer",
                "email": "engineer@example.com",
                "phone_number": "9876543210",
                "user_type": User.UserType.CALIBRATION_ENGINEER,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(User.objects.filter(username="new-engineer").exists())

    def test_admin_creates_users_for_all_supported_user_types(self):
        """Admin creates engineer, manager, and admin users with mapped groups."""
        self.client.force_authenticate(user=self.admin)

        cases = (
            (
                "new-engineer",
                "engineer@example.com",
                "9876543210",
                User.UserType.CALIBRATION_ENGINEER,
                "Calibration Engineer",
            ),
            (
                "new-manager",
                "manager@example.com",
                "9876543211",
                User.UserType.TECHNICAL_MANAGER,
                "Technical Manager",
            ),
            (
                "new-admin-user",
                "newadmin@example.com",
                "9876543212",
                User.UserType.ADMIN,
                "Admin",
            ),
        )

        for username, email, phone, user_type, expected_group in cases:
            with self.assertLogs("accounts.views", level="INFO") as captured:
                response = self.client.post(
                    reverse("user-create"),
                    {
                        "username": username,
                        "email": email,
                        "phone_number": phone,
                        "user_type": user_type,
                    },
                    format="json",
                )

            self.assertEqual(response.status_code, status.HTTP_201_CREATED)
            self.assertEqual(
                response.data["message"], "User created successfully."
            )
            self.assertIn("temporary_password", response.data)
            temp_password = response.data["temporary_password"]
            self.assertGreaterEqual(len(temp_password), 12)
            self.assertNotIn(temp_password, "\n".join(captured.output))

            created_user = User.objects.get(username=username)
            self.assertEqual(created_user.email, email)
            self.assertEqual(created_user.phone_number, phone)
            self.assertNotEqual(created_user.password, temp_password)
            self.assertTrue(created_user.check_password(temp_password))
            self.assertTrue(created_user.must_change_password)
            self.assertEqual(created_user.user_type, user_type)
            self.assertFalse(created_user.is_staff)
            self.assertFalse(created_user.is_superuser)
            self.assertTrue(
                created_user.groups.filter(name=expected_group).exists()
            )
            self.assertEqual(response.data["user"]["user_type"], user_type)
            self.assertTrue(response.data["user"]["must_change_password"])
            self.assertNotIn("access", response.data)
            self.assertNotIn("refresh", response.data)

    def test_admin_can_check_username_availability(self):
        """Report whether a username is already present in the database."""
        self.client.force_authenticate(user=self.admin)

        available_response = self.client.get(
            reverse("check-username"),
            {"username": "available-user"},
        )
        taken_response = self.client.get(
            reverse("check-username"),
            {"username": self.user.username},
        )

        self.assertEqual(available_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            available_response.data,
            {"username": "available-user", "available": True},
        )
        self.assertEqual(taken_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            taken_response.data,
            {"username": self.user.username, "available": False},
        )

    def test_non_admin_cannot_check_username_availability(self):
        """Keep username lookup restricted to authorized administrators."""
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse("check-username"),
            {"username": "available-user"},
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_username_availability_requires_a_username(self):
        """Reject availability checks that omit the username."""
        self.client.force_authenticate(user=self.admin)

        response = self.client.get(reverse("check-username"))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_username_availability_checks_do_not_throttle_user_creation(self):
        """Repeated check-username calls must not consume user_create quota."""
        self.client.force_authenticate(user=self.admin)
        for index in range(12):
            lookup = self.client.get(
                reverse("check-username"),
                {"username": f"typing-check-{index}"},
            )
            self.assertEqual(lookup.status_code, status.HTTP_200_OK)

        created = self.client.post(
            reverse("user-create"),
            {
                "username": "post-lookup-user",
                "email": "postlookup@example.com",
                "phone_number": "9876543299",
                "user_type": User.UserType.CALIBRATION_ENGINEER,
            },
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)

    def test_non_admin_cannot_create_user(self):
        """An engineer or manager without permission cannot create users."""
        manager = User.objects.create_user(
            username="manager-no-create",
            password="SafePassword123!",
            user_type=User.UserType.TECHNICAL_MANAGER,
        )
        sync_existing_users_to_groups(User, Group)

        for actor in (self.user, manager):
            self.client.force_authenticate(user=actor)
            response = self.client.post(
                reverse("user-create"),
                {
                    "username": "attempted-user",
                    "email": "attempted@example.com",
                    "phone_number": "9876543210",
                    "user_type": User.UserType.CALIBRATION_ENGINEER,
                },
                format="json",
            )
            self.assertEqual(
                response.status_code,
                status.HTTP_403_FORBIDDEN,
            )
        self.assertFalse(
            User.objects.filter(username="attempted-user").exists()
        )

    def test_inactive_admin_cannot_create_users(self):
        """Reject inactive accounts even when their role flags are elevated."""
        self.admin.is_active = False
        self.admin.save(update_fields=["is_active"])
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            reverse("user-create"),
            {
                "username": "inactive-admin-created",
                "email": "inactive@example.com",
                "phone_number": "9876543210",
                "user_type": User.UserType.CALIBRATION_ENGINEER,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(
            User.objects.filter(username="inactive-admin-created").exists()
        )

    def test_admin_creation_validates_fields_and_user_type(self):
        """Enforce required fields, uniqueness, phone, and valid user_type."""
        self.client.force_authenticate(user=self.admin)
        first = self.client.post(
            reverse("user-create"),
            {
                "username": "unique-user",
                "email": "Unique@Example.com",
                "phone_number": "9876543210",
                "user_type": User.UserType.CALIBRATION_ENGINEER,
            },
            format="json",
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)

        missing = self.client.post(reverse("user-create"), {}, format="json")
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", missing.data)
        self.assertIn("email", missing.data)
        self.assertIn("phone_number", missing.data)
        self.assertIn("user_type", missing.data)

        invalid_user_type = self.client.post(
            reverse("user-create"),
            {
                "username": "bad-type-user",
                "email": "badtype@example.com",
                "phone_number": "9876543211",
                "user_type": "superuser_magic",
            },
            format="json",
        )
        self.assertEqual(
            invalid_user_type.status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assertEqual(
            invalid_user_type.data["user_type"],
            ["Invalid or inactive user type."],
        )

        dup_username = self.client.post(
            reverse("user-create"),
            {
                "username": "unique-user",
                "email": "other@example.com",
                "phone_number": "9876543211",
                "user_type": User.UserType.CALIBRATION_ENGINEER,
            },
            format="json",
        )
        self.assertEqual(dup_username.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", dup_username.data)

        dup_email = self.client.post(
            reverse("user-create"),
            {
                "username": "another-user",
                "email": "unique@example.com",
                "phone_number": "9876543211",
                "user_type": User.UserType.CALIBRATION_ENGINEER,
            },
            format="json",
        )
        self.assertEqual(dup_email.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", dup_email.data)

        bad_phone = self.client.post(
            reverse("user-create"),
            {
                "username": "bad-phone-user",
                "email": "badphone@example.com",
                "phone_number": "98765-43210",
                "user_type": User.UserType.CALIBRATION_ENGINEER,
            },
            format="json",
        )
        self.assertEqual(bad_phone.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("phone_number", bad_phone.data)

    def test_admin_creation_ignores_privileged_and_group_fields(self):
        """Ignore client attempts to set password, groups, or flags."""
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            reverse("user-create"),
            {
                "username": "forged-staff",
                "email": "forged@example.com",
                "phone_number": "9876543212",
                "user_type": User.UserType.TECHNICAL_MANAGER,
                "password": "ClientSuppliedPassword123!",
                "groups": [999],
                "is_staff": True,
                "is_superuser": True,
                "must_change_password": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created_user = User.objects.get(username="forged-staff")
        self.assertFalse(created_user.is_staff)
        self.assertFalse(created_user.is_superuser)
        self.assertTrue(created_user.must_change_password)
        self.assertEqual(
            created_user.user_type, User.UserType.TECHNICAL_MANAGER
        )
        self.assertTrue(
            created_user.groups.filter(name="Technical Manager").exists()
        )
        self.assertEqual(created_user.groups.count(), 1)
        self.assertFalse(
            created_user.check_password("ClientSuppliedPassword123!")
        )

    def test_admin_creation_rolls_back_when_required_group_is_missing(self):
        """Roll back user creation if UserTypeConfig has no valid Group."""
        self.client.force_authenticate(user=self.admin)
        UserTypeConfig.objects.filter(code="technical_manager").update(
            group=None
        )

        response = self.client.post(
            reverse("user-create"),
            {
                "username": "rollback-manager",
                "email": "rollback@example.com",
                "phone_number": "9876543288",
                "user_type": User.UserType.TECHNICAL_MANAGER,
            },
            format="json",
        )

        self.assertEqual(
            response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR
        )
        self.assertFalse(
            User.objects.filter(username="rollback-manager").exists()
        )

    def test_backend_driven_user_types_endpoint_and_lifecycle(self):
        """Serve active ordered user types, allow new types, and block inactive."""
        user_types_url = reverse("user-types")

        # Unauthenticated -> 401; non-admin -> 403
        self.assertEqual(
            self.client.get(user_types_url).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.client.force_authenticate(user=self.user)
        self.assertEqual(
            self.client.get(user_types_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Admin sees active types in sort_order
        self.client.force_authenticate(user=self.admin)
        initial_resp = self.client.get(user_types_url)
        self.assertEqual(initial_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            initial_resp.data["user_types"],
            [
                {"code": "admin", "name": "Admin"},
                {"code": "technical_manager", "name": "Technical Manager"},
                {
                    "code": "calibration_engineer",
                    "name": "Calibration Engineer",
                },
            ],
        )

        # Add a new dynamic user type and reorder it first
        qa_group = Group.objects.create(name="QA Reviewer")
        UserTypeConfig.objects.create(
            code="qa_reviewer",
            name="QA Reviewer",
            group=qa_group,
            is_active=True,
            sort_order=0,
        )
        # Deactivate technical_manager
        UserTypeConfig.objects.filter(code="technical_manager").update(
            is_active=False
        )

        updated_resp = self.client.get(user_types_url)
        self.assertEqual(updated_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            updated_resp.data["user_types"],
            [
                {"code": "qa_reviewer", "name": "QA Reviewer"},
                {"code": "admin", "name": "Admin"},
                {
                    "code": "calibration_engineer",
                    "name": "Calibration Engineer",
                },
            ],
        )

        # Creating with deactivated technical_manager is rejected
        denied_inactive = self.client.post(
            reverse("user-create"),
            {
                "username": "blocked-inactive-type",
                "email": "blockedtype@example.com",
                "phone_number": "9876543255",
                "user_type": "technical_manager",
            },
            format="json",
        )
        self.assertEqual(
            denied_inactive.status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assertEqual(
            denied_inactive.data["user_type"],
            ["Invalid or inactive user type."],
        )

        # Creating with new dynamic user_type works and assigns QA Reviewer group
        created_qa = self.client.post(
            reverse("user-create"),
            {
                "username": "qa-user-01",
                "email": "qa01@example.com",
                "phone_number": "9876543266",
                "user_type": "qa_reviewer",
            },
            format="json",
        )
        self.assertEqual(created_qa.status_code, status.HTTP_201_CREATED)
        qa_user = User.objects.get(username="qa-user-01")
        self.assertEqual(qa_user.user_type, "qa_reviewer")
        self.assertTrue(qa_user.groups.filter(name="QA Reviewer").exists())

        # Existing technical_manager keeps user_type and Group membership
        existing_mgr = User.objects.create_user(
            username="existing-mgr",
            password="SafePassword123!",
            user_type=User.UserType.TECHNICAL_MANAGER,
        )
        existing_mgr.groups.add(Group.objects.get(name="Technical Manager"))
        existing_mgr.refresh_from_db()
        self.assertEqual(
            existing_mgr.user_type, User.UserType.TECHNICAL_MANAGER
        )
        self.assertTrue(
            existing_mgr.groups.filter(name="Technical Manager").exists()
        )

    def test_first_login_mandatory_password_setup_flow(self):
        """Force password setup before any protected API can be accessed."""
        self.client.force_authenticate(user=self.admin)
        create_resp = self.client.post(
            reverse("user-create"),
            {
                "username": "first-login-user",
                "email": "first@example.com",
                "phone_number": "9876543213",
                "user_type": User.UserType.TECHNICAL_MANAGER,
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        temp_password = create_resp.data["temporary_password"]

        # Login with temporary password
        self.client.force_authenticate(user=None)
        login_resp = self.client.post(
            reverse("login"),
            {"username": "first-login-user", "password": temp_password},
            format="json",
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(login_resp.data["must_change_password"])
        self.assertTrue(login_resp.data["user"]["must_change_password"])
        self.assertNotIn("temporary_password", login_resp.data)

        pre_access = login_resp.data["access"]
        pre_refresh = login_resp.data["refresh"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {pre_access}")

        # Blocked from normal protected endpoints while must_change_password=True
        for blocked_url in (
            reverse("my-permissions"),
            reverse("userdetails"),
            reverse("customer-list"),
            reverse("equipment-list"),
            reverse("work-order-list"),
        ):
            blocked = self.client.get(blocked_url)
            self.assertEqual(blocked.status_code, status.HTTP_403_FORBIDDEN)

        setup_url = reverse("account-change-password")

        # Mismatched confirmation rejected
        mismatch = self.client.post(
            setup_url,
            {
                "new_password": "Brand-new-safe-Password-99!",
                "confirm_password": "Different-Password-99!",
            },
            format="json",
        )
        self.assertEqual(mismatch.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("confirm_password", mismatch.data)

        # Weak password rejected
        weak = self.client.post(
            setup_url,
            {"new_password": "short", "confirm_password": "short"},
            format="json",
        )
        self.assertEqual(weak.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("new_password", weak.data)

        # Reusing temporary password rejected
        reused = self.client.post(
            setup_url,
            {"new_password": temp_password, "confirm_password": temp_password},
            format="json",
        )
        self.assertEqual(reused.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("new_password", reused.data)

        # Valid permanent password setup succeeds and rotates tokens
        cache.clear()
        new_password = "Permanent-Safe-Password-789!"
        setup_resp = self.client.post(
            setup_url,
            {
                "new_password": new_password,
                "confirm_password": new_password,
            },
            format="json",
        )
        self.assertEqual(setup_resp.status_code, status.HTTP_200_OK)
        self.assertFalse(setup_resp.data["must_change_password"])
        self.assertIn("access", setup_resp.data)
        self.assertIn("refresh", setup_resp.data)
        self.assertNotIn("password", setup_resp.data)

        # Old refresh token is blacklisted
        refresh_old = self.client.post(
            reverse("token_refresh"),
            {"refresh": pre_refresh},
            format="json",
        )
        self.assertEqual(
            refresh_old.status_code, status.HTTP_401_UNAUTHORIZED
        )

        # Old pre-setup access token is invalidated immediately (401)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {pre_access}")
        self.assertEqual(
            self.client.get(reverse("my-permissions")).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        # Fresh token works on permissions and permitted APIs
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {setup_resp.data['access']}"
        )
        perms = self.client.get(reverse("my-permissions"))
        self.assertEqual(perms.status_code, status.HTTP_200_OK)
        self.assertEqual(
            perms.data["user"]["user_type"], User.UserType.TECHNICAL_MANAGER
        )
        self.assertTrue(
            perms.data["permissions"]["customer_master"]["view_customer"]
        )
        self.assertTrue(
            perms.data["permissions"]["customer_master"]["update_customer"]
        )
        self.assertFalse(
            perms.data["permissions"]["customer_master"]["create_customer"]
        )
        self.assertEqual(
            self.client.get(reverse("userdetails")).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.get(reverse("customer-list")).status_code,
            status.HTTP_200_OK,
        )

        # Old temporary password no longer authenticates; permanent password does
        self.client.credentials()
        old_login = self.client.post(
            reverse("login"),
            {"username": "first-login-user", "password": temp_password},
            format="json",
        )
        self.assertEqual(old_login.status_code, status.HTTP_401_UNAUTHORIZED)

        new_login = self.client.post(
            reverse("login"),
            {"username": "first-login-user", "password": new_password},
            format="json",
        )
        self.assertEqual(new_login.status_code, status.HTTP_200_OK)
        self.assertFalse(new_login.data["must_change_password"])

    def test_profile_requires_authentication(self):
        """Anonymous callers cannot access the current-user profile."""
        response = self.client.get(reverse("userdetails"))

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_profile_returns_authenticated_user(self):
        """A valid access token grants access to only the caller's profile."""
        login_response = self.client.post(
            reverse("login"),
            {"username": self.user.username, "password": self.password},
            format="json",
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {login_response.data['access']}"
        )

        response = self.client.get(reverse("userdetails"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], self.user.username)
        self.assertEqual(response.data["is_staff"], self.user.is_staff)
        self.assertEqual(response.data["is_active"], self.user.is_active)
        self.assertEqual(
            response.data["user_type"],
            User.UserType.CALIBRATION_ENGINEER,
        )
        self.assertNotIn("password", response.data)

    def test_profile_role_is_read_only(self):
        """Profile serialization never accepts a role promotion."""
        self.client.force_authenticate(user=self.user)

        response = self.client.patch(
            reverse("userdetails"),
            {"user_type": User.UserType.ADMIN},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )
        self.user.refresh_from_db()
        self.assertEqual(
            self.user.user_type,
            User.UserType.CALIBRATION_ENGINEER,
        )

    def test_password_change_updates_password_and_revokes_refresh_tokens(self):
        """Update own password and blacklist outstanding refresh tokens."""
        refresh = RefreshToken.for_user(self.user)
        refresh_token = str(refresh)
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            reverse("change-password"),
            {
                "current_password": self.password,
                "new_password": "Brand-new-safe-password-456!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("password", response.data)
        self.user.refresh_from_db()
        self.assertTrue(
            self.user.check_password("Brand-new-safe-password-456!")
        )
        refresh_response = self.client.post(
            reverse("token_refresh"),
            {"refresh": refresh_token},
            format="json",
        )
        self.assertEqual(
            refresh_response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_password_change_rejects_incorrect_current_password(self):
        """Do not change passwords unless the current one is verified."""
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            reverse("change-password"),
            {
                "current_password": "wrong-current-password",
                "new_password": "Brand-new-safe-password-456!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.password))

    def test_password_change_rejects_weak_or_reused_password(self):
        """Enforce strength and prevent reusing the current password."""
        self.client.force_authenticate(user=self.user)
        weak_response = self.client.post(
            reverse("change-password"),
            {
                "current_password": self.password,
                "new_password": "short",
            },
            format="json",
        )
        reused_response = self.client.post(
            reverse("change-password"),
            {
                "current_password": self.password,
                "new_password": self.password,
            },
            format="json",
        )

        self.assertEqual(
            weak_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            reused_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.password))

    def test_password_change_requires_authentication(self):
        """Reject password changes without a valid access token."""
        response = self.client.post(
            reverse("change-password"),
            {
                "current_password": self.password,
                "new_password": "Brand-new-safe-password-456!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_openapi_schema_is_public_and_includes_auth_endpoints(self):
        """The public schema documents the authentication API routes."""
        response = self.client.get(reverse("schema"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("/api/login/", response.data["paths"])
        self.assertIn("/api/users/", response.data["paths"])
        self.assertIn("/api/users/user-types/", response.data["paths"])
        self.assertIn("/api/accounts/change-password/", response.data["paths"])
        self.assertIn("/api/userdetails/", response.data["paths"])
        self.assertIn(
            "/api/userdetails/change-password/",
            response.data["paths"],
        )
        self.assertNotIn("/api/register/", response.data["paths"])

    def test_swagger_ui_is_public(self):
        """Swagger UI can be opened without an access token."""
        response = self.client.get(reverse("swagger-ui"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    @override_settings(DEBUG=True)
    def test_api_request_logs_metadata_without_sensitive_values(self):
        """Log API metadata without recording passwords, tokens, or queries."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch(
                "config.middleware.LOG_DIRECTORY",
                Path(temporary_directory),
            ):
                response = self.client.post(
                    f"{reverse('login')}?token=query-secret",
                    {
                        "username": self.user.username,
                        "password": self.password,
                    },
                    format="json",
                )

            log_date = timezone.localtime(timezone.now()).strftime("%Y-%m-%d")
            log_path = Path(temporary_directory) / f"api-{log_date}.log"
            record = json.loads(log_path.read_text(encoding="utf-8"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(record["method"], "POST")
        self.assertEqual(record["path"], reverse("login"))
        self.assertIsNone(record["user_id"])
        self.assertEqual(record["status_code"], status.HTTP_200_OK)
        self.assertNotIn(self.password, json.dumps(record))
        self.assertNotIn(response.data["access"], json.dumps(record))
        self.assertNotIn("query-secret", json.dumps(record))

    @override_settings(DEBUG=True)
    def test_api_request_log_includes_authenticated_user_id(self):
        """Include the authenticated account ID in request metadata."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch(
                "config.middleware.LOG_DIRECTORY",
                Path(temporary_directory),
            ):
                self.client.force_authenticate(user=self.user)
                response = self.client.get(reverse("userdetails"))

            log_date = timezone.localtime(timezone.now()).strftime("%Y-%m-%d")
            log_path = Path(temporary_directory) / f"api-{log_date}.log"
            record = json.loads(log_path.read_text(encoding="utf-8"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(record["user_id"], self.user.pk)

    @override_settings(DEBUG=True)
    def test_non_200_api_response_is_written_to_application_log(self):
        """Record non-200 API statuses in the dated application log."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch(
                "config.logging_handlers.LOG_DIRECTORY",
                Path(temporary_directory),
            ):
                response = self.client.get(reverse("userdetails"))

            log_date = timezone.localtime(timezone.now()).strftime("%Y-%m-%d")
            log_path = Path(temporary_directory) / f"app-{log_date}.log"
            log_content = log_path.read_text(encoding="utf-8")

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertIn(
            "api_response_non_200 method=GET path=/api/userdetails/ "
            "status_code=401",
            log_content,
        )


class AdminUserManagementAPITests(APITestCase):
    """Verify Admin user listing, updating, activation, deletion, and resets."""

    def setUp(self):
        """Create role users and assign Django Groups."""
        cache.clear()
        self.password = "SafePassword123!"
        self.admin = User.objects.create_user(
            username="mgmt-admin",
            email="mgmt-admin@example.com",
            phone_number="9000000001",
            password=self.password,
            user_type=User.UserType.ADMIN,
            is_staff=True,
        )
        self.manager = User.objects.create_user(
            username="mgmt-manager",
            email="mgmt-manager@example.com",
            phone_number="9000000002",
            password=self.password,
            user_type=User.UserType.TECHNICAL_MANAGER,
        )
        self.engineer = User.objects.create_user(
            username="mgmt-engineer",
            email="mgmt-engineer@example.com",
            phone_number="9000000003",
            password=self.password,
            user_type=User.UserType.CALIBRATION_ENGINEER,
        )
        sync_existing_users_to_groups(User, Group)
        self.list_url = reverse("user-create")

    def test_admin_can_list_search_filter_and_view_user_details(self):
        """Support paginated list, search, filtering, and safe detail view."""
        self.client.force_authenticate(user=self.admin)

        list_resp = self.client.get(self.list_url)
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(list_resp.data["count"], 3)
        first_item = list_resp.data["results"][0]
        self.assertNotIn("password", first_item)
        self.assertNotIn("temporary_password", first_item)

        search_resp = self.client.get(
            self.list_url, {"search": "9000000003"}
        )
        self.assertEqual(search_resp.data["count"], 1)
        self.assertEqual(
            search_resp.data["results"][0]["username"], self.engineer.username
        )

        type_resp = self.client.get(
            self.list_url, {"user_type": User.UserType.TECHNICAL_MANAGER}
        )
        self.assertEqual(type_resp.data["count"], 1)
        self.assertEqual(
            type_resp.data["results"][0]["id"], self.manager.pk
        )

        self.engineer.is_active = False
        self.engineer.save(update_fields=["is_active"])
        inactive_resp = self.client.get(self.list_url, {"is_active": "false"})
        self.assertEqual(inactive_resp.data["count"], 1)
        self.assertEqual(
            inactive_resp.data["results"][0]["id"], self.engineer.pk
        )

        detail_resp = self.client.get(
            reverse("user-detail", args=[self.manager.pk])
        )
        self.assertEqual(detail_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_resp.data["email"], self.manager.email)
        self.assertNotIn("password", detail_resp.data)

    def test_admin_can_update_user_details_and_sync_groups_atomically(self):
        """Updating user_type replaces role group while keeping non-role groups."""
        extra_group = Group.objects.create(name="Lab Shift A")
        self.engineer.groups.add(extra_group)
        original_password_hash = self.engineer.password

        self.client.force_authenticate(user=self.admin)
        detail_url = reverse("user-detail", args=[self.engineer.pk])

        # Reject forbidden privilege fields
        forbidden = self.client.patch(
            detail_url,
            {"groups": [1], "is_superuser": True},
            format="json",
        )
        self.assertEqual(forbidden.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("groups", forbidden.data)
        self.assertIn("is_superuser", forbidden.data)

        # Update email, phone, and user_type -> Technical Manager
        updated = self.client.patch(
            detail_url,
            {
                "email": "updated-eng@example.com",
                "phone_number": "9888888888",
                "user_type": User.UserType.TECHNICAL_MANAGER,
            },
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(
            updated.data["message"], "User updated successfully."
        )
        self.assertEqual(
            updated.data["user"]["user_type"], User.UserType.TECHNICAL_MANAGER
        )

        self.engineer.refresh_from_db()
        self.assertEqual(self.engineer.email, "updated-eng@example.com")
        self.assertEqual(self.engineer.phone_number, "9888888888")
        self.assertEqual(self.engineer.password, original_password_hash)
        self.assertTrue(
            self.engineer.groups.filter(name="Technical Manager").exists()
        )
        self.assertFalse(
            self.engineer.groups.filter(name="Calibration Engineer").exists()
        )
        self.assertTrue(self.engineer.groups.filter(name="Lab Shift A").exists())

        # Permissions immediately reflect Technical Manager Group
        self.client.force_authenticate(user=self.engineer)
        perms = self.client.get(reverse("my-permissions"))
        self.assertTrue(
            perms.data["permissions"]["customer_master"]["update_customer"]
        )

        # Audit log recorded
        audit = UserManagementAuditLog.objects.filter(
            target_user=self.engineer,
            action=UserManagementAuditLog.Action.UPDATE,
        ).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.performed_by, self.admin)
        self.assertEqual(
            audit.old_value["user_type"], User.UserType.CALIBRATION_ENGINEER
        )
        self.assertEqual(
            audit.new_value["user_type"], User.UserType.TECHNICAL_MANAGER
        )

    def test_activate_and_deactivate_user_and_block_sessions(self):
        """Deactivating revokes tokens and blocks login; activating restores."""
        # Engineer logs in first
        login_resp = self.client.post(
            reverse("login"),
            {"username": self.engineer.username, "password": self.password},
            format="json",
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        eng_access = login_resp.data["access"]
        eng_refresh = login_resp.data["refresh"]

        # Admin deactivates engineer
        self.client.force_authenticate(user=self.admin)
        deact = self.client.patch(
            reverse("user-deactivate", args=[self.engineer.pk])
        )
        self.assertEqual(deact.status_code, status.HTTP_200_OK)
        self.assertFalse(deact.data["user"]["is_active"])
        self.engineer.refresh_from_db()
        self.assertFalse(self.engineer.is_active)

        # Deactivated user cannot use old access token, refresh token, or login
        self.client.force_authenticate(user=None)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {eng_access}")
        self.assertEqual(
            self.client.get(reverse("my-permissions")).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.client.credentials()
        self.assertEqual(
            self.client.post(
                reverse("token_refresh"),
                {"refresh": eng_refresh},
                format="json",
            ).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            self.client.post(
                reverse("login"),
                {
                    "username": self.engineer.username,
                    "password": self.password,
                },
                format="json",
            ).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        # Admin reactivates engineer
        self.client.force_authenticate(user=self.admin)
        act = self.client.patch(
            reverse("user-activate", args=[self.engineer.pk])
        )
        self.assertEqual(act.status_code, status.HTTP_200_OK)
        self.assertTrue(act.data["user"]["is_active"])
        # Idempotent activate returns 200
        act_again = self.client.patch(
            reverse("user-activate", args=[self.engineer.pk])
        )
        self.assertEqual(act_again.status_code, status.HTTP_200_OK)

        # Reactivated user can log in again
        self.client.force_authenticate(user=None)
        relogin = self.client.post(
            reverse("login"),
            {"username": self.engineer.username, "password": self.password},
            format="json",
        )
        self.assertEqual(relogin.status_code, status.HTTP_200_OK)

    def test_last_active_admin_and_self_protection_and_deletion_rules(self):
        """Protect self and last active Admin; preserve historical records."""
        self.client.force_authenticate(user=self.admin)

        # Cannot delete or deactivate self
        self.assertEqual(
            self.client.delete(
                reverse("user-detail", args=[self.admin.pk])
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.patch(
                reverse("user-deactivate", args=[self.admin.pk])
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        # Cannot change last active Admin away from Admin group
        self.assertEqual(
            self.client.patch(
                reverse("user-detail", args=[self.admin.pk]),
                {"user_type": User.UserType.TECHNICAL_MANAGER},
                format="json",
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # Second admin can delete/deactivate once another active Admin exists
        second_admin = User.objects.create_user(
            username="second-admin",
            email="second-admin@example.com",
            phone_number="9000000009",
            password=self.password,
            user_type=User.UserType.ADMIN,
        )
        sync_existing_users_to_groups(User, Group)
        # Deleting unreferenced engineer removes user and keeps audit snapshot
        eng_id = self.engineer.pk
        eng_username = self.engineer.username
        del_eng = self.client.delete(
            reverse("user-detail", args=[eng_id])
        )
        self.assertEqual(del_eng.status_code, status.HTTP_200_OK)
        self.assertFalse(User.objects.filter(pk=eng_id).exists())
        del_audit = UserManagementAuditLog.objects.filter(
            target_user_id_snapshot=eng_id,
            action=UserManagementAuditLog.Action.DELETE,
        ).first()
        self.assertIsNotNone(del_audit)
        self.assertEqual(del_audit.target_username_snapshot, eng_username)

        # User with business references (Customer) is soft-deactivated instead
        Customer.objects.create(
            customer_identification="CUST-REF-USER",
            customer_name="Ref Customer",
            address_line_1="Addr 1",
            address_line_2="Addr 2",
            city="Pune",
            pin_code="411001",
            state="Maharashtra",
            country="India",
            gst_number="27AAAAA0000A1Z5",
            state_code="27",
            contact_person_name="Contact",
            contact_number="9876543210",
            email="ref@example.com",
            po_number="PO-1",
            created_by=self.manager,
            updated_by=self.manager,
        )
        del_mgr = self.client.delete(
            reverse("user-detail", args=[self.manager.pk])
        )
        self.assertEqual(del_mgr.status_code, status.HTTP_200_OK)
        self.manager.refresh_from_db()
        self.assertFalse(self.manager.is_active)

        # Deleting second_admin works, leaving self.admin as last active Admin
        self.assertEqual(
            self.client.delete(
                reverse("user-detail", args=[second_admin.pk])
            ).status_code,
            status.HTTP_200_OK,
        )

    def test_admin_reset_user_password_invalidates_sessions_and_forces_setup(
        self,
    ):
        """Resetting password invalidates old JWTs and forces setup on login."""
        login_resp = self.client.post(
            reverse("login"),
            {"username": self.manager.username, "password": self.password},
            format="json",
        )
        old_access = login_resp.data["access"]
        old_refresh = login_resp.data["refresh"]

        self.client.force_authenticate(user=self.admin)
        with self.assertLogs("accounts.views", level="INFO") as captured:
            reset_resp = self.client.post(
                reverse("user-reset-password", args=[self.manager.pk]),
                {},
                format="json",
            )

        self.assertEqual(reset_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            reset_resp.data["message"],
            "User password reset successfully.",
        )
        self.assertTrue(reset_resp.data["user"]["must_change_password"])
        temp_password = reset_resp.data["temporary_password"]
        self.assertNotIn(temp_password, "\n".join(captured.output))

        # Audit log contains no secrets
        audit = UserManagementAuditLog.objects.filter(
            target_user=self.manager,
            action=UserManagementAuditLog.Action.RESET_PASSWORD,
        ).first()
        self.assertIsNotNone(audit)
        self.assertNotIn(temp_password, str(audit.old_value))
        self.assertNotIn(temp_password, str(audit.new_value))

        # Old access and refresh tokens are immediately rejected
        self.client.force_authenticate(user=None)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {old_access}")
        self.assertEqual(
            self.client.get(reverse("my-permissions")).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            self.client.post(
                reverse("account-change-password"),
                {
                    "new_password": "Attempt-Stale-Password-1!",
                    "confirm_password": "Attempt-Stale-Password-1!",
                },
                format="json",
            ).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.client.credentials()
        self.assertEqual(
            self.client.post(
                reverse("token_refresh"),
                {"refresh": old_refresh},
                format="json",
            ).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        # User logs in with temporary password -> must_change_password=True
        temp_login = self.client.post(
            reverse("login"),
            {"username": self.manager.username, "password": temp_password},
            format="json",
        )
        self.assertEqual(temp_login.status_code, status.HTTP_200_OK)
        self.assertTrue(temp_login.data["must_change_password"])

        # User completes mandatory password setup
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {temp_login.data['access']}"
        )
        new_pw = "Manager-New-Permanent-Pass99!"
        setup = self.client.post(
            reverse("account-change-password"),
            {"new_password": new_pw, "confirm_password": new_pw},
            format="json",
        )
        self.assertEqual(setup.status_code, status.HTTP_200_OK)
        self.assertFalse(setup.data["must_change_password"])

    def test_unauthorized_roles_denied_and_audit_admin_is_readonly(self):
        """Manager and engineer receive 403 on all user-management endpoints."""
        for actor in (self.manager, self.engineer):
            self.client.force_authenticate(user=actor)
            self.assertEqual(
                self.client.get(self.list_url).status_code,
                status.HTTP_403_FORBIDDEN,
            )
            self.assertEqual(
                self.client.get(
                    reverse("user-detail", args=[self.engineer.pk])
                ).status_code,
                status.HTTP_403_FORBIDDEN,
            )
            self.assertEqual(
                self.client.patch(
                    reverse("user-detail", args=[self.engineer.pk]),
                    {"phone_number": "9111111111"},
                    format="json",
                ).status_code,
                status.HTTP_403_FORBIDDEN,
            )
            self.assertEqual(
                self.client.patch(
                    reverse("user-activate", args=[self.engineer.pk])
                ).status_code,
                status.HTTP_403_FORBIDDEN,
            )
            self.assertEqual(
                self.client.patch(
                    reverse("user-deactivate", args=[self.engineer.pk])
                ).status_code,
                status.HTTP_403_FORBIDDEN,
            )
            self.assertEqual(
                self.client.delete(
                    reverse("user-detail", args=[self.engineer.pk])
                ).status_code,
                status.HTTP_403_FORBIDDEN,
            )
            self.assertEqual(
                self.client.post(
                    reverse("user-reset-password", args=[self.engineer.pk]),
                    {},
                    format="json",
                ).status_code,
                status.HTTP_403_FORBIDDEN,
            )

        # Audit log admin is read-only
        audit_admin = django_admin.site._registry[UserManagementAuditLog]
        req = RequestFactory().get("/")
        req.user = self.admin
        self.assertFalse(audit_admin.has_add_permission(req))
        self.assertFalse(audit_admin.has_change_permission(req))
        self.assertFalse(audit_admin.has_delete_permission(req))

        # Schema includes all user-management endpoints
        schema_paths = self.client.get(reverse("schema")).data["paths"]
        self.assertIn("/api/users/{id}/", schema_paths)
        self.assertIn("/api/users/{id}/activate/", schema_paths)
        self.assertIn("/api/users/{id}/deactivate/", schema_paths)
        self.assertIn("/api/users/{id}/reset-password/", schema_paths)
