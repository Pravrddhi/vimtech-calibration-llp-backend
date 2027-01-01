"""Django Admin configuration for work orders and equipment entries."""

from django.contrib import admin

from .models import WorkOrder, WorkOrderEquipment


@admin.register(WorkOrder)
class WorkOrderAdmin(admin.ModelAdmin):
    """Expose work orders with customer, challan, and status metadata."""

    list_display = (
        "id",
        "customer",
        "challan_number",
        "challan_date",
        "receipt_date",
        "quantity",
        "status",
        "is_active",
        "created_at",
    )
    search_fields = (
        "customer__customer_name",
        "certificate_customer_name",
        "billing_customer_name",
        "work_order_customer_name",
        "challan_number",
        "vo_number",
    )
    list_filter = ("status", "is_active", "challan_date", "receipt_date")
    readonly_fields = (
        "created_by",
        "updated_by",
        "created_at",
        "updated_at",
    )


@admin.register(WorkOrderEquipment)
class WorkOrderEquipmentAdmin(admin.ModelAdmin):
    """Expose work order equipment lines with identification and schedule info."""

    list_display = (
        "work_order",
        "equipment_name",
        "id_number",
        "serial_number",
        "work_order_number",
        "delivery_commitment_date",
        "is_active",
    )
    search_fields = (
        "equipment_name",
        "id_number",
        "serial_number",
        "work_order_number",
    )
    list_filter = ("is_active", "calibration_requirement", "delivery_commitment_date")
    readonly_fields = (
        "created_by",
        "updated_by",
        "created_at",
        "updated_at",
    )
