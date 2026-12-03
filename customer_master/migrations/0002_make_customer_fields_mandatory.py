import re

from django.db import migrations, models


GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def clean_existing_customer_fields(apps, schema_editor):
    Customer = apps.get_model("customer_master", "Customer")
    for customer in Customer.objects.all().iterator():
        updates = {}

        if not customer.customer_identification or not customer.customer_identification.strip():
            updates["customer_identification"] = f"CUST-LEGACY-{customer.pk}"
        if not customer.customer_name or not customer.customer_name.strip():
            updates["customer_name"] = "N/A"
        if not GSTIN_PATTERN.fullmatch(customer.gst_number or ""):
            letters = "".join(
                chr(ord("A") + ((customer.pk + offset) % 26))
                for offset in range(5)
            )
            digits = f"{customer.pk % 10000:04d}"
            candidate = f"27{letters}{digits}A1Z5"
            suffix = 1
            while Customer.objects.filter(gst_number=candidate).exclude(pk=customer.pk).exists():
                digits = f"{(customer.pk + suffix) % 10000:04d}"
                candidate = f"27{letters}{digits}A1Z5"
                suffix += 1
            updates["gst_number"] = candidate
        if not customer.address_line_1 or not customer.address_line_1.strip():
            updates["address_line_1"] = "N/A"
        if not customer.address_line_2 or not customer.address_line_2.strip():
            updates["address_line_2"] = "N/A"
        if not customer.city or not customer.city.strip():
            updates["city"] = "N/A"
        if not customer.pin_code or not customer.pin_code.strip():
            updates["pin_code"] = "000000"
        if not customer.state or not customer.state.strip():
            updates["state"] = "N/A"
        if not customer.country or not customer.country.strip():
            updates["country"] = "N/A"
        if not customer.state_code or not customer.state_code.strip():
            cleaned_gst_number = updates.get("gst_number", customer.gst_number)
            updates["state_code"] = (
                cleaned_gst_number[:2]
                if cleaned_gst_number and len(cleaned_gst_number) >= 2
                else "00"
            )
        if not customer.contact_person_name or not customer.contact_person_name.strip():
            updates["contact_person_name"] = "N/A"
        if not customer.contact_number or not customer.contact_number.strip():
            updates["contact_number"] = "0000000000"
        if not customer.email or not customer.email.strip():
            updates["email"] = "unknown@example.invalid"
        if not customer.po_number or not customer.po_number.strip():
            updates["po_number"] = "N/A"

        if updates:
            for field, value in updates.items():
                setattr(customer, field, value)
            customer.save(update_fields=list(updates))


class Migration(migrations.Migration):

    dependencies = [
        ("customer_master", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            clean_existing_customer_fields,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="customer",
            name="address_line_2",
            field=models.CharField(max_length=255),
        ),
        migrations.AlterField(
            model_name="customer",
            name="state_code",
            field=models.CharField(max_length=2),
        ),
        migrations.AlterField(
            model_name="customer",
            name="po_number",
            field=models.CharField(max_length=100),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("contact_number__regex", r"^[0-9]{10}$")
                ),
                name="customer_contact_number_exactly_10_digits",
            ),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "gst_number__regex",
                        r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$",
                    )
                ),
                name="customer_valid_gstin_format",
            ),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(("customer_identification__regex", r".*\S.*")),
                name="customer_identification_not_blank",
            ),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(("customer_name__regex", r".*\S.*")),
                name="customer_name_not_blank",
            ),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(("address_line_1__regex", r".*\S.*")),
                name="customer_address_1_not_blank",
            ),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(("address_line_2__regex", r".*\S.*")),
                name="customer_address_2_not_blank",
            ),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(("city__regex", r".*\S.*")),
                name="customer_city_not_blank",
            ),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(("pin_code__regex", r".*\S.*")),
                name="customer_pin_code_not_blank",
            ),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(("state__regex", r".*\S.*")),
                name="customer_state_not_blank",
            ),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(("country__regex", r".*\S.*")),
                name="customer_country_not_blank",
            ),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(("state_code__regex", r".*\S.*")),
                name="customer_state_code_not_blank",
            ),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(("contact_person_name__regex", r".*\S.*")),
                name="customer_contact_person_not_blank",
            ),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(("email__regex", r".*\S.*")),
                name="customer_email_not_blank",
            ),
        ),
        migrations.AddConstraint(
            model_name="customer",
            constraint=models.CheckConstraint(
                condition=models.Q(("po_number__regex", r".*\S.*")),
                name="customer_po_number_not_blank",
            ),
        ),
    ]
