"""Master equipment reference-standard records."""

from django.conf import settings
from django.db import models


class MasterEquipment(models.Model):
    """Organization master and reference equipment information."""

    equipment_name = models.CharField(max_length=255, db_index=True)
    equipment_id_number = models.CharField(max_length=255, db_index=True)
    model_type_make_year = models.CharField(max_length=255)
    receipt_date = models.DateField()
    date_placed_in_service = models.DateField()
    range_size = models.CharField(max_length=255)
    least_count = models.CharField(max_length=100)
    declared_accuracy = models.TextField()
    measurement_uncertainty = models.TextField()
    last_calibration_date = models.DateField()
    calibration_due_date = models.DateField()
    calibration_from = models.CharField(max_length=255, db_index=True)
    calibration_certificate_number = models.CharField(max_length=255, db_index=True)
    calibrated_by = models.TextField()

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="created_master_equipment",
        null=True,
        blank=True,
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="updated_master_equipment",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ["equipment_name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(date_placed_in_service__gte=models.F("receipt_date")),
                name="equipment_service_date_not_before_receipt",
            ),
            models.CheckConstraint(
                condition=models.Q(calibration_due_date__gt=models.F("last_calibration_date")),
                name="equipment_due_after_last_calibration",
            ),
        ]

    def __str__(self):
        return f"{self.equipment_name} ({self.equipment_id_number})"

    def save(self, *args, **kwargs):
        """Trim fields with text-normalization requirements."""
        self.equipment_name = self.equipment_name.strip()
        self.equipment_id_number = self.equipment_id_number.strip()
        self.model_type_make_year = self.model_type_make_year.strip()
        self.range_size = self.range_size.strip()
        self.least_count = self.least_count.strip()
        self.calibration_from = self.calibration_from.strip()
        self.calibration_certificate_number = (
            self.calibration_certificate_number.strip()
        )
        super().save(*args, **kwargs)
