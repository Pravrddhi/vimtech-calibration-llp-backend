"""Database models for customer master records."""

from django.conf import settings
from django.db import models


class Customer(models.Model):
    """Customer contact and billing information with audit metadata."""

    customer_identification = models.CharField(max_length=100, unique=True)
    customer_name = models.CharField(max_length=255, db_index=True)
    address_line_1 = models.CharField(max_length=255)
    address_line_2 = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    pin_code = models.CharField(max_length=10)
    state = models.CharField(max_length=100)
    country = models.CharField(max_length=100)
    gst_number = models.CharField(max_length=15, unique=True)
    state_code = models.CharField(max_length=2)
    contact_person_name = models.CharField(max_length=150)
    contact_number = models.CharField(max_length=10)
    email = models.EmailField()
    po_number = models.CharField(max_length=100)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="created_customers",
        null=True,
        blank=True,
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="updated_customers",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["customer_name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(contact_number__regex=r"^[0-9]{10}$"),
                name="customer_contact_number_exactly_10_digits",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(gst_number__regex=r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
                ),
                name="customer_valid_gstin_format",
            ),
            models.CheckConstraint(
                condition=models.Q(customer_identification__regex=r".*\S.*"),
                name="customer_identification_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(customer_name__regex=r".*\S.*"),
                name="customer_name_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(address_line_1__regex=r".*\S.*"),
                name="customer_address_1_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(address_line_2__regex=r".*\S.*"),
                name="customer_address_2_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(city__regex=r".*\S.*"),
                name="customer_city_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(pin_code__regex=r".*\S.*"),
                name="customer_pin_code_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(state__regex=r".*\S.*"),
                name="customer_state_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(country__regex=r".*\S.*"),
                name="customer_country_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(state_code__regex=r".*\S.*"),
                name="customer_state_code_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(contact_person_name__regex=r".*\S.*"),
                name="customer_contact_person_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(email__regex=r".*\S.*"),
                name="customer_email_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(po_number__regex=r".*\S.*"),
                name="customer_po_number_not_blank",
            ),
        ]

    def __str__(self):
        """Return the customer name and identification."""
        return f"{self.customer_name} ({self.customer_identification})"

    def save(self, *args, **kwargs):
        """Normalize values that have system-defined casing or trimming rules."""
        self.customer_identification = self.customer_identification.strip()
        self.customer_name = self.customer_name.strip()
        self.gst_number = self.gst_number.upper().strip()
        self.state_code = self.state_code.strip()
        self.contact_number = self.contact_number.strip()
        super().save(*args, **kwargs)
