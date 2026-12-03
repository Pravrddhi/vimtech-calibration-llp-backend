from django.contrib import admin

from .models import MasterEquipment


@admin.register(MasterEquipment)
class MasterEquipmentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "equipment_name",
        "equipment_id_number",
        "model_type_make_year",
        "range_size",
        "least_count",
        "last_calibration_date",
        "calibration_due_date",
        "calibration_from",
        "calibration_certificate_number",
        "calibrated_by",
        "is_active",
        "created_by",
        "created_at",
    )
    search_fields = (
        "equipment_name",
        "equipment_id_number",
        "calibration_certificate_number",
    )
    list_filter = (
        "is_active",
        "calibration_from",
        "calibration_due_date",
    )
    readonly_fields = (
        "created_by",
        "updated_by",
        "created_at",
        "updated_at",
    )
