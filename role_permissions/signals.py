"""Signal receivers for automatic PermissionChangeLog audit recording."""

from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .models import GroupActionPermission, PermissionChangeLog


@receiver(pre_save, sender=GroupActionPermission)
def capture_previous_permission_state(sender, instance, **kwargs):
    """Capture the prior is_allowed state before saving a permission change."""
    if instance.pk is None:
        instance._previous_is_allowed = None
        return

    instance._previous_is_allowed = (
        GroupActionPermission.objects.filter(pk=instance.pk)
        .values_list("is_allowed", flat=True)
        .first()
    )


@receiver(post_save, sender=GroupActionPermission)
def record_permission_save_audit(sender, instance, created, **kwargs):
    """Create a PermissionChangeLog record when a mapping is created or altered."""
    old_value = None if created else getattr(instance, "_previous_is_allowed", None)
    if created or old_value != instance.is_allowed:
        PermissionChangeLog.objects.create(
            group=instance.group,
            action=instance.action,
            old_is_allowed=old_value,
            new_is_allowed=instance.is_allowed,
            changed_by=instance.updated_by,
            reason=getattr(instance, "_change_reason", ""),
        )


@receiver(post_delete, sender=GroupActionPermission)
def record_permission_delete_audit(sender, instance, **kwargs):
    """Create a PermissionChangeLog record when a mapping row is deleted."""
    PermissionChangeLog.objects.create(
        group=instance.group,
        action=instance.action,
        old_is_allowed=instance.is_allowed,
        new_is_allowed=False,
        changed_by=getattr(instance, "_deleted_by", instance.updated_by),
        reason=getattr(instance, "_change_reason", "Permission mapping deleted"),
    )
