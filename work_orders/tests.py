"""Tests for work order and work order equipment APIs."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db.models import ProtectedError
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from customer_master.models import Customer
from master_equipment.models import MasterEquipment
from role_permissions.seed import sync_existing_users_to_groups

from .models import WorkOrder, WorkOrderEquipment


User = get_user_model()


class WorkOrderAPITests(APITestCase):
    """Verify work order creation, snapshots, RBAC, quantity rules, and CRUD."""

    def setUp(self):
        """Create role accounts, a customer, and master equipment records."""
        self.admin = User.objects.create_user(
            username="wo-admin",
            password="SafePassword123!",
            user_type=User.UserType.ADMIN,
            is_staff=False,
        )
        self.manager = User.objects.create_user(
            username="wo-manager",
            password="SafePassword123!",
            user_type=User.UserType.TECHNICAL_MANAGER,
        )
        self.engineer = User.objects.create_user(
            username="wo-engineer",
            password="SafePassword123!",
            user_type=User.UserType.CALIBRATION_ENGINEER,
        )
        sync_existing_users_to_groups(User, Group)

        self.customer = Customer.objects.create(
            customer_identification="CUST-WO-001",
            customer_name="Achal Industries",
            address_line_1="MIDC, Chinchwad",
            address_line_2="Pune - 411019",
            city="Pune",
            pin_code="411019",
            state="Maharashtra",
            country="India",
            gst_number="27AAAAA0000A1Z5",
            state_code="27",
            contact_person_name="Rohan Joshi",
            contact_number="9876543210",
            email="rohan@achal.example.com",
            po_number="PO-2027-001",
            created_by=self.admin,
            updated_by=self.admin,
        )

        self.master_eq_1 = MasterEquipment.objects.create(
            equipment_name="THREAD PLUG GAUGE",
            equipment_id_number="31107",
            model_type_make_year="SIZE MASTERS",
            receipt_date="2026-11-15",
            date_placed_in_service="2026-11-20",
            range_size='1 1/4" - 8 UN - 2B',
            least_count="0.01 mm",
            declared_accuracy="±0.02 mm",
            measurement_uncertainty="±0.005 mm",
            last_calibration_date="2026-10-15",
            calibration_due_date="2027-10-15",
            calibration_from="National Calibration Laboratory",
            calibration_certificate_number="NCL/CAL/2026/101",
            calibrated_by="NCL Authorized Lab",
            created_by=self.admin,
            updated_by=self.admin,
            is_active=True,
        )
        self.master_eq_2 = MasterEquipment.objects.create(
            equipment_name="THREAD PLUG GAUGE",
            equipment_id_number="31108",
            model_type_make_year="SIZE MASTERS",
            receipt_date="2026-11-15",
            date_placed_in_service="2026-11-20",
            range_size='1 1/8" - 8 UN - 2B',
            least_count="0.01 mm",
            declared_accuracy="±0.02 mm",
            measurement_uncertainty="±0.006 mm",
            last_calibration_date="2026-10-15",
            calibration_due_date="2027-10-15",
            calibration_from="National Calibration Laboratory",
            calibration_certificate_number="NCL/CAL/2026/102",
            calibrated_by="NCL Authorized Lab",
            created_by=self.admin,
            updated_by=self.admin,
            is_active=True,
        )
        self.list_url = reverse("work-order-list")

    def _build_equipment_item(self, master_eq, **overrides):
        """Return a valid nested equipment item payload."""
        payload = {
            "master_equipment": master_eq.pk,
            "equipment_certificate_name": "THREAD PLUG GAUGE 0-0",
            "equipment_reference_code": "277-9",
            "equipment_name": "THREAD PLUG GAUGE",
            "range_size_capacity": '1 1/4" - 8 UN - 2B',
            "least_count_step": "",
            "range_tolerance_details": '1 1/4" - 8 UN - 2B',
            "least_count_step_details": "",
            "grade_accuracy": "",
            "quantity": 1,
            "id_number": master_eq.equipment_id_number,
            "serial_number": "SG939SG941",
            "make_model": "SIZE MASTERS",
            "work_order_number": "277-9",
            "calibration_requirement": "C",
            "frequency_months": 240,
            "delivery_commitment_date": "2027-12-30",
            "part_number": "",
            "part_name": "",
            "drawing_number": "",
            "department": "",
            "condition_at_receipt": "Visually ok",
            "additional_information": "",
            "source_customer": "",
        }
        payload.update(overrides)
        return payload

    def _build_work_order_payload(self, **overrides):
        """Return a valid nested work order creation payload."""
        payload = {
            "customer": self.customer.pk,
            "certificate_customer_name": "Achal Industries",
            "billing_customer_name": "Achal Industries",
            "customer_address_line_1": "MIDC, Chinchwad",
            "customer_address_line_2": "Pune - 411019",
            "work_order_customer_name": "Achal Industries",
            "work_order_address_line_1": "MIDC, Chinchwad",
            "work_order_address_line_2": "Pune - 411019",
            "vo_number": "VO-2027-001",
            "challan_number": "Challan No 1878",
            "challan_date": "2027-01-01",
            "receipt_date": "2027-01-04",
            "quantity": 2,
            "received_by": "Geetanjali Bagale",
            "through_required_in_certificate": False,
            "remarks": "",
            "equipment_items": [
                self._build_equipment_item(self.master_eq_1),
                self._build_equipment_item(
                    self.master_eq_2,
                    equipment_reference_code="277-10",
                    range_size_capacity='1 1/8" - 8 UN - 2B',
                    range_tolerance_details='1 1/8" - 8 UN - 2B',
                    serial_number="SH112SH114",
                    work_order_number="277-10",
                ),
            ],
        }
        payload.update(overrides)
        return payload

    def test_admin_can_create_nested_work_order_with_symbols_preserved(self):
        """Create work order and equipment entries atomically with audit data."""
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            self.list_url,
            self._build_work_order_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], WorkOrder.Status.OPEN)
        self.assertEqual(response.data["equipment_count"], 2)
        self.assertEqual(len(response.data["equipment_items"]), 2)
        self.assertEqual(
            response.data["equipment_items"][0]["range_size_capacity"],
            '1 1/4" - 8 UN - 2B',
        )
        self.assertEqual(
            response.data["equipment_items"][0]["measurement_uncertainty"],
            "±0.005 mm",
        )

        wo = WorkOrder.objects.get(pk=response.data["id"])
        self.assertEqual(wo.created_by, self.admin)
        self.assertEqual(wo.updated_by, self.admin)
        self.assertEqual(wo.equipment_items.count(), 2)
        self.assertEqual(wo.equipment_items.first().created_by, self.admin)

    def test_customer_and_equipment_auto_populate_and_preserve_snapshots(self):
        """Omitted details auto-populate from masters and resist master edits."""
        self.client.force_authenticate(user=self.admin)
        payload = {
            "customer": self.customer.pk,
            "certificate_customer_name": "Achal Cert Override",
            "challan_number": "CH-AUTO-001",
            "challan_date": "2027-01-01",
            "receipt_date": "2027-01-02",
            "quantity": 1,
            "received_by": "Receiver",
            "equipment_items": [
                {
                    "master_equipment": self.master_eq_1.pk,
                    "quantity": 1,
                }
            ],
        }

        response = self.client.post(self.list_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            response.data["certificate_customer_name"],
            "Achal Cert Override",
        )
        self.assertEqual(
            response.data["billing_customer_name"],
            "Achal Industries",
        )
        self.assertEqual(
            response.data["work_order_address_line_1"],
            "MIDC, Chinchwad",
        )

        item = response.data["equipment_items"][0]
        self.assertEqual(item["equipment_name"], "THREAD PLUG GAUGE")
        self.assertEqual(item["equipment_certificate_name"], "THREAD PLUG GAUGE")
        self.assertEqual(item["id_number"], "31107")
        self.assertEqual(item["make_model"], "SIZE MASTERS")
        self.assertEqual(item["range_size_capacity"], '1 1/4" - 8 UN - 2B')
        self.assertEqual(item["least_count_step"], "0.01 mm")
        self.assertEqual(item["grade_accuracy"], "±0.02 mm")
        self.assertEqual(item["measurement_uncertainty"], "±0.005 mm")

        # Update master records and verify historical snapshots stay intact.
        self.customer.customer_name = "Renamed Industries"
        self.customer.address_line_1 = "New Industrial Park"
        self.customer.save()
        self.master_eq_1.equipment_name = "UPDATED MASTER NAME"
        self.master_eq_1.range_size = "0-500 mm"
        self.master_eq_1.save()

        detail_response = self.client.get(
            reverse("work-order-detail", args=[response.data["id"]])
        )
        self.assertEqual(detail_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            detail_response.data["billing_customer_name"],
            "Achal Industries",
        )
        self.assertEqual(
            detail_response.data["customer_address_line_1"],
            "MIDC, Chinchwad",
        )
        self.assertEqual(
            detail_response.data["equipment_items"][0]["equipment_name"],
            "THREAD PLUG GAUGE",
        )
        self.assertEqual(
            detail_response.data["equipment_items"][0]["range_size_capacity"],
            '1 1/4" - 8 UN - 2B',
        )

    def test_quantity_validation_for_open_and_draft_work_orders(self):
        """Enforce equipment count == quantity on open and <= quantity on draft."""
        self.client.force_authenticate(user=self.admin)

        # Open work order with fewer entries than quantity must fail.
        incomplete_open = self.client.post(
            self.list_url,
            self._build_work_order_payload(
                quantity=2,
                equipment_items=[self._build_equipment_item(self.master_eq_1)],
            ),
            format="json",
        )
        self.assertEqual(incomplete_open.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("equipment_items", incomplete_open.data)

        # More entries than quantity must always fail, even in draft.
        exceeding_draft = self.client.post(
            self.list_url,
            self._build_work_order_payload(
                status=WorkOrder.Status.DRAFT,
                quantity=1,
            ),
            format="json",
        )
        self.assertEqual(exceeding_draft.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("equipment_items", exceeding_draft.data)

        # Draft work order with partial entries succeeds.
        draft_response = self.client.post(
            self.list_url,
            self._build_work_order_payload(
                status=WorkOrder.Status.DRAFT,
                quantity=2,
                equipment_items=[self._build_equipment_item(self.master_eq_1)],
            ),
            format="json",
        )
        self.assertEqual(draft_response.status_code, status.HTTP_201_CREATED)
        wo_id = draft_response.data["id"]

        # Transitioning incomplete draft to open must fail.
        premature_open = self.client.patch(
            reverse("work-order-detail", args=[wo_id]),
            {"status": WorkOrder.Status.OPEN},
            format="json",
        )
        self.assertEqual(premature_open.status_code, status.HTTP_400_BAD_REQUEST)

        # Add the second equipment item via nested endpoint.
        eq_list_url = reverse("work-order-equipment-list", args=[wo_id])
        add_second = self.client.post(
            eq_list_url,
            self._build_equipment_item(self.master_eq_2),
            format="json",
        )
        self.assertEqual(add_second.status_code, status.HTTP_201_CREATED)

        # Adding a third item beyond quantity=2 must fail.
        add_third = self.client.post(
            eq_list_url,
            self._build_equipment_item(self.master_eq_1),
            format="json",
        )
        self.assertEqual(add_third.status_code, status.HTTP_400_BAD_REQUEST)

        # Now draft can transition to open.
        opened = self.client.patch(
            reverse("work-order-detail", args=[wo_id]),
            {"status": WorkOrder.Status.OPEN},
            format="json",
        )
        self.assertEqual(opened.status_code, status.HTTP_200_OK)
        self.assertEqual(opened.data["status"], WorkOrder.Status.OPEN)

        # Reducing quantity below active count (2) must fail.
        reduce_qty = self.client.patch(
            reverse("work-order-detail", args=[wo_id]),
            {"quantity": 1},
            format="json",
        )
        self.assertEqual(reduce_qty.status_code, status.HTTP_400_BAD_REQUEST)

    def test_nested_creation_rolls_back_on_equipment_error(self):
        """Atomic transaction prevents partial WorkOrder creation on failure."""
        self.client.force_authenticate(user=self.admin)

        # Validation error in second item leaves zero WorkOrders.
        bad_payload = self._build_work_order_payload(
            equipment_items=[
                self._build_equipment_item(self.master_eq_1),
                self._build_equipment_item(self.master_eq_2, quantity=0),
            ]
        )
        response = self.client.post(self.list_url, bad_payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(WorkOrder.objects.count(), 0)
        self.assertEqual(WorkOrderEquipment.objects.count(), 0)

        # Runtime DB error on second item also rolls back the WorkOrder row.
        with patch.object(
            WorkOrderEquipment.objects,
            "create",
            side_effect=[
                WorkOrderEquipment(
                    master_equipment=self.master_eq_1,
                    equipment_certificate_name="A",
                    equipment_name="A",
                    quantity=1,
                ),
                RuntimeError("Simulated database failure"),
            ],
        ):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    self.list_url,
                    self._build_work_order_payload(),
                    format="json",
                )

        self.assertEqual(WorkOrder.objects.count(), 0)
        self.assertEqual(WorkOrderEquipment.objects.count(), 0)

    def test_role_based_permissions_for_work_orders_and_equipment(self):
        """Enforce default matrix: admin create/delete, manager update, engineer read."""
        self.client.force_authenticate(user=self.admin)
        created = self.client.post(
            self.list_url,
            self._build_work_order_payload(),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        wo_id = created.data["id"]
        eq_id = created.data["equipment_items"][0]["id"]

        wo_detail_url = reverse("work-order-detail", args=[wo_id])
        eq_list_url = reverse("work-order-equipment-list", args=[wo_id])
        eq_detail_url = reverse(
            "work-order-equipment-detail", args=[wo_id, eq_id]
        )

        # Calibration engineer: read-only access.
        self.client.force_authenticate(user=self.engineer)
        self.assertEqual(
            self.client.get(self.list_url).status_code, status.HTTP_200_OK
        )
        self.assertEqual(
            self.client.get(wo_detail_url).status_code, status.HTTP_200_OK
        )
        self.assertEqual(
            self.client.get(eq_list_url).status_code, status.HTTP_200_OK
        )
        self.assertEqual(
            self.client.get(eq_detail_url).status_code, status.HTTP_200_OK
        )
        self.assertEqual(
            self.client.post(
                self.list_url, self._build_work_order_payload(), format="json"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(
                wo_detail_url, {"remarks": "Updated"}, format="json"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(
                eq_detail_url, {"department": "QA"}, format="json"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(wo_detail_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Technical manager: can edit, cannot create or delete by default.
        self.client.force_authenticate(user=self.manager)
        self.assertEqual(
            self.client.post(
                self.list_url, self._build_work_order_payload(), format="json"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(
                eq_list_url,
                self._build_equipment_item(self.master_eq_1),
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(
                wo_detail_url, {"remarks": "Manager note"}, format="json"
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.patch(
                eq_detail_url, {"department": "Metrology"}, format="json"
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.delete(eq_detail_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(wo_detail_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Admin: can soft-delete equipment entry and work order.
        self.client.force_authenticate(user=self.admin)
        del_eq = self.client.delete(eq_detail_url)
        self.assertEqual(del_eq.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(
            WorkOrderEquipment.objects.get(pk=eq_id).is_active
        )
        # Active list only shows the remaining 1 item.
        self.assertEqual(
            self.client.get(eq_list_url).data["count"],
            1,
        )
        self.assertEqual(
            self.client.get(wo_detail_url).data["equipment_count"],
            1,
        )

        del_wo = self.client.delete(wo_detail_url)
        self.assertEqual(del_wo.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(WorkOrder.objects.get(pk=wo_id).is_active)
        self.assertEqual(self.client.get(self.list_url).data["count"], 0)
        self.assertEqual(
            self.client.get(self.list_url, {"is_active": "false"}).data[
                "count"
            ],
            1,
        )

    def test_protect_constraints_and_field_validation(self):
        """Enforce PROTECT on master FKs and validate dates/quantities."""
        self.client.force_authenticate(user=self.admin)
        created = self.client.post(
            self.list_url,
            self._build_work_order_payload(),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)

        with self.assertRaises(ProtectedError):
            self.customer.delete()
        with self.assertRaises(ProtectedError):
            self.master_eq_1.delete()

        # Reject invalid dates, non-positive quantity/frequency, and inactive customer.
        inactive_customer = Customer.objects.create(
            customer_identification="CUST-INACTIVE-WO",
            customer_name="Inactive Co",
            address_line_1="Addr 1",
            address_line_2="Addr 2",
            city="Pune",
            pin_code="411001",
            state="Maharashtra",
            country="India",
            gst_number="27BBBBB0000B1Z5",
            state_code="27",
            contact_person_name="Person",
            contact_number="9876543211",
            email="inactive@example.com",
            po_number="PO-INACTIVE",
            is_active=False,
        )
        bad_customer_resp = self.client.post(
            self.list_url,
            self._build_work_order_payload(customer=inactive_customer.pk),
            format="json",
        )
        self.assertEqual(
            bad_customer_resp.status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assertIn("customer", bad_customer_resp.data)

        bad_dates_resp = self.client.post(
            self.list_url,
            self._build_work_order_payload(
                challan_date="2027-99-99",
                equipment_items=[
                    self._build_equipment_item(
                        self.master_eq_1,
                        frequency_months=0,
                        delivery_commitment_date="invalid-date",
                    ),
                    self._build_equipment_item(self.master_eq_2),
                ],
            ),
            format="json",
        )
        self.assertEqual(bad_dates_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("challan_date", bad_dates_resp.data)
        self.assertIn("equipment_items", bad_dates_resp.data)

    def test_search_filter_pagination_and_schema(self):
        """Support search, status/customer filtering, pagination, and OpenAPI."""
        self.client.force_authenticate(user=self.admin)
        self.client.post(
            self.list_url,
            self._build_work_order_payload(
                challan_number="CH-FILTER-1",
                vo_number="VO-FILTER-1",
            ),
            format="json",
        )
        self.client.post(
            self.list_url,
            self._build_work_order_payload(
                challan_number="CH-OTHER-2",
                vo_number="VO-OTHER-2",
                status=WorkOrder.Status.DRAFT,
                quantity=1,
                equipment_items=[self._build_equipment_item(self.master_eq_1)],
            ),
            format="json",
        )

        search_resp = self.client.get(
            self.list_url, {"search": "CH-FILTER-1"}
        )
        self.assertEqual(search_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(search_resp.data["count"], 1)

        status_resp = self.client.get(
            self.list_url, {"status": WorkOrder.Status.DRAFT}
        )
        self.assertEqual(status_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(status_resp.data["count"], 1)

        paged_resp = self.client.get(self.list_url, {"page_size": 1})
        self.assertEqual(paged_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(paged_resp.data["count"], 2)
        self.assertEqual(len(paged_resp.data["results"]), 1)

        schema_resp = self.client.get(reverse("schema"))
        self.assertEqual(schema_resp.status_code, status.HTTP_200_OK)
        self.assertIn("/api/work-orders/", schema_resp.data["paths"])
        self.assertIn(
            "/api/work-orders/{work_order_pk}/equipment/",
            schema_resp.data["paths"],
        )
