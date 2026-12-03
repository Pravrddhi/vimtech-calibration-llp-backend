"""Serialization and validation for master equipment APIs."""

from rest_framework import serializers

from .models import MasterEquipment


class MasterEquipmentSerializer(serializers.ModelSerializer):
    """Validate equipment records and protect system-managed fields."""

    class Meta:
        model = MasterEquipment
        fields = (
            "id",
            "equipment_name",
            "equipment_id_number",
            "model_type_make_year",
            "receipt_date",
            "date_placed_in_service",
            "range_size",
            "least_count",
            "declared_accuracy",
            "measurement_uncertainty",
            "last_calibration_date",
            "calibration_due_date",
            "calibration_from",
            "calibration_certificate_number",
            "calibrated_by",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
            "is_active",
        )
        read_only_fields = (
            "id",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
            "is_active",
        )

    def validate_equipment_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field may not be blank.")
        return value

    def validate_equipment_id_number(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field may not be blank.")
        return value

    def validate(self, attrs):
        receipt_date = attrs.get(
            "receipt_date",
            getattr(self.instance, "receipt_date", None),
        )
        service_date = attrs.get(
            "date_placed_in_service",
            getattr(self.instance, "date_placed_in_service", None),
        )
        last_calibration_date = attrs.get(
            "last_calibration_date",
            getattr(self.instance, "last_calibration_date", None),
        )
        due_date = attrs.get(
            "calibration_due_date",
            getattr(self.instance, "calibration_due_date", None),
        )

        if receipt_date and service_date and service_date < receipt_date:
            raise serializers.ValidationError({
                "date_placed_in_service":
                    "Date placed in service cannot be earlier than the receipt date."
            })
        if (
            last_calibration_date
            and due_date
            and due_date <= last_calibration_date
        ):
            raise serializers.ValidationError({
                "calibration_due_date":
                    "Calibration due date must be later than the last calibration date."
            })
        return attrs
