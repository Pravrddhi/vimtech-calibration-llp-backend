"""Serialization, auto-population, and validation for work orders."""

from django.db import transaction
from rest_framework import serializers

from .models import WorkOrder, WorkOrderEquipment


CUSTOMER_SNAPSHOT_FIELD_MAP = {
    "certificate_customer_name": "customer_name",
    "billing_customer_name": "customer_name",
    "customer_address_line_1": "address_line_1",
    "customer_address_line_2": "address_line_2",
    "work_order_customer_name": "customer_name",
    "work_order_address_line_1": "address_line_1",
    "work_order_address_line_2": "address_line_2",
}

REQUIRED_WORK_ORDER_TEXT_FIELDS = (
    "certificate_customer_name",
    "billing_customer_name",
    "customer_address_line_1",
    "work_order_customer_name",
    "work_order_address_line_1",
    "challan_number",
    "received_by",
)

MASTER_EQUIPMENT_SNAPSHOT_FIELD_MAP = {
    "equipment_name": "equipment_name",
    "id_number": "equipment_id_number",
    "make_model": "model_type_make_year",
    "range_size_capacity": "range_size",
    "least_count_step": "least_count",
    "grade_accuracy": "declared_accuracy",
    "measurement_uncertainty": "measurement_uncertainty",
}


class WorkOrderEquipmentSerializer(serializers.ModelSerializer):
    """Validate equipment entries and auto-populate master equipment defaults."""

    equipment_certificate_name = serializers.CharField(
        max_length=255,
        required=False,
    )
    equipment_name = serializers.CharField(
        max_length=255,
        required=False,
    )
    quantity = serializers.IntegerField(min_value=1)
    frequency_months = serializers.IntegerField(
        min_value=1,
        required=False,
        allow_null=True,
    )
    delivery_commitment_date = serializers.DateField(
        required=False,
        allow_null=True,
    )

    class Meta:
        model = WorkOrderEquipment
        fields = (
            "id",
            "work_order",
            "master_equipment",
            "equipment_certificate_name",
            "equipment_reference_code",
            "equipment_name",
            "range_size_capacity",
            "least_count_step",
            "range_tolerance_details",
            "least_count_step_details",
            "grade_accuracy",
            "measurement_uncertainty",
            "quantity",
            "id_number",
            "serial_number",
            "make_model",
            "work_order_number",
            "calibration_requirement",
            "frequency_months",
            "delivery_commitment_date",
            "part_number",
            "part_name",
            "drawing_number",
            "department",
            "condition_at_receipt",
            "additional_information",
            "source_customer",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
            "is_active",
        )
        read_only_fields = (
            "id",
            "work_order",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
            "is_active",
        )

    def validate_equipment_name(self, value):
        """Reject blank equipment names while preserving symbols."""
        if not value.strip():
            raise serializers.ValidationError("This field may not be blank.")
        return value

    def validate_equipment_certificate_name(self, value):
        """Reject blank certificate names while preserving symbols."""
        if not value.strip():
            raise serializers.ValidationError("This field may not be blank.")
        return value

    def validate(self, attrs):
        """Auto-populate omitted equipment fields from the master record."""
        if self.instance is None:
            master = attrs.get("master_equipment")
            if master is not None:
                for target_field, source_attr in MASTER_EQUIPMENT_SNAPSHOT_FIELD_MAP.items():
                    if target_field not in attrs:
                        attrs[target_field] = getattr(master, source_attr)
                if "equipment_certificate_name" not in attrs:
                    attrs["equipment_certificate_name"] = attrs.get(
                        "equipment_name",
                        master.equipment_name,
                    )

            for required_field in ("equipment_name", "equipment_certificate_name"):
                value = attrs.get(required_field, "")
                if not str(value).strip():
                    raise serializers.ValidationError(
                        {required_field: "This field may not be blank."}
                    )

        return attrs


class WorkOrderSerializer(serializers.ModelSerializer):
    """Validate work orders, customer snapshots, and nested equipment entries."""

    certificate_customer_name = serializers.CharField(
        max_length=255,
        required=False,
    )
    billing_customer_name = serializers.CharField(
        max_length=255,
        required=False,
    )
    customer_address_line_1 = serializers.CharField(
        max_length=255,
        required=False,
    )
    customer_address_line_2 = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
    )
    work_order_customer_name = serializers.CharField(
        max_length=255,
        required=False,
    )
    work_order_address_line_1 = serializers.CharField(
        max_length=255,
        required=False,
    )
    work_order_address_line_2 = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
    )
    quantity = serializers.IntegerField(min_value=1)
    equipment_items = WorkOrderEquipmentSerializer(many=True, required=False)
    equipment_count = serializers.SerializerMethodField()

    class Meta:
        model = WorkOrder
        fields = (
            "id",
            "customer",
            "certificate_customer_name",
            "billing_customer_name",
            "customer_address_line_1",
            "customer_address_line_2",
            "work_order_customer_name",
            "work_order_address_line_1",
            "work_order_address_line_2",
            "vo_number",
            "challan_number",
            "challan_date",
            "receipt_date",
            "quantity",
            "received_by",
            "through_required_in_certificate",
            "remarks",
            "status",
            "equipment_items",
            "equipment_count",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
            "is_active",
        )
        read_only_fields = (
            "id",
            "equipment_count",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
            "is_active",
        )

    def get_equipment_count(self, obj) -> int:
        """Return the number of active equipment lines attached to the work order."""
        return sum(1 for item in obj.equipment_items.all() if item.is_active)

    def to_representation(self, instance):
        """Exclude soft-deleted equipment items from nested work order output."""
        data = super().to_representation(instance)
        data["equipment_items"] = [
            item for item in data.get("equipment_items", []) if item.get("is_active", True)
        ]
        return data

    def validate_customer(self, customer):
        """Reject deactivated customer master records on create or reassignment."""
        if (
            self.instance is None or self.instance.customer_id != customer.pk
        ) and not customer.is_active:
            raise serializers.ValidationError(
                "Selected customer is inactive."
            )
        return customer

    def validate(self, attrs):
        """Auto-populate customer snapshot defaults and enforce quantity rules."""
        if self.instance is None:
            customer = attrs.get("customer")
            if customer is not None:
                for target_field, source_attr in CUSTOMER_SNAPSHOT_FIELD_MAP.items():
                    if target_field not in attrs:
                        attrs[target_field] = getattr(customer, source_attr)

            errors = {}
            for field_name in REQUIRED_WORK_ORDER_TEXT_FIELDS:
                if not str(attrs.get(field_name, "")).strip():
                    errors[field_name] = "This field may not be blank."
            if errors:
                raise serializers.ValidationError(errors)

            items = attrs.get("equipment_items", [])
            quantity = attrs["quantity"]
            wo_status = attrs.get("status", WorkOrder.Status.OPEN)

            if len(items) > quantity:
                raise serializers.ValidationError({
                    "equipment_items": (
                        f"Number of equipment entries ({len(items)}) cannot "
                        f"exceed work order quantity ({quantity})."
                    )
                })
            if wo_status != WorkOrder.Status.DRAFT and len(items) != quantity:
                raise serializers.ValidationError({
                    "equipment_items": (
                        f"Expected {quantity} equipment entries for status "
                        f"'{wo_status}', got {len(items)}."
                    )
                })
            return attrs

        if "equipment_items" in attrs:
            raise serializers.ValidationError({
                "equipment_items": (
                    "Use the /equipment/ endpoints to add, update, or remove "
                    "equipment entries."
                )
            })

        errors = {}
        for field_name in REQUIRED_WORK_ORDER_TEXT_FIELDS:
            if field_name in attrs and not str(attrs[field_name]).strip():
                errors[field_name] = "This field may not be blank."
        if errors:
            raise serializers.ValidationError(errors)

        new_quantity = attrs.get("quantity", self.instance.quantity)
        new_status = attrs.get("status", self.instance.status)
        active_count = self.instance.equipment_items.filter(
            is_active=True
        ).count()

        if new_quantity < active_count:
            raise serializers.ValidationError({
                "quantity": (
                    "Quantity cannot be less than the number of active "
                    f"equipment entries ({active_count})."
                )
            })

        status_changed_to_final = (
            "status" in attrs
            and attrs["status"] != self.instance.status
            and new_status in {WorkOrder.Status.OPEN, WorkOrder.Status.COMPLETED}
        )
        quantity_changed_while_non_draft = (
            "quantity" in attrs
            and attrs["quantity"] != self.instance.quantity
            and new_status in {WorkOrder.Status.OPEN, WorkOrder.Status.COMPLETED}
        )
        if (status_changed_to_final or quantity_changed_while_non_draft) and (
            active_count != new_quantity
        ):
            raise serializers.ValidationError({
                "equipment_items": (
                    f"Work order requires {new_quantity} active equipment "
                    f"entries for status '{new_status}' (currently "
                    f"{active_count})."
                )
            })

        return attrs

    def create(self, validated_data):
        """Create the work order and all initial equipment entries atomically."""
        equipment_items_data = validated_data.pop("equipment_items", [])
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and not user.is_authenticated:
            user = None

        with transaction.atomic():
            work_order = WorkOrder.objects.create(
                **validated_data,
                created_by=user,
                updated_by=user,
            )
            for item_data in equipment_items_data:
                WorkOrderEquipment.objects.create(
                    work_order=work_order,
                    **item_data,
                    created_by=user,
                    updated_by=user,
                )
        return work_order
