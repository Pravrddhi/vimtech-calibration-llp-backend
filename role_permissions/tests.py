"""Tests for Group-based centralized role & action permissions."""

from django.contrib import admin as django_admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import RequestFactory
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from master_equipment.models import MasterEquipment

from .models import (
    AppAction,
    AppModule,
    GroupActionPermission,
    PermissionChangeLog,
)
from .seed import (
    ADMIN_GROUP,
    CALIBRATION_ENGINEER_GROUP,
    TECHNICAL_MANAGER_GROUP,
    sync_existing_users_to_groups,
)
from .services import has_action_permission


User = get_user_model()


class GroupPermissionsAPITests(APITestCase):
    """Verify Group-backed permission service, audit logs, admin, and APIs."""

    def setUp(self):
        """Create users and assign initial Django Groups."""
        self.admin = User.objects.create_user(
            username="perm-admin",
            password="SafePassword123!",
            user_type=User.UserType.ADMIN,
            is_staff=True,
        )
        self.superuser = User.objects.create_superuser(
            username="perm-superuser",
            email="super@example.com",
            password="SafePassword123!",
            user_type=User.UserType.ADMIN,
        )
        self.manager = User.objects.create_user(
            username="perm-manager",
            password="SafePassword123!",
            user_type=User.UserType.TECHNICAL_MANAGER,
        )
        self.engineer = User.objects.create_user(
            username="perm-engineer",
            password="SafePassword123!",
            user_type=User.UserType.CALIBRATION_ENGINEER,
        )
        sync_existing_users_to_groups(User, Group)
        self.permissions_url = reverse("my-permissions")

    def test_model_uniqueness_and_protect_constraints(self):
        """Enforce unique module code, (module, code), (group, action), PROTECT."""
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                AppModule.objects.create(code="customer_master", name="Dup Module")

        cust_mod = AppModule.objects.get(code="customer_master")
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                AppAction.objects.create(
                    module=cust_mod,
                    code="view_customer",
                    name="Dup Action",
                )

        admin_group = Group.objects.get(name=ADMIN_GROUP)
        view_action = AppAction.objects.get(
            module=cust_mod, code="view_customer"
        )
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                GroupActionPermission.objects.create(
                    group=admin_group,
                    action=view_action,
                    is_allowed=True,
                )

        with self.assertRaises(ProtectedError):
            cust_mod.delete()
        with self.assertRaises(ProtectedError):
            view_action.delete()

    def test_user_type_alone_does_not_grant_permissions_and_no_group_denies(self):
        """Authorization uses Django Groups only, never user_type."""
        groupless_admin = User.objects.create_user(
            username="groupless-admin",
            password="SafePassword123!",
            user_type=User.UserType.ADMIN,
            is_staff=True,
        )
        self.assertFalse(
            has_action_permission(
                groupless_admin, "customer_master", "create_customer"
            )
        )
        self.assertFalse(
            has_action_permission(
                groupless_admin, "dashboard", "view_dashboard"
            )
        )

        self.client.force_authenticate(user=groupless_admin)
        perms_resp = self.client.get(self.permissions_url)
        self.assertEqual(perms_resp.status_code, status.HTTP_200_OK)
        self.assertFalse(
            perms_resp.data["permissions"]["customer_master"]["create_customer"]
        )
        self.assertFalse(
            perms_resp.data["permissions"]["dashboard"]["view_dashboard"]
        )

        # Direct API call must return exact 403 payload.
        denied = self.client.get(reverse("customer-list"))
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            denied.data,
            {"detail": "You do not have permission to perform this action."},
        )

        # User with user_type=ADMIN in Calibration Engineer group only gets Engineer perms.
        engineer_group = Group.objects.get(name=CALIBRATION_ENGINEER_GROUP)
        groupless_admin.groups.add(engineer_group)
        self.assertTrue(
            has_action_permission(
                groupless_admin, "customer_master", "view_customer"
            )
        )
        self.assertFalse(
            has_action_permission(
                groupless_admin, "customer_master", "create_customer"
            )
        )

    def test_multiple_groups_follow_union_of_allows(self):
        """Explicit deny in one group does not override allow in another group."""
        multi_user = User.objects.create_user(
            username="multi-group-user",
            password="SafePassword123!",
            user_type=User.UserType.CALIBRATION_ENGINEER,
        )
        engineer_group = Group.objects.get(name=CALIBRATION_ENGINEER_GROUP)
        manager_group = Group.objects.get(name=TECHNICAL_MANAGER_GROUP)
        multi_user.groups.add(engineer_group, manager_group)

        # Calibration Engineer denies update_customer, Technical Manager allows it.
        self.assertTrue(
            has_action_permission(
                multi_user, "customer_master", "update_customer"
            )
        )
        # Neither group allows create_customer.
        self.assertFalse(
            has_action_permission(
                multi_user, "customer_master", "create_customer"
            )
        )

    def test_permissions_endpoint_requires_active_authentication(self):
        """Unauthenticated callers get 401 and inactive users get 403."""
        anon = self.client.get(self.permissions_url)
        self.assertEqual(anon.status_code, status.HTTP_401_UNAUTHORIZED)

        inactive = User.objects.create_user(
            username="perm-inactive",
            password="SafePassword123!",
            user_type=User.UserType.ADMIN,
            is_active=False,
        )
        inactive.groups.add(Group.objects.get(name=ADMIN_GROUP))
        self.assertFalse(
            has_action_permission(inactive, "dashboard", "view_dashboard")
        )

        self.client.force_authenticate(user=inactive)
        denied = self.client.get(self.permissions_url)
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            denied.data,
            {"detail": "An active authenticated user is required."},
        )

    def test_permissions_endpoint_returns_default_matrices_for_all_groups(self):
        """Verify seeded default permissions for Admin, Manager, and Engineer."""
        self.client.force_authenticate(user=self.admin)
        admin_resp = self.client.get(self.permissions_url)
        self.assertEqual(admin_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(admin_resp.data["user"]["user_type"], User.UserType.ADMIN)
        self.assertTrue(
            admin_resp.data["permissions"]["customer_master"]["create_customer"]
        )
        self.assertTrue(
            admin_resp.data["permissions"]["master_equipment"]["create_equipment"]
        )
        self.assertTrue(
            admin_resp.data["permissions"]["work_orders"]["create_work_order"]
        )
        self.assertTrue(
            admin_resp.data["permissions"]["user_management"]["create_user"]
        )

        self.client.force_authenticate(user=self.manager)
        mgr_resp = self.client.get(self.permissions_url)
        self.assertEqual(mgr_resp.status_code, status.HTTP_200_OK)
        mgr_perms = mgr_resp.data["permissions"]
        self.assertTrue(mgr_perms["dashboard"]["view_dashboard"])
        self.assertTrue(mgr_perms["user_management"]["view_profile"])
        self.assertFalse(mgr_perms["user_management"]["create_user"])
        self.assertTrue(mgr_perms["customer_master"]["view_customer"])
        self.assertFalse(mgr_perms["customer_master"]["create_customer"])
        self.assertTrue(mgr_perms["customer_master"]["update_customer"])
        self.assertFalse(mgr_perms["customer_master"]["delete_customer"])
        self.assertFalse(mgr_perms["master_equipment"]["create_equipment"])
        self.assertTrue(mgr_perms["master_equipment"]["update_equipment"])
        self.assertFalse(mgr_perms["master_equipment"]["activate_equipment"])
        self.assertFalse(mgr_perms["work_orders"]["create_work_order"])
        self.assertTrue(mgr_perms["work_orders"]["update_work_order"])
        self.assertTrue(mgr_perms["work_orders"]["view_equipment"])
        self.assertFalse(mgr_perms["work_orders"]["add_equipment"])
        self.assertTrue(mgr_perms["work_orders"]["update_equipment"])

        self.client.force_authenticate(user=self.engineer)
        eng_resp = self.client.get(self.permissions_url)
        self.assertEqual(eng_resp.status_code, status.HTTP_200_OK)
        eng_perms = eng_resp.data["permissions"]
        self.assertTrue(eng_perms["dashboard"]["view_dashboard"])
        self.assertTrue(eng_perms["customer_master"]["view_customer"])
        self.assertFalse(eng_perms["customer_master"]["update_customer"])
        self.assertTrue(eng_perms["master_equipment"]["view_equipment"])
        self.assertFalse(eng_perms["master_equipment"]["update_equipment"])
        self.assertTrue(eng_perms["work_orders"]["view_work_order"])
        self.assertTrue(eng_perms["work_orders"]["view_equipment"])
        self.assertFalse(eng_perms["work_orders"]["update_work_order"])

    def test_permissions_endpoint_uses_bounded_queries(self):
        """Fetching effective permissions should not trigger N+1 queries."""
        self.client.force_authenticate(user=self.manager)
        with self.assertNumQueries(4):
            response = self.client.get(self.permissions_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_missing_disabled_action_and_disabled_module_deny_and_omit(self):
        """Missing mappings deny; inactive actions/modules deny and omit keys."""
        customer_list_url = reverse("customer-list")
        create_payload = {
            "customer_identification": "CUST-RP-001",
            "customer_name": "RP Test Co",
            "address_line_1": "Line 1",
            "address_line_2": "Line 2",
            "city": "Pune",
            "pin_code": "411001",
            "state": "Maharashtra",
            "country": "India",
            "gst_number": "27AAAAA0000A1Z5",
            "state_code": "27",
            "contact_person_name": "Contact",
            "contact_number": "9876543210",
            "email": "rp@example.com",
            "po_number": "PO-RP-1",
        }

        # 1. Delete mapping -> denied + logs deletion audit entry
        mapping = GroupActionPermission.objects.get(
            group__name=ADMIN_GROUP,
            action__module__code="customer_master",
            action__code="create_customer",
        )
        mapping._deleted_by = self.superuser
        mapping.delete()

        self.assertTrue(
            PermissionChangeLog.objects.filter(
                group__name=ADMIN_GROUP,
                action__module__code="customer_master",
                action__code="create_customer",
                old_is_allowed=True,
                new_is_allowed=False,
                changed_by=self.superuser,
            ).exists()
        )

        self.client.force_authenticate(user=self.admin)
        self.assertEqual(
            self.client.post(
                customer_list_url, create_payload, format="json"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertFalse(
            self.client.get(self.permissions_url).data["permissions"][
                "customer_master"
            ]["create_customer"]
        )

        # 2. Disable action -> denied (403) and omitted from response
        view_action = AppAction.objects.get(
            module__code="customer_master",
            code="view_customer",
        )
        view_action.is_active = False
        view_action.save()
        self.assertEqual(
            self.client.get(customer_list_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertNotIn(
            "view_customer",
            self.client.get(self.permissions_url).data["permissions"][
                "customer_master"
            ],
        )

        # 3. Disable module -> denied (403) and omitted from response
        customer_module = AppModule.objects.get(code="customer_master")
        customer_module.is_active = False
        customer_module.save()
        self.assertEqual(
            self.client.get(customer_list_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertNotIn(
            "customer_master",
            self.client.get(self.permissions_url).data["permissions"],
        )

    def test_django_admin_bulk_update_audit_log_and_readonly_enforcement(self):
        """Django Admin updates record audit logs and take immediate effect."""
        customer_list_url = reverse("customer-list")
        payload = {
            "customer_identification": "CUST-MGR-GRANTED",
            "customer_name": "Granted Industries",
            "address_line_1": "Line 1",
            "address_line_2": "Line 2",
            "city": "Pune",
            "pin_code": "411001",
            "state": "Maharashtra",
            "country": "India",
            "gst_number": "27CCCCC0000C1Z5",
            "state_code": "27",
            "contact_person_name": "Person",
            "contact_number": "9876543210",
            "email": "granted@example.com",
            "po_number": "PO-GR-1",
        }

        # Manager initially denied
        self.client.force_authenticate(user=self.manager)
        self.assertEqual(
            self.client.post(customer_list_url, payload, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Non-superuser staff admin without Django model permissions cannot access admin
        self.client.force_login(self.admin)
        admin_changelist = reverse(
            "admin:role_permissions_groupactionpermission_changelist"
        )
        self.assertEqual(
            self.client.get(admin_changelist).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Superuser bulk-allows Technical Manager -> create_customer via confirmation page
        perm = GroupActionPermission.objects.get(
            group__name=TECHNICAL_MANAGER_GROUP,
            action__module__code="customer_master",
            action__code="create_customer",
        )
        self.client.force_login(self.superuser)
        confirm_page = self.client.post(
            admin_changelist,
            {
                "action": "bulk_allow_permissions",
                "_selected_action": [str(perm.pk)],
            },
        )
        self.assertEqual(confirm_page.status_code, status.HTTP_200_OK)
        self.assertContains(confirm_page, "Confirm Allow")

        applied = self.client.post(
            admin_changelist,
            {
                "action": "bulk_allow_permissions",
                "_selected_action": [str(perm.pk)],
                "reason": "Temporary delegation",
                "apply": "yes",
            },
        )
        self.assertEqual(applied.status_code, status.HTTP_302_FOUND)

        perm.refresh_from_db()
        self.assertTrue(perm.is_allowed)
        self.assertEqual(perm.updated_by, self.superuser)

        log_entry = PermissionChangeLog.objects.filter(
            group=perm.group,
            action=perm.action,
        ).first()
        self.assertIsNotNone(log_entry)
        self.assertFalse(log_entry.old_is_allowed)
        self.assertTrue(log_entry.new_is_allowed)
        self.assertEqual(log_entry.changed_by, self.superuser)
        self.assertEqual(log_entry.reason, "Temporary delegation")

        # PermissionChangeLog is read-only in Django Admin
        log_admin = django_admin.site._registry[PermissionChangeLog]
        rf = RequestFactory()
        req = rf.get("/")
        req.user = self.superuser
        self.assertFalse(log_admin.has_add_permission(req))
        self.assertFalse(log_admin.has_change_permission(req, log_entry))
        self.assertFalse(log_admin.has_delete_permission(req, log_entry))

        # Manager immediately sees True in /api/me/permissions/ and can create customer
        self.client.logout()
        self.client.force_authenticate(user=self.manager)
        self.assertTrue(
            self.client.get(self.permissions_url).data["permissions"][
                "customer_master"
            ]["create_customer"]
        )
        created = self.client.post(customer_list_url, payload, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)

        # Idempotent seed does not overwrite administrator edits and warns on unknown user_type
        unrecognized = User.objects.create_user(
            username="unknown-role-user",
            password="SafePassword123!",
            user_type="unknown_legacy_role",
        )
        call_command("seed_role_permissions")
        perm.refresh_from_db()
        self.assertTrue(perm.is_allowed)
        self.assertEqual(unrecognized.groups.count(), 0)

    def test_future_module_and_action_scalability(self):
        """New modules/actions work in /api/me/permissions/ and enforcement."""
        cert_module = AppModule.objects.create(
            code="calibration_certificate",
            name="Calibration Certificate",
            display_order=6,
        )
        create_cert = AppAction.objects.create(
            module=cert_module,
            code="create_certificate",
            name="Create Certificate",
            action_type=AppAction.ActionType.CREATE,
            display_order=1,
        )
        GroupActionPermission.objects.create(
            group=Group.objects.get(name=TECHNICAL_MANAGER_GROUP),
            action=create_cert,
            is_allowed=True,
            updated_by=self.superuser,
        )

        self.client.force_authenticate(user=self.manager)
        resp = self.client.get(self.permissions_url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(
            resp.data["permissions"]["calibration_certificate"][
                "create_certificate"
            ]
        )
        self.assertTrue(
            has_action_permission(
                self.manager,
                "calibration_certificate",
                "create_certificate",
            )
        )
        self.assertFalse(
            has_action_permission(
                self.engineer,
                "calibration_certificate",
                "create_certificate",
            )
        )

    def test_equipment_activate_and_deactivate_permissions_are_enforced(self):
        """Activate and deactivate actions obey distinct Group permissions."""
        equipment = MasterEquipment.objects.create(
            equipment_name="Micrometer",
            equipment_id_number="MM-001",
            model_type_make_year="Mitutoyo",
            receipt_date="2026-11-15",
            date_placed_in_service="2026-11-20",
            range_size="0-25 mm",
            least_count="0.001 mm",
            declared_accuracy="±0.002 mm",
            measurement_uncertainty="±0.001 mm",
            last_calibration_date="2026-10-15",
            calibration_due_date="2027-10-15",
            calibration_from="NCL",
            calibration_certificate_number="NCL-001",
            calibrated_by="NCL",
            is_active=False,
        )
        status_url = reverse("equipment-status", args=[equipment.pk])

        activate_perm = GroupActionPermission.objects.get(
            group__name=TECHNICAL_MANAGER_GROUP,
            action__module__code="master_equipment",
            action__code="activate_equipment",
        )
        activate_perm.is_allowed = True
        activate_perm.updated_by = self.superuser
        activate_perm.save()

        self.client.force_authenticate(user=self.manager)
        activated = self.client.patch(
            status_url, {"is_active": True}, format="json"
        )
        self.assertEqual(activated.status_code, status.HTTP_200_OK)

        denied_deactivate = self.client.patch(
            status_url, {"is_active": False}, format="json"
        )
        self.assertEqual(
            denied_deactivate.status_code, status.HTTP_403_FORBIDDEN
        )

    def test_openapi_schema_includes_me_permissions(self):
        """OpenAPI schema exposes GET /api/me/permissions/."""
        response = self.client.get(reverse("schema"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("/api/me/permissions/", response.data["paths"])
