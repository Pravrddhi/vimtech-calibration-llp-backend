from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from role_permissions.seed import sync_existing_users_to_groups

from .models import MasterEquipment


User = get_user_model()

EQUIPMENT_DATA = {
    "equipment_name": "Digital Vernier Caliper",
    "equipment_id_number": "VC/2026/001",
    "model_type_make_year": "Mitutoyo 500-196-30 / 2024",
    "receipt_date": "2026-11-15",
    "date_placed_in_service": "2026-11-20",
    "range_size": "0-150 mm",
    "least_count": "0.01 mm",
    "declared_accuracy": "±0.02 mm",
    "measurement_uncertainty": "±0.005 mm",
    "last_calibration_date": "2026-10-15",
    "calibration_due_date": "2027-10-15",
    "calibration_from": "National Calibration Laboratory",
    "calibration_certificate_number": "NCL/CAL/2026/001",
    "calibrated_by": "NCL Authorized Calibration Laboratory",
}


class MasterEquipmentAPITests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="equipment-admin",
            password="TestPass123!",
            user_type=User.UserType.ADMIN,
            is_staff=False,
        )
        self.manager = User.objects.create_user(
            username="equipment-manager",
            password="TestPass123!",
            user_type=User.UserType.TECHNICAL_MANAGER,
        )
        self.engineer = User.objects.create_user(
            username="equipment-engineer",
            password="TestPass123!",
            user_type=User.UserType.CALIBRATION_ENGINEER,
        )
        sync_existing_users_to_groups(User, Group)
        self.list_url = reverse("equipment-list")

    def test_admin_registers_inactive_equipment_and_manager_cannot_create(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            self.list_url,
            {**EQUIPMENT_DATA, "equipment_id_number": "VC/ADMIN/001"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        equipment = MasterEquipment.objects.get(
            equipment_id_number="VC/ADMIN/001"
        )
        self.assertFalse(equipment.is_active)
        self.assertEqual(equipment.created_by, self.admin)
        self.assertEqual(equipment.updated_by, self.admin)

        self.client.force_authenticate(user=self.manager)
        denied_create = self.client.post(
            self.list_url,
            {**EQUIPMENT_DATA, "equipment_id_number": "VC/MANAGER/001"},
            format="json",
        )
        self.assertEqual(denied_create.status_code, status.HTTP_403_FORBIDDEN)

        allowed_update = self.client.patch(
            reverse("equipment-detail", args=[equipment.pk]),
            {"least_count": "0.02 mm"},
            format="json",
        )
        self.assertEqual(allowed_update.status_code, status.HTTP_200_OK)

    def test_engineer_cannot_register_or_update(self):
        self.client.force_authenticate(user=self.engineer)
        create = self.client.post(
            self.list_url,
            EQUIPMENT_DATA,
            format="json",
        )
        self.assertEqual(create.status_code, status.HTTP_403_FORBIDDEN)

    def test_engineer_can_read(self):
        equipment = MasterEquipment.objects.create(
            **EQUIPMENT_DATA,
            created_by=self.admin,
            updated_by=self.admin,
        )
        self.client.force_authenticate(user=self.engineer)
        response = self.client.get(
            reverse("equipment-detail", args=[equipment.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_manager_cannot_change_status_but_admin_can(self):
        equipment = MasterEquipment.objects.create(
            **EQUIPMENT_DATA,
            created_by=self.admin,
            updated_by=self.admin,
        )
        url = reverse("equipment-status", args=[equipment.pk])

        self.client.force_authenticate(user=self.manager)
        denied = self.client.patch(url, {"is_active": True}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.admin)
        activated = self.client.patch(url, {"is_active": True}, format="json")
        self.assertEqual(activated.status_code, status.HTTP_200_OK)
        equipment.refresh_from_db()
        self.assertTrue(equipment.is_active)
        self.assertEqual(equipment.updated_by, self.admin)

    def test_date_relationship_validation(self):
        self.client.force_authenticate(user=self.admin)
        bad_service = self.client.post(
            self.list_url,
            {
                **EQUIPMENT_DATA,
                "equipment_id_number": "VC/BAD-SERVICE",
                "date_placed_in_service": "2026-11-01",
            },
            format="json",
        )
        bad_due = self.client.post(
            self.list_url,
            {
                **EQUIPMENT_DATA,
                "equipment_id_number": "VC/BAD-DUE",
                "calibration_due_date": "2026-10-15",
            },
            format="json",
        )
        self.assertEqual(bad_service.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("date_placed_in_service", bad_service.data)
        self.assertEqual(bad_due.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("calibration_due_date", bad_due.data)

    def test_admin_delete_soft_deactivates_record(self):
        equipment = MasterEquipment.objects.create(
            **EQUIPMENT_DATA,
            created_by=self.admin,
            updated_by=self.admin,
        )
        self.client.force_authenticate(user=self.admin)
        response = self.client.delete(
            reverse("equipment-detail", args=[equipment.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        equipment.refresh_from_db()
        self.assertFalse(equipment.is_active)
