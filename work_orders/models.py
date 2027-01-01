"""Database models for work orders and work order equipment entries."""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from customer_master.models import Customer
from master_equipment.models import MasterEquipment


class WorkOrder(models.Model):
    """Calibration work order linked to a customer master record."""

    class Status(models.TextChoices):
        """Lifecycle statuses for a work order."""

        DRAFT = "draft", "Draft"
        OPEN = "open", "Open"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="work_orders",
    )
    certificate_customer_name = models.CharField(max_length=255, db_index=True)
    billing_customer_name = models.CharField(max_length=255, db_index=True)
    customer_address_line_1 = models.CharField(max_length=255)
    customer_address_line_2 = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )
    work_order_customer_name = models.CharField(max_length=255, db_index=True)
    work_order_address_line_1 = models.CharField(max_length=255)
    work_order_address_line_2 = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )
    vo_number = models.CharField(
        max_length=100,
        blank=True,
        default="",
        db_index=True,
    )
    challan_number = models.CharField(max_length=100, db_index=True)
    challan_date = models.DateField(db_index=True)
    receipt_date = models.DateField(db_index=True)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    received_by = models.CharField(max_length=150)
    through_required_in_certificate = models.BooleanField(default=False)
    remarks = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
        db_index=True,
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="created_work_orders",
        null=True,
        blank=True,
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="updated_work_orders",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name="work_order_quantity_gte_1",
            ),
        ]

    def __str__(self):
        """Return a readable identifier for the work order."""
        return f"WO-{self.pk} ({self.challan_number})"


class WorkOrderEquipment(models.Model):
    """Individual instrument/equipment line belonging to a work order."""

    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.PROTECT,
        related_name="equipment_items",
    )
    master_equipment = models.ForeignKey(
        MasterEquipment,
        on_delete=models.PROTECT,
        related_name="work_order_equipment_items",
    )
    equipment_certificate_name = models.CharField(max_length=255)
    equipment_reference_code = models.CharField(
        max_length=100,
        blank=True,
        default="",
        db_index=True,
    )
    equipment_name = models.CharField(max_length=255, db_index=True)
    range_size_capacity = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )
    least_count_step = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )
    range_tolerance_details = models.TextField(blank=True, default="")
    least_count_step_details = models.TextField(blank=True, default="")
    grade_accuracy = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )
    measurement_uncertainty = models.TextField(blank=True, default="")
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    id_number = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_index=True,
    )
    serial_number = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_index=True,
    )
    make_model = models.CharField(max_length=255, blank=True, default="")
    work_order_number = models.CharField(
        max_length=100,
        blank=True,
        default="",
        db_index=True,
    )
    calibration_requirement = models.CharField(
        max_length=50,
        blank=True,
        default="",
    )
    frequency_months = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
    )
    delivery_commitment_date = models.DateField(
        null=True,
        blank=True,
        db_index=True,
    )
    part_number = models.CharField(max_length=255, blank=True, default="")
    part_name = models.CharField(max_length=255, blank=True, default="")
    drawing_number = models.CharField(max_length=255, blank=True, default="")
    department = models.CharField(max_length=255, blank=True, default="")
    condition_at_receipt = models.TextField(blank=True, default="")
    additional_information = models.TextField(blank=True, default="")
    source_customer = models.CharField(max_length=255, blank=True, default="")

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="created_work_order_equipment",
        null=True,
        blank=True,
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="updated_work_order_equipment",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name="work_order_equipment_quantity_gte_1",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(frequency_months__isnull=True)
                    | models.Q(frequency_months__gte=1)
                ),
                name="work_order_equipment_frequency_months_gte_1_or_null",
            ),
        ]

    def __str__(self):
        """Return a readable identifier for the equipment entry."""
        return f"{self.equipment_name} ({self.id_number or self.pk})"
