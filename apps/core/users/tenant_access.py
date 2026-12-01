from django.contrib.auth.models import Group
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from users.audit import record_audit_event
from users.models import (
    AgencyMembership,
    DepositRefundPayable,
    MoveOutSettlement,
    Tenancy,
    Tenant,
    TenantExitReceivable,
)
from users.roles import TENANT_PORTAL_ROLE


@transaction.atomic
def deactivate_tenant_portal_if_settled(tenant_id, request=None):
    tenant = (
        Tenant.objects.select_for_update()
        .select_related("branch__agency")
        .filter(pk=tenant_id)
        .first()
    )
    if tenant is None or tenant.portal_access_ended_at is not None:
        return False
    if Tenancy.objects.filter(
        tenant=tenant,
        status=Tenancy.STATUS_ACTIVE,
    ).exists():
        return False

    settlements = MoveOutSettlement.objects.filter(tenancy__tenant=tenant)
    if not settlements.exists() or settlements.exclude(
        status=MoveOutSettlement.STATUS_PAID
    ).exists():
        return False
    if TenantExitReceivable.objects.filter(
        tenant=tenant,
        amount_collected__lt=F("amount"),
    ).exists():
        return False
    if DepositRefundPayable.objects.filter(tenant=tenant).exclude(status="paid").exists():
        return False

    for settlement in settlements.only("id", "refund_amount", "shortfall_amount"):
        if settlement.shortfall_amount > 0 and not TenantExitReceivable.objects.filter(
            settlement=settlement,
            amount_collected__gte=F("amount"),
        ).exists():
            return False
        if settlement.refund_amount > 0 and not DepositRefundPayable.objects.filter(
            settlement=settlement,
            status="paid",
        ).exists():
            return False

    role = Group.objects.filter(name=TENANT_PORTAL_ROLE).first()
    if role and tenant.portal_user_id:
        tenant.portal_user.groups.remove(role)
        memberships = AgencyMembership.objects.filter(
            profile__user_id=tenant.portal_user_id,
            roles=role,
        )
        for membership in memberships:
            membership.roles.remove(role)

    tenant.portal_access_ended_at = timezone.now()
    tenant.save(update_fields=["portal_access_ended_at", "updated_at"])
    record_audit_event(
        request,
        "tenant.portal_access_ended",
        "Tenant",
        new_values={
            "tenant_id": tenant.pk,
            "user_id": tenant.portal_user_id,
            "agency_id": tenant.branch.agency_id,
            "ended_at": tenant.portal_access_ended_at.isoformat(),
        },
        agency=tenant.branch.agency,
    )
    return True
