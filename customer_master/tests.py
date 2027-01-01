"""Tests for customer master API behavior."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from role_permissions.seed import sync_existing_users_to_groups

from .models import Customer


User = get_user_model()

CUSTOMER_DATA = {
    "customer_identification": "CUST-0001",
    "customer_name": "ABC Engineering Pvt Ltd",
    "address_line_1": "Industrial Area, Phase 1",
    "address_line_2": "MIDC",
    "city": "Pune",
    "pin_code": "041101",
    "state": "Maharashtra",
    "country": "India",
    "gst_number": "27AAAAA0000A1Z5",
    "state_code": "27",
    "contact_person_name": "Rahul Sharma",
    "contact_number": "9876543210",
    "email": "rahul@example.com",
    "po_number": "PO-2026-001",
}


class CustomerMasterAPITests(APITestCase):
    """Verify customer validation, permissions, search, and audit behavior."""

    def setUp(self):
        """Create users for each customer master role."""
        self.admin = User.objects.create_user(
            username="customer-admin",
            password="safe-test-password-123",
            user_type=User.UserType.ADMIN,
            is_staff=False,
        )
        self.manager = User.objects.create_user(
            username="customer-manager",
            password="safe-test-password-123",
            user_type=User.UserType.TECHNICAL_MANAGER,
        )
        self.engineer = User.objects.create_user(
            username="customer-engineer",
            password="safe-test-password-123",
            user_type=User.UserType.CALIBRATION_ENGINEER,
        )
        sync_existing_users_to_groups(User, Group)
        self.list_url = reverse("customer-list")

    def create_customer(self, **overrides):
        """Persist a customer with valid defaults."""
        return Customer.objects.create(
            **{**CUSTOMER_DATA, **overrides}
        )

    def test_admin_can_register_customer_and_manager_is_denied_by_default(self):
        """By default only admin may create customers; manager gets 403."""
        admin_payload = {
            **CUSTOMER_DATA,
            "customer_identification": "CUST-ADMIN",
            "gst_number": "27BBBBB0000B1Z5",
        }
        self.client.force_authenticate(user=self.admin)
        admin_response = self.client.post(
            self.list_url, admin_payload, format="json"
        )

        self.assertEqual(admin_response.status_code, status.HTTP_201_CREATED)
        customer = Customer.objects.get(customer_identification="CUST-ADMIN")
        self.assertEqual(customer.created_by, self.admin)
        self.assertEqual(customer.updated_by, self.admin)

        manager_payload = {
            **CUSTOMER_DATA,
            "customer_identification": "CUST-MANAGER",
            "gst_number": "27CCCCC0000C1Z5",
        }
        self.client.force_authenticate(user=self.manager)
        manager_response = self.client.post(
            self.list_url, manager_payload, format="json"
        )
        self.assertEqual(manager_response.status_code, status.HTTP_403_FORBIDDEN)

    def test_engineer_can_read_but_cannot_write(self):
        """Calibration engineers have read-only customer access."""
        customer = self.create_customer()
        self.client.force_authenticate(user=self.engineer)

        detail = self.client.get(
            reverse("customer-detail", args=[customer.pk])
        )
        create = self.client.post(
            self.list_url,
            {**CUSTOMER_DATA, "customer_identification": "CUST-NEW"},
            format="json",
        )

        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(create.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_deactivates_customer_and_manager_cannot(self):
        """Only an application admin may soft-delete a customer."""
        customer = self.create_customer()
        detail_url = reverse("customer-detail", args=[customer.pk])
        self.client.force_authenticate(user=self.manager)
        denied = self.client.delete(detail_url)
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.admin)
        deleted = self.client.delete(detail_url)

        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)
        customer.refresh_from_db()
        self.assertFalse(customer.is_active)
        self.assertEqual(customer.updated_by, self.admin)

    def test_inactive_users_cannot_access_customer_api(self):
        """Reject inactive users even if a test client authenticates them."""
        inactive_user = User.objects.create_user(
            username="inactive-customer-user",
            password="safe-test-password-123",
            is_active=False,
        )
        self.client.force_authenticate(user=inactive_user)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_search_is_case_insensitive_and_only_returns_matching_names(self):
        """Search customer names in the database with partial matching."""
        matching = self.create_customer()
        self.create_customer(
            customer_identification="CUST-OTHER",
            customer_name="Other Industries",
            gst_number="27DDDDD0000D1Z5",
        )
        self.client.force_authenticate(user=self.engineer)

        response = self.client.get(self.list_url, {"search": "engineering"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], matching.pk)

    def test_list_defaults_to_active_and_can_filter_inactive(self):
        """Keep inactive customers out of the default list but filterable."""
        active = self.create_customer()
        inactive = self.create_customer(
            customer_identification="CUST-INACTIVE",
            customer_name="Inactive Customer",
            gst_number="27EEEEE0000E1Z5",
            is_active=False,
        )
        self.client.force_authenticate(user=self.engineer)

        default_response = self.client.get(self.list_url)
        inactive_response = self.client.get(
            self.list_url,
            {"is_active": "false"},
        )

        self.assertEqual(default_response.data["count"], 1)
        self.assertEqual(default_response.data["results"][0]["id"], active.pk)
        self.assertEqual(inactive_response.data["count"], 1)
        self.assertEqual(
            inactive_response.data["results"][0]["id"],
            inactive.pk,
        )

    def test_list_is_paginated(self):
        """Return at most one page of records with a working page parameter."""
        for index in range(21):
            gst_suffix = str(index) if index < 10 else chr(ord("A") + index - 10)
            self.create_customer(
                customer_identification=f"CUST-PAGE-{index}",
                customer_name=f"Customer {index:02}",
                gst_number=f"27AAAAA0000A1Z{gst_suffix}",
            )
        self.client.force_authenticate(user=self.engineer)

        first_page = self.client.get(self.list_url)
        second_page = self.client.get(self.list_url, {"page": 2})

        self.assertEqual(first_page.data["count"], 21)
        self.assertEqual(len(first_page.data["results"]), 20)
        self.assertEqual(len(second_page.data["results"]), 1)

    def test_manager_update_changes_updater_but_not_creator(self):
        """Record the updating user without allowing audit reassignment."""
        customer = self.create_customer(
            created_by=self.admin,
            updated_by=self.admin,
        )
        self.client.force_authenticate(user=self.manager)

        response = self.client.patch(
            reverse("customer-detail", args=[customer.pk]),
            {
                "customer_name": "ABC Engineering Updated",
                "created_by": self.manager.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        customer.refresh_from_db()
        self.assertEqual(customer.customer_name, "ABC Engineering Updated")
        self.assertEqual(customer.created_by, self.admin)
        self.assertEqual(customer.updated_by, self.manager)

    def test_contact_number_and_state_code_are_validated(self):
        """Reject malformed mobile numbers and GST state-code mismatches."""
        self.client.force_authenticate(user=self.admin)

        invalid_contact = self.client.post(
            self.list_url,
            {**CUSTOMER_DATA, "contact_number": "98765-43210"},
            format="json",
        )
        invalid_state_code = self.client.post(
            self.list_url,
            {**CUSTOMER_DATA, "state_code": "29"},
            format="json",
        )

        self.assertEqual(invalid_contact.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("contact_number", invalid_contact.data)
        self.assertEqual(
            invalid_state_code.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn("state_code", invalid_state_code.data)

    def test_invalid_gst_and_duplicate_customer_identifier_are_rejected(self):
        """Validate GSTIN structure and customer identification uniqueness."""
        self.create_customer()
        self.client.force_authenticate(user=self.admin)

        invalid_gst = self.client.post(
            self.list_url,
            {
                **CUSTOMER_DATA,
                "customer_identification": "CUST-INVALID-GST",
                "gst_number": "not-a-valid-gstin",
            },
            format="json",
        )
        duplicate_identification = self.client.post(
            self.list_url,
            {
                **CUSTOMER_DATA,
                "gst_number": "27FFFFF0000F1Z5",
            },
            format="json",
        )

        self.assertEqual(invalid_gst.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("gst_number", invalid_gst.data)
        self.assertEqual(
            duplicate_identification.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn("customer_identification", duplicate_identification.data)

    def test_duplicate_gst_number_is_rejected(self):
        """Enforce GST uniqueness at the API boundary."""
        self.create_customer()
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            self.list_url,
            {
                **CUSTOMER_DATA,
                "customer_identification": "CUST-DUPLICATE-GST",
                "gst_number": "27aaaaa0000a1z5",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("gst_number", response.data)

    def test_read_only_audit_and_status_fields_cannot_be_submitted(self):
        """Ignore client-supplied audit metadata and active status."""
        self.client.force_authenticate(user=self.admin)
        payload = {
            **CUSTOMER_DATA,
            "created_by": self.manager.pk,
            "updated_by": self.manager.pk,
            "is_active": False,
        }

        response = self.client.post(self.list_url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        customer = Customer.objects.get(pk=response.data["id"])
        self.assertEqual(customer.created_by, self.admin)
        self.assertEqual(customer.updated_by, self.admin)
        self.assertTrue(customer.is_active)
