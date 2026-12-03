"""Serialization and validation for customer master APIs."""

import re

from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import Customer


GSTIN_PATTERN = re.compile(
    r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$"
)
CONTACT_NUMBER_PATTERN = re.compile(r"^[0-9]{10}$")


class UppercaseCharField(serializers.CharField):
    """Normalize character data to uppercase after trimming whitespace."""

    def to_internal_value(self, data):
        """Convert validated strings to uppercase."""
        value = super().to_internal_value(data)
        return value.upper()


class CustomerSerializer(serializers.ModelSerializer):
    """Validate customer fields and keep audit fields read-only."""

    gst_number = UppercaseCharField(
        max_length=15,
        validators=[
            UniqueValidator(queryset=Customer.objects.all()),
        ],
    )
    address_line_2 = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
    )
    state_code = serializers.CharField(
        max_length=2,
        required=False,
        allow_blank=True,
    )
    po_number = serializers.CharField(
        max_length=100,
        required=False,
        allow_null=True,
        allow_blank=True,
    )

    class Meta:
        model = Customer
        fields = (
            "id",
            "customer_identification",
            "customer_name",
            "address_line_1",
            "address_line_2",
            "city",
            "pin_code",
            "state",
            "country",
            "gst_number",
            "state_code",
            "contact_person_name",
            "contact_number",
            "email",
            "po_number",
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

    def validate_customer_identification(self, value):
        """Trim the identifier before model uniqueness validation."""
        return value.strip()

    def validate_customer_name(self, value):
        """Trim the customer name."""
        return value.strip()

    def validate_gst_number(self, value):
        """Require a correctly formatted Indian GSTIN."""
        if not GSTIN_PATTERN.fullmatch(value):
            raise serializers.ValidationError(
                "Enter a valid 15-character Indian GSTIN."
            )
        return value

    def validate_contact_number(self, value):
        """Require exactly ten numeric digits."""
        if not CONTACT_NUMBER_PATTERN.fullmatch(value):
            raise serializers.ValidationError(
                "Contact number must contain exactly 10 digits."
            )
        return value

    def validate(self, attrs):
        """Validate GST state-code consistency on create and update."""
        gst_number = attrs.get(
            "gst_number",
            getattr(self.instance, "gst_number", ""),
        )
        state_code = attrs.get(
            "state_code",
            getattr(self.instance, "state_code", ""),
        )
        if state_code and state_code != gst_number[:2]:
            raise serializers.ValidationError(
                {
                    "state_code": (
                        "State code must match the first two GSTIN characters."
                    )
                }
            )
        return attrs
