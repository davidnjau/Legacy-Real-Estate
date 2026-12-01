import calendar
import hashlib
import logging
from datetime import date, time, timedelta

from botocore.exceptions import BotoCoreError, ClientError
from celery import shared_task
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from users.audit import record_audit_event
from users.billing import (
    generate_monthly_invoice,
    refresh_draft_invoice_balance,
    water_reading_status,
)
from users.payment_allocations import apply_tenant_credit
from users.financial_ledger import lock_accounting_period
from users.financial_remittances import generate_monthly_remittances
from users.models import (
    Agency,
    BillingNotification,
    Invoice,
    Property,
    PropertyCaretakerAssignment,
    MeterReading,
    SMSDelivery,
    Tenancy,
    UserProfile,
    UtilityConfiguration,
    DepositRefundPayable,
    MoveOutSettlement,
    PropertyInspection,
    TenantExitReceivable,
)
from users.object_storage import delete_private_object
from users.roles import SUPER_ADMIN_ROLE
from users.sms import queue_template_sms
from users.water_readings import caretaker_water_readings_open_date


PROPERTY_OFFICER_ROLE = "Property Officer / Agent"
MOVE_OUT_INSPECTION_EVIDENCE_RETENTION_YEARS = 7
logger = logging.getLogger(__name__)


def _next_month(period_start):
    return (period_start.replace(day=28) + timedelta(days=4)).replace(day=1)


def _monthly_invoice_draft_day(year, month):
    month_end_day = calendar.monthrange(year, month)[1]
    return month_end_day - 1 if month == 2 else min(30, month_end_day)


def _property_requires_metered_water(property_obj, period_start):
    return UtilityConfiguration.objects.filter(
        unit__property=property_obj,
        utility_type=UtilityConfiguration.UTILITY_WATER,
        billing_method=UtilityConfiguration.METHOD_METERED,
        effective_from__lte=period_start,
    ).filter(
        Q(effective_to__isnull=True) | Q(effective_to__gte=period_start)
    ).exists()


def _queue_property_notification(property_obj, recipient, period_start, notification_type, template, context):
    if not getattr(getattr(recipient, "profile", None), "phone", ""):
        return False
    with transaction.atomic():
        try:
            with transaction.atomic():
                BillingNotification.objects.create(
                    property=property_obj,
                    recipient=recipient,
                    period_start=period_start,
                    notification_type=notification_type,
                )
        except IntegrityError:
            return False
        queue_template_sms(recipient.profile.phone, template, context)
    return True


def _notify_caretakers(property_obj, period_start):
    recipients = set(
        property_obj.caretakers.filter(is_active=True).values_list("pk", flat=True)
    )
    recipients.update(
        PropertyCaretakerAssignment.objects.filter(
            property=property_obj,
            ended_at__isnull=True,
            caretaker__is_active=True,
        ).values_list("caretaker_id", flat=True)
    )
    users = UserProfile.objects.filter(user_id__in=recipients).select_related("user")
    context = {
        "property_name": property_obj.name,
        "billing_month": period_start.strftime("%B %Y"),
    }
    return sum(
        _queue_property_notification(
            property_obj,
            profile.user,
            period_start,
            BillingNotification.TYPE_CARETAKER_READINGS,
            "caretaker_water_readings",
            context,
        )
        for profile in users
    )


def _property_officers(property_obj):
    branch = property_obj.branch
    return UserProfile.objects.filter(
        Q(
            agency_memberships__agency_id=branch.agency_id,
            agency_memberships__is_active=True,
            agency_memberships__branches=branch,
            agency_memberships__roles__name=PROPERTY_OFFICER_ROLE,
        )
        | Q(
            user__groups__name=PROPERTY_OFFICER_ROLE,
            branches=branch,
        )
    ).filter(user__is_active=True).select_related("user").distinct()


def _notify_property_officers(property_obj, period_start, invoice_count):
    context = {
        "property_name": property_obj.name,
        "billing_month": period_start.strftime("%B %Y"),
        "invoice_count": invoice_count,
    }
    return sum(
        _queue_property_notification(
            property_obj,
            profile.user,
            period_start,
            BillingNotification.TYPE_AGENT_DRAFTS,
            "agent_billing_drafts",
            context,
        )
        for profile in _property_officers(property_obj)
    )


def _invoice_reviewers(property_obj):
    branch = property_obj.branch
    branch_roles = ("Branch Manager", "Accountant", PROPERTY_OFFICER_ROLE)
    return UserProfile.objects.filter(
        Q(
            agency_memberships__agency_id=branch.agency_id,
            agency_memberships__is_active=True,
            agency_memberships__branches=branch,
            agency_memberships__roles__name__in=branch_roles,
        )
        | Q(
            agency_memberships__agency_id=branch.agency_id,
            agency_memberships__is_active=True,
            agency_memberships__roles__name=SUPER_ADMIN_ROLE,
        )
        | Q(user__groups__name__in=branch_roles, branches=branch)
        | Q(user__groups__name=SUPER_ADMIN_ROLE)
        | Q(user__is_superuser=True)
    ).filter(user__is_active=True).select_related("user").distinct()


def _publication_idempotency_key(*parts):
    value = ":".join(str(part) for part in parts)
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _notify_invoice_publication(property_obj, period_start):
    invoices = Invoice.objects.filter(
        tenancy__unit__property=property_obj,
        period_start=period_start,
        status=Invoice.STATUS_ISSUED,
    ).select_related("tenancy__tenant")
    if not invoices.exists():
        return {"tenants": 0, "staff": 0}

    billing_month = period_start.strftime("%B %Y")
    tenants = {}
    for invoice in invoices:
        tenant = invoice.tenancy.tenant
        tenants[tenant.pk] = tenant

    tenant_notices = 0
    for tenant in tenants.values():
        if not tenant.phone:
            continue
        key = _publication_idempotency_key(
            "tenant-invoice-published",
            property_obj.pk,
            tenant.pk,
            period_start.isoformat(),
        )
        existed = SMSDelivery.objects.filter(idempotency_key=key).exists()
        queue_template_sms(
            tenant.phone,
            "tenant_invoice_published",
            {
                "billing_month": billing_month,
                "property_name": property_obj.name,
            },
            idempotency_key=key,
        )
        tenant_notices += not existed

    staff_notices = sum(
        _queue_property_notification(
            property_obj,
            profile.user,
            period_start,
            BillingNotification.TYPE_INVOICES_PUBLISHED,
            "staff_invoices_published",
            {
                "billing_month": billing_month,
                "property_name": property_obj.name,
            },
        )
        for profile in _invoice_reviewers(property_obj)
    )
    return {"tenants": tenant_notices, "staff": staff_notices}


def queue_waiver_director_notifications(waiver):
    property_obj = waiver.unit.property
    branch = property_obj.branch
    profiles = UserProfile.objects.filter(
        Q(
            agency_memberships__agency_id=branch.agency_id,
            agency_memberships__is_active=True,
            agency_memberships__roles__name=SUPER_ADMIN_ROLE,
        )
        | Q(user__groups__name=SUPER_ADMIN_ROLE)
        | Q(user__is_superuser=True)
    ).filter(user__is_active=True).select_related("user").distinct()
    notified = 0
    context = {
        "property_name": property_obj.name,
        "unit_code": waiver.unit.code,
        "billing_month": waiver.period_start.strftime("%B %Y"),
        "amount": str(waiver.amount),
        "reason": waiver.reason.strip()[:120],
    }
    for profile in profiles:
        if profile.phone:
            queue_template_sms(profile.phone, "director_invoice_waiver", context)
            notified += 1
    if not notified:
        raise ValueError("No active Director with a phone number can be notified about this waiver.")
    waiver.director_notified_at = timezone.now()
    waiver.save(update_fields=["director_notified_at"])
    return notified


def _active_tenancies(property_obj, period_start):
    return Tenancy.objects.filter(
        unit__property=property_obj,
        status=Tenancy.STATUS_ACTIVE,
        start_date__lte=period_start,
    ).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=period_start)
    ).select_related("unit__property__branch", "tenant").order_by("unit__code", "id")


def _draft_property_invoices(property_obj, period_start):
    created = 0
    held = []
    for tenancy in _active_tenancies(property_obj, period_start):
        requires_reading, reading_note = water_reading_status(tenancy.unit, period_start)
        if requires_reading and reading_note:
            held.append({"unit_code": tenancy.unit.code, "reason": reading_note})
            continue
        try:
            invoice, was_created = generate_monthly_invoice(
                tenancy,
                period_start,
                status=Invoice.STATUS_DRAFT,
            )
        except ValueError as exc:
            held.append({"unit_code": tenancy.unit.code, "reason": str(exc)})
            continue
        if invoice.status == Invoice.STATUS_DRAFT and was_created:
            created += 1

    draft_count = Invoice.objects.filter(
        tenancy__unit__property=property_obj,
        period_start=period_start,
        status=Invoice.STATUS_DRAFT,
    ).count()
    if draft_count:
        _notify_property_officers(property_obj, period_start, draft_count)
    return {"created": created, "drafts": draft_count, "held": held}


@shared_task(name="users.tasks.draft_property_invoices")
def draft_property_invoices(property_id, period_start):
    if isinstance(period_start, str):
        period_start = date.fromisoformat(period_start)
    property_obj = Property.objects.select_related("branch").get(pk=property_id)
    result = _draft_property_invoices(property_obj, period_start)
    if result["created"]:
        record_audit_event(
            type("TaskRequest", (), {"META": {}, "user": None})(),
            "billing_cycle.drafts_prepared",
            "BillingCycle",
            new_values={
                "property_id": property_obj.pk,
                "period_start": period_start.isoformat(),
                "created": result["created"],
            },
        )
    return result


def _publish_due_drafts(period_start):
    published = 0
    held = []
    invoice_ids = Invoice.objects.filter(
        status=Invoice.STATUS_DRAFT,
        period_start__lte=period_start,
    ).order_by("period_start", "id").values_list("pk", flat=True)
    for invoice_id in invoice_ids.iterator():
        with transaction.atomic():
            invoice = (
                Invoice.objects.select_for_update()
                .filter(pk=invoice_id, status=Invoice.STATUS_DRAFT)
                .select_related("tenancy__unit")
                .first()
            )
            if invoice is None:
                continue
            refresh_draft_invoice_balance(
                invoice,
                as_of=timezone.localdate(),
            )
            requires_reading, reading_note = water_reading_status(
                invoice.tenancy.unit,
                invoice.period_start,
            )
            if requires_reading and reading_note:
                held.append(
                    {"invoice_id": invoice.pk, "unit_code": invoice.tenancy.unit.code, "reason": reading_note}
                )
                continue
            invoice.status = Invoice.STATUS_ISSUED
            invoice.save(update_fields=["status", "issued_at", "updated_at"])
            if invoice.invoice_type == Invoice.TYPE_STANDARD:
                apply_tenant_credit(invoice)
        published += 1
        record_audit_event(
            type("TaskRequest", (), {"META": {}, "user": None})(),
            "invoice.issued",
            "Invoice",
            new_values={
                "invoice_id": invoice.pk,
                "period_start": invoice.period_start.isoformat(),
                "total": str(invoice.total),
                "source": "scheduled_billing_cycle",
            },
        )
    return published, held


@shared_task(name="users.tasks.run_monthly_billing_cycle")
def run_monthly_billing_cycle():
    today = timezone.localdate()
    current_period = today.replace(day=1)
    next_period = _next_month(current_period)
    billing_day = _monthly_invoice_draft_day(today.year, today.month)
    reading_open_day = caretaker_water_readings_open_date(today).day
    summary = {
        "caretakers_notified": 0,
        "drafts_created": 0,
        "drafts_published": 0,
        "tenant_publication_notices": 0,
        "staff_publication_notices": 0,
        "held": [],
    }

    if timezone.localtime().time() >= time(9, 0):
        if today.day == billing_day:
            properties = Property.objects.filter(
                branch__agency__is_active=True
            ).select_related("branch")
            for property_obj in properties.iterator():
                if _property_requires_metered_water(property_obj, next_period):
                    continue
                result = _draft_property_invoices(property_obj, next_period)
                summary["drafts_created"] += result["created"]
                summary["held"].extend(result["held"])

        if today.day == reading_open_day:
            properties = Property.objects.filter(
                branch__agency__is_active=True
            ).select_related("branch")
            for property_obj in properties.iterator():
                if not _property_requires_metered_water(property_obj, next_period):
                    continue
                summary["caretakers_notified"] += _notify_caretakers(
                    property_obj,
                    next_period,
                )

    # Retry metered-water drafting on each scheduler tick after publication, so a
    # transient broker outage cannot strand a caretaker's published readings.
    published_periods = (
        MeterReading.objects.filter(
            period__gte=current_period,
            period__lte=next_period,
        )
        .values_list("unit__property_id", "period")
        .distinct()
    )
    for property_id, period_start in published_periods.iterator():
        property_obj = Property.objects.select_related("branch").get(pk=property_id)
        if not _property_requires_metered_water(property_obj, period_start):
            continue
        result = _draft_property_invoices(property_obj, period_start)
        summary["drafts_created"] += result["created"]
        summary["held"].extend(result["held"])

    published, publication_holds = _publish_due_drafts(current_period)
    summary["drafts_published"] = published
    summary["held"].extend(publication_holds)
    issued_properties = (
        Invoice.objects.filter(
            period_start=current_period,
            status=Invoice.STATUS_ISSUED,
            tenancy__unit__property__branch__agency__is_active=True,
        )
        .values_list("tenancy__unit__property_id", flat=True)
        .distinct()
    )
    for property_obj in Property.objects.filter(pk__in=issued_properties).select_related(
        "branch"
    ):
        notices = _notify_invoice_publication(property_obj, current_period)
        summary["tenant_publication_notices"] += notices["tenants"]
        summary["staff_publication_notices"] += notices["staff"]
    return summary


@shared_task(name="users.tasks.lock_monthly_accounting_periods")
def lock_monthly_accounting_periods():
    today = timezone.localdate()
    previous_month = today.replace(day=1) - timedelta(days=1)
    period_start = previous_month.replace(day=1)
    period_end = previous_month
    result = {"locked": [], "blocked": []}
    for agency in Agency.objects.filter(is_active=True).order_by("id"):
        try:
            lock_accounting_period(
                agency=agency,
                period_start=period_start,
                period_end=period_end,
            )
        except ValidationError as exc:
            logger.error(
                "Could not lock %s accounting period %s: %s",
                agency.name,
                period_start,
                exc,
            )
            result["blocked"].append({"agency_id": agency.pk, "error": str(exc)})
        else:
            result["locked"].append(agency.pk)
    return result


@shared_task(name="users.tasks.generate_monthly_remittances")
def run_monthly_remittance_generation():
    today = timezone.localdate()
    previous_month = today.replace(day=1) - timedelta(days=1)
    period_start = previous_month.replace(day=1)
    result = {"generated": [], "blocked": []}
    for agency in Agency.objects.filter(is_active=True).order_by("id"):
        try:
            batch = generate_monthly_remittances(
                agency=agency,
                period_start=period_start,
            )
        except ValidationError as exc:
            logger.error(
                "Could not generate remittances for %s period %s: %s",
                agency.name,
                period_start,
                exc,
            )
            result["blocked"].append({"agency_id": agency.pk, "error": str(exc)})
        else:
            result["generated"].append(
                {"agency_id": agency.pk, "batch_id": batch.pk, "status": batch.status}
            )
    return result


def _retention_cutoff_datetime(
    current_time,
    years=MOVE_OUT_INSPECTION_EVIDENCE_RETENTION_YEARS,
):
    cutoff_year = current_time.year - years
    try:
        return current_time.replace(year=cutoff_year)
    except ValueError:
        return current_time.replace(year=cutoff_year, day=28)


def _move_out_evidence_hold_reason(inspection):
    notice = inspection.move_out_notice
    if notice is None:
        return "missing_move_out_notice"
    tenancy = notice.tenancy
    if tenancy.status != Tenancy.STATUS_ENDED:
        return "tenancy_not_ended"
    settlement = MoveOutSettlement.objects.filter(
        tenancy=tenancy,
        notice=notice,
    ).first()
    if settlement is None or settlement.status != MoveOutSettlement.STATUS_PAID:
        return "settlement_not_paid"
    if settlement.shortfall_amount > 0:
        receivable = TenantExitReceivable.objects.filter(
            settlement=settlement,
        ).first()
        if receivable is None or receivable.amount_collected < receivable.amount:
            return "exit_shortfall_unresolved"
    if settlement.refund_amount > 0 and not DepositRefundPayable.objects.filter(
        settlement=settlement,
        status="paid",
    ).exists():
        return "deposit_refund_unresolved"
    return None


@shared_task(name="users.tasks.purge_expired_move_out_inspection_evidence")
def purge_expired_move_out_inspection_evidence():
    cutoff_at = _retention_cutoff_datetime(
        timezone.localtime(timezone.now()),
        MOVE_OUT_INSPECTION_EVIDENCE_RETENTION_YEARS,
    )
    result = {
        "purged_inspections": 0,
        "deleted_objects": 0,
        "held_inspections": 0,
        "failed_inspections": 0,
    }
    inspections = (
        PropertyInspection.objects.filter(
            status=PropertyInspection.STATUS_COMPLETED,
            completed_at__lte=cutoff_at,
        )
        .filter(
            Q(inspection_type__iexact="move_out")
            | Q(inspection_type__iexact="exit")
        )
        .exclude(photos=[])
        .select_related("move_out_notice__tenancy", "property__branch")
        .order_by("completed_at", "pk")
    )
    for candidate in inspections.iterator(chunk_size=100):
        with transaction.atomic():
            inspection = (
                PropertyInspection.objects.select_for_update(of=("self",))
                .select_related("move_out_notice__tenancy", "property__branch")
                .get(pk=candidate.pk)
            )
            if _move_out_evidence_hold_reason(inspection):
                result["held_inspections"] += 1
                continue
            if not isinstance(inspection.photos, list):
                logger.error(
                    "Move-out evidence retention skipped malformed photos for inspection %s.",
                    inspection.pk,
                )
                result["failed_inspections"] += 1
                continue

            prefix = f"inspections/move-out/{inspection.pk}/"
            storage_keys = []
            unsafe_key = False
            for photo in inspection.photos:
                if not isinstance(photo, dict) or not photo.get("storage_key"):
                    continue
                key = photo["storage_key"]
                if not isinstance(key, str) or not key.startswith(prefix):
                    unsafe_key = True
                    break
                storage_keys.append(key)
            if unsafe_key:
                logger.error(
                    "Move-out evidence retention skipped an unexpected storage key for inspection %s.",
                    inspection.pk,
                )
                result["failed_inspections"] += 1
                continue

            try:
                for key in storage_keys:
                    delete_private_object(key)
            except (BotoCoreError, ClientError, ImproperlyConfigured, OSError, ValueError):
                logger.exception(
                    "Could not purge expired move-out evidence for inspection %s.",
                    inspection.pk,
                )
                result["failed_inspections"] += 1
                continue

            photo_count = len(inspection.photos)
            inspection.photos = []
            inspection.save(update_fields=["photos", "updated_at"])
            record_audit_event(
                None,
                "move_out_inspection.evidence_purged",
                "PropertyInspection",
                new_values={
                    "inspection_id": inspection.pk,
                    "photo_count": photo_count,
                    "completed_at": inspection.completed_at.isoformat(),
                    "agency_id": inspection.property.branch.agency_id,
                },
                agency=inspection.property.branch.agency,
            )
            result["purged_inspections"] += 1
            result["deleted_objects"] += len(storage_keys)
    return result
