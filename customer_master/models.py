"""Database models for customer master records."""

from django.conf import settings
from django.db import models


class Customer(models.Model):
    """Customer contact and billing information with audit metadata."""

    customer_identification = models.CharField(max_length=100, unique=True)
    customer_name = models.CharField(max_length=255, db_index=True)
    address_line_1 = models.CharField(max_length=255)
    address_line_2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100)
    pin_code = models.CharField(max_length=10)
    state = models.CharField(max_length=100)
    country = models.CharField(max_length=100)
    gst_number = models.CharField(max_length=15, unique=True)
    state_code = models.CharField(max_length=2, blank=True)
    contact_person_name = models.CharField(max_length=150)
    contact_number = models.CharField(max_length=10)
    email = models.EmailField()
    po_number = models.CharField(max_length=100, blank=True, null=True)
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

    def __str__(self):
        """Return the customer name and identification."""
        return f"{self.customer_name} ({self.customer_identification})"
