import calendar
import json
from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from users.audit import record_audit_event
from users.models import (
    AgencyMembership,
    AgencySettings,
    ArrearsPolicy,
    ArrearsWaiver,
    AuditLog,
    Branch,
    ChartOfAccount,
    DepositAccount,
    Invoice,
    LandlordRemittance,
    LedgerPot,
    Payment,
    PaymentAllocation,
    JournalLine,
    MoveOutRefundInvoice,
    Property,
    PropertyExpense,
    TaxConfiguration,
    TaxFiling,
    Tenancy,
    Unit,
    UnitCharge,
)
from users.financial_policies import (
    CPA_K_VERIFICATION_NOTICE,
    next_month_start,
    set_tax_configuration,
)
from users.roles import SUPER_ADMIN_ROLE


def _problem(status, title, detail, problem_type):
    return JsonResponse(
        {
            "type": f"https://legacy.example/problems/{problem_type}",
            "title": title,
            "status": status,
            "detail": detail,
        },
        status=status,
        content_type="application/problem+json",
    )


def _director_membership(request, agency_id):
    if not request.user.is_authenticated:
        return None, _problem(
            401,
            "Authentication required",
            "Sign in as an agency Director first.",
            "authentication-required",
        )
    try:
        agency_id = int(agency_id)
    except (TypeError, ValueError):
        return None, _problem(400, "Invalid agency", "A valid agency_id is required.", "invalid-agency")
    membership = (
        AgencyMembership.objects.filter(
            profile__user=request.user,
            agency_id=agency_id,
            agency__is_active=True,
            is_active=True,
            roles__name=SUPER_ADMIN_ROLE,
        )
        .select_related("agency")
        .first()
    )
    if membership is None:
        return None, _problem(
            403,
            "Permission denied",
            "You cannot access data for this agency.",
            "director-membership-required",
        )
    return membership, None


@require_http_methods(["GET", "POST"])
def director_branches(request):
    if request.method == "GET":
        agency_id = request.GET.get("agency_id")
        body = None
    else:
        try:
            body = json.loads(request.body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict):
            return _problem(400, "Invalid request", "A JSON object is required.", "invalid-request")
        agency_id = body.get("agency_id")

    membership, error = _director_membership(request, agency_id)
    if error:
        return error

    branches = Branch.objects.filter(agency=membership.agency).order_by("name", "id")
    if request.method == "GET":
            return JsonResponse(
                {
                    "branches": [
                        {"id": branch.pk, "name": branch.name, "town": branch.town}
                        for branch in branches
                    ]
                }
            )

    if set(body) - {"agency_id", "name", "town"}:
            return _problem(
                400,
                "Invalid branch",
                "The request contains unsupported fields.",
                "invalid-branch",
            )
    name = body.get("name")
    town = body.get("town")
    if (
        not isinstance(name, str)
        or not name.strip()
        or len(name.strip()) > 100
        or not isinstance(town, str)
        or not town.strip()
        or len(town.strip()) > 100
    ):
        return _problem(
            400,
            "Invalid branch",
            "Branch name and town are required and must be at most 100 characters.",
            "invalid-branch",
        )

    name = name.strip()
    town = town.strip()
    if branches.filter(name=name).exists():
        return _problem(
            409,
            "Branch already exists",
            "A branch with this name already exists in the agency.",
            "branch-conflict",
        )

    try:
        with transaction.atomic():
            branch = Branch(agency=membership.agency, name=name, town=town)
            branch.full_clean()
            branch.save()
            settings_record, _ = AgencySettings.objects.get_or_create(
                agency=membership.agency
            )
            ArrearsPolicy.objects.get_or_create(
                branch=branch,
                defaults={
                    "grace_days": settings_record.grace_period_days,
                    "penalty_type": settings_record.penalty_type,
                    "penalty_rate": settings_record.penalty_rate,
                    "penalty_flat_fee": settings_record.penalty_flat_fee,
                },
            )
            branch_payload = {
                "id": branch.pk,
                "name": branch.name,
                "town": branch.town,
            }
            record_audit_event(
                request,
                "branch.created",
                "Branch",
                new_values={
                    "id": branch.pk,
                    "agency_id": membership.agency_id,
                    "name": branch.name,
                    "town": branch.town,
                },
                agency=membership.agency,
            )
    except IntegrityError:
        return _problem(
            409,
            "Branch already exists",
            "A branch with this name already exists in the agency.",
            "branch-conflict",
        )
    except ValidationError as error:
        return _problem(400, "Invalid branch", str(error), "invalid-branch")

    return JsonResponse({"branch": branch_payload}, status=201)


def _branch_scope(request, membership):
    branches = Branch.objects.filter(agency=membership.agency)
    raw_branch_id = request.GET.get("branch_id")
    if raw_branch_id:
        try:
            branch_id = int(raw_branch_id)
        except ValueError:
            return None, _problem(400, "Invalid branch", "branch_id must be an integer.", "invalid-branch")
        branches = branches.filter(pk=branch_id)
        if not branches.exists():
            return None, _problem(404, "Branch not found", "The branch is not part of this agency.", "branch-not-found")
    return branches, None


def _month_range(value):
    if not value:
        today = timezone.localdate()
        return today.replace(day=1), today
    try:
        year, month = (int(part) for part in value.split("-", 1))
        start = date(year, month, 1)
    except (ValueError, TypeError):
        return None, None
    end = date(start.year, start.month, calendar.monthrange(start.year, start.month)[1])
    return start, min(end, timezone.localdate())


def _month_parameter(request):
    value = request.GET.get("month", "")
    if value and (len(value) != 7 or value[4:5] != "-"):
        return None, None, _problem(400, "Invalid month", "month must use YYYY-MM format.", "invalid-month")
    start, end = _month_range(value)
    if start is None or end is None:
        return None, None, _problem(400, "Invalid month", "month must be a valid calendar month.", "invalid-month")
    if start > timezone.localdate():
        return None, None, _problem(400, "Invalid month", "Future months are not available.", "invalid-month")
    return start, end, None


def _financial_period_parameter(request):
    range_start = request.GET.get("from", "").strip()
    range_end = request.GET.get("to", "").strip()
    if not range_start and not range_end:
        return _month_parameter(request)
    if not range_start or not range_end:
        return None, None, _problem(
            400,
            "Invalid period",
            "Both from and to dates are required for a date range.",
            "invalid-period",
        )
    try:
        start = date.fromisoformat(range_start)
        end = date.fromisoformat(range_end)
    except ValueError:
        return None, None, _problem(
            400,
            "Invalid period",
            "from and to must use YYYY-MM-DD format.",
            "invalid-period",
        )
    if start.isoformat() != range_start or end.isoformat() != range_end or start > end:
        return None, None, _problem(
            400,
            "Invalid period",
            "The date range must be valid and from must not be after to.",
            "invalid-period",
        )
    if end > timezone.localdate():
        return None, None, _problem(
            400,
            "Invalid period",
            "Future dates are not available.",
            "invalid-period",
        )
    return start, end, None


def _month_invoice_totals(branches, start, end):
    invoices = Invoice.objects.filter(
        branch__in=branches,
        status=Invoice.STATUS_ISSUED,
        invoice_type=Invoice.TYPE_STANDARD,
        period_start__range=(start, end),
    ).exclude(lines__metadata__move_in_charge_id__isnull=False).distinct()
    billed = invoices.aggregate(total=Sum("total"))["total"] or Decimal("0.00")
    allocations = PaymentAllocation.objects.filter(
        invoice__in=invoices,
        payment__received_at__date__range=(start, end),
    ).exclude(
        payment__instrument_status__in=(
            Payment.INSTRUMENT_PENDING,
            Payment.INSTRUMENT_BOUNCED,
        )
    )
    collected = allocations.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    return billed, collected


def _move_out_refund_totals(branches, start, end, property_obj=None):
    invoices = MoveOutRefundInvoice.objects.filter(
        settlement__tenancy__unit__property__branch__in=branches,
        issued_at__date__range=(start, end),
    ).exclude(status=MoveOutRefundInvoice.STATUS_VOID)
    paid = MoveOutRefundInvoice.objects.filter(
        settlement__tenancy__unit__property__branch__in=branches,
        status=MoveOutRefundInvoice.STATUS_PAID,
        payout_date__range=(start, end),
    )
    if property_obj:
        invoices = invoices.filter(settlement__tenancy__unit__property=property_obj)
        paid = paid.filter(settlement__tenancy__unit__property=property_obj)
    return (
        invoices.aggregate(total=Sum("refund_amount"))["total"] or Decimal("0.00"),
        paid.aggregate(total=Sum("refund_amount"))["total"] or Decimal("0.00"),
    )


def _invoice_collections(invoice_ids, start=None, end=None):
    if not invoice_ids:
        return Decimal("0.00")
    allocations = PaymentAllocation.objects.filter(invoice_id__in=invoice_ids).exclude(
        payment__instrument_status__in=(
            Payment.INSTRUMENT_PENDING,
            Payment.INSTRUMENT_BOUNCED,
        )
    )
    if start is not None:
        allocations = allocations.filter(payment__received_at__date__gte=start)
    if end is not None:
        allocations = allocations.filter(payment__received_at__date__lte=end)
    return allocations.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")


def _invoice_period_report(invoices):
    invoices = list(
        invoices.select_related("tenancy__tenant", "tenancy__unit")
        .prefetch_related("lines")
        .order_by("period_start", "id")
    )
    invoice_ids = [invoice.pk for invoice in invoices]
    paid_by_invoice = {
        row["invoice_id"]: row["total"] or Decimal("0.00")
        for row in PaymentAllocation.objects.filter(invoice_id__in=invoice_ids)
        .exclude(
            payment__instrument_status__in=(
                Payment.INSTRUMENT_PENDING,
                Payment.INSTRUMENT_BOUNCED,
            )
        )
        .values("invoice_id")
        .annotate(total=Sum("amount"))
    }
    waived_by_invoice = {
        row["invoice_id"]: row["total"] or Decimal("0.00")
        for row in ArrearsWaiver.objects.filter(invoice_id__in=invoice_ids)
        .values("invoice_id")
        .annotate(total=Sum("amount"))
    }
    summary = {
        "invoice_count": 0,
        "invoiced": Decimal("0.00"),
        "move_in_invoiced": Decimal("0.00"),
        "move_in_paid": Decimal("0.00"),
        "monthly_invoiced": Decimal("0.00"),
        "monthly_paid": Decimal("0.00"),
        "monthly_waived": Decimal("0.00"),
        "monthly_balance": Decimal("0.00"),
        "other_invoiced": Decimal("0.00"),
        "paid": Decimal("0.00"),
        "waived": Decimal("0.00"),
        "balance": Decimal("0.00"),
    }
    records = []
    for invoice in invoices:
        move_in = any(
            isinstance(line.metadata, dict) and "move_in_charge_id" in line.metadata
            for line in invoice.lines.all()
        )
        paid = paid_by_invoice.get(invoice.pk, Decimal("0.00"))
        waived = waived_by_invoice.get(invoice.pk, Decimal("0.00"))
        balance = max(invoice.total - paid - waived, Decimal("0.00"))
        payment_status = (
            "cleared"
            if balance == 0
            else "partially_paid"
            if paid > 0 or waived > 0
            else "unpaid"
        )
        summary["invoice_count"] += 1
        summary["invoiced"] += invoice.total
        if move_in:
            summary["move_in_invoiced"] += invoice.total
            summary["move_in_paid"] += paid
        elif invoice.invoice_type == Invoice.TYPE_STANDARD:
            summary["monthly_invoiced"] += invoice.total
            summary["monthly_paid"] += paid
            summary["monthly_waived"] += waived
            summary["monthly_balance"] += balance
        else:
            summary["other_invoiced"] += invoice.total
        summary["paid"] += paid
        summary["waived"] += waived
        summary["balance"] += balance
        records.append(
            {
                "id": invoice.pk,
                "number": invoice.number,
                "tenancy_id": invoice.tenancy_id,
                "unit_id": invoice.tenancy.unit_id,
                "period_start": invoice.period_start.isoformat(),
                "period_end": invoice.period_end.isoformat(),
                "invoice_type": invoice.invoice_type,
                "is_move_in": move_in,
                "total": str(invoice.total),
                "paid": str(paid),
                "waived": str(waived),
                "balance": str(balance),
                "payment_status": payment_status,
            }
        )
    return summary, records


def _branch_metrics(branches, start, end):
    rows = []
    for branch in branches.order_by("name", "id"):
        properties = Property.objects.filter(branch=branch)
        units = Unit.objects.filter(property__in=properties)
        unit_count = units.count()
        occupied = units.filter(status=Unit.STATUS_OCCUPIED).count()
        billed, collected = _month_invoice_totals(
            Branch.objects.filter(pk=branch.pk),
            start,
            end,
        )
        move_in_invoices = Invoice.objects.filter(
            branch=branch,
            status=Invoice.STATUS_ISSUED,
            period_start__range=(start, end),
            lines__metadata__move_in_charge_id__isnull=False,
        ).distinct()
        move_in_invoiced = (
            move_in_invoices.aggregate(total=Sum("total"))["total"]
            or Decimal("0.00")
        )
        move_in_collected = _invoice_collections(
            move_in_invoices.values_list("pk", flat=True)
        )
        _, move_out_refunded = _move_out_refund_totals(
            Branch.objects.filter(pk=branch.pk),
            start,
            end,
        )
        arrears_total = max(billed - collected, Decimal("0.00"))
        rows.append(
            {
                "id": branch.pk,
                "name": branch.name,
                "town": branch.town,
                "properties": properties.count(),
                "units": unit_count,
                "occupied_units": occupied,
                "occupancy_rate": round(occupied * 100 / unit_count, 1) if unit_count else 0,
                "billed": str(billed),
                "collected": str(collected),
                "move_in_invoiced": str(move_in_invoiced),
                "move_in_collected": str(move_in_collected),
                "move_out_refunded": str(move_out_refunded),
                "arrears": str(arrears_total),
            }
        )
    return rows


@require_GET
def director_overview(request):
    membership, error = _director_membership(request, request.GET.get("agency_id"))
    if error:
        return error
    branches, error = _branch_scope(request, membership)
    if error:
        return error
    start, end, error = _month_parameter(request)
    if error:
        return error

    metrics = _branch_metrics(branches, start, end)
    totals = {
        "properties": sum(row["properties"] for row in metrics),
        "units": sum(row["units"] for row in metrics),
        "occupied_units": sum(row["occupied_units"] for row in metrics),
        "billed": str(sum((Decimal(row["billed"]) for row in metrics), Decimal("0.00"))),
        "collected": str(sum((Decimal(row["collected"]) for row in metrics), Decimal("0.00"))),
        "move_in_invoiced": str(sum((Decimal(row["move_in_invoiced"]) for row in metrics), Decimal("0.00"))),
        "move_in_collected": str(sum((Decimal(row["move_in_collected"]) for row in metrics), Decimal("0.00"))),
        "move_out_refunded": str(sum((Decimal(row["move_out_refunded"]) for row in metrics), Decimal("0.00"))),
        "arrears": str(sum((Decimal(row["arrears"]) for row in metrics), Decimal("0.00"))),
    }
    totals["occupancy_rate"] = (
        round(totals["occupied_units"] * 100 / totals["units"], 1)
        if totals["units"]
        else 0
    )
    unmatched = (
        Payment.objects.filter(
            status=Payment.STATUS_UNMATCHED,
            received_at__date__lte=end,
        )
        .filter(
            Q(tenant__branch__in=branches)
            | Q(bank_statement_row__statement__imported_by__profile__agency_memberships=membership)
        )
        .select_related("tenant", "bank_statement_row")
        .order_by("-received_at", "-id")[:20]
    )
    return JsonResponse(
        {
            "agency": {"id": membership.agency_id, "name": membership.agency.name},
            "period": {"from": start.isoformat(), "to": end.isoformat()},
            "totals": totals,
            "branches": metrics,
            "unmatched_payments": [
                {
                    "id": payment.pk,
                    "reference": payment.reference,
                    "account_reference": payment.account_reference,
                    "amount": str(payment.amount),
                    "received_at": payment.received_at.isoformat(),
                    "tenant_name": payment.tenant.name if payment.tenant_id else None,
                    "branch_name": payment.tenant.branch.name if payment.tenant_id else None,
                }
                for payment in unmatched
            ],
        }
    )


def _director_property_profile(property_obj, effective_date=None):
    effective_date = effective_date or timezone.localdate()
    agreement = None
    effective_terms = {}
    if property_obj.landlord_id:
        active_agreements = [
            item
            for item in property_obj.landlord.management_agreements.all()
            if item.property_id in (None, property_obj.pk)
            and item.effective_from <= effective_date
            and (item.effective_to is None or item.effective_to >= effective_date)
        ]
        agreement = max(
            active_agreements,
            key=lambda item: (
                item.property_id == property_obj.pk,
                item.effective_from,
                item.pk,
            ),
            default=None,
        )
        if agreement:
            effective_terms = agreement.terms if isinstance(agreement.terms, dict) else {}
            approved_versions = [
                version
                for version in agreement.term_versions.all()
                if version.status == "approved"
                and version.effective_from <= effective_date
                and (version.effective_to is None or version.effective_to >= effective_date)
            ]
            version = max(
                approved_versions,
                key=lambda item: (item.effective_from, item.version),
                default=None,
            )
            if version and isinstance(version.terms, dict):
                effective_terms = {**effective_terms, **version.terms}

    tax_classification = effective_terms.get(
        "property_classification",
        property_obj.tax_classification,
    )
    agreement_payload = None
    if agreement:
        agreement_payload = {
            "effective_from": agreement.effective_from.isoformat(),
            "effective_to": (
                agreement.effective_to.isoformat() if agreement.effective_to else None
            ),
            "commission_model": effective_terms.get(
                "commission_model",
                agreement.commission_model,
            ),
            "commission_rate": (
                str(effective_terms.get("commission_rate", agreement.commission_rate))
                if effective_terms.get("commission_rate", agreement.commission_rate) is not None
                else None
            ),
            "fixed_fee": (
                str(effective_terms.get("fixed_fee", agreement.fixed_fee))
                if effective_terms.get("fixed_fee", agreement.fixed_fee) is not None
                else None
            ),
            "payout_day": agreement.payout_day,
            "mri_enabled": bool(
                effective_terms.get("mri_enabled", agreement.mri_enabled)
            ),
            "mri_mode": effective_terms.get("mri_mode"),
        }
    return {
        "tax_classification": tax_classification,
        "agreement": agreement_payload,
        "rent_due_day": property_obj.rent_due_day,
        "billing_mode": property_obj.billing_mode,
        "default_unit_type": property_obj.default_unit_type,
        "default_rent": str(property_obj.default_rent),
        "security_deposit": str(property_obj.security_deposit),
        "move_in_letting_fee": str(property_obj.move_in_letting_fee),
        "amenities": property_obj.amenities if isinstance(property_obj.amenities, list) else [],
        "house_rules": property_obj.house_rules if isinstance(property_obj.house_rules, dict) else {},
        "default_handover_items": (
            property_obj.default_handover_items
            if isinstance(property_obj.default_handover_items, list)
            else []
        ),
        "caretakers": [
            {
                "id": assignment.caretaker_id,
                "name": assignment.caretaker.profile.name,
                "email": assignment.caretaker.email,
                "phone": assignment.caretaker.profile.phone,
            }
            for assignment in property_obj.caretaker_assignments.all()
            if assignment.ended_at is None
        ],
        "unit_types": [
            {
                "id": unit_type.pk,
                "name": unit_type.name,
                "unit_count": unit_type.unit_count,
                "monthly_rent": str(unit_type.monthly_rent),
                "security_deposit": str(unit_type.security_deposit),
                "utilities": [
                    {
                        "utility_type": utility.utility_type,
                        "name": utility.name,
                        "billing_method": utility.billing_method,
                        "fixed_amount": (
                            str(utility.fixed_amount)
                            if utility.fixed_amount is not None
                            else None
                        ),
                        "rate_per_unit": (
                            str(utility.rate_per_unit)
                            if utility.rate_per_unit is not None
                            else None
                        ),
                        "deposit_amount": (
                            str(utility.deposit_amount)
                            if utility.deposit_amount is not None
                            else None
                        ),
                    }
                    for utility in unit_type.utilities.all()
                ],
            }
            for unit_type in property_obj.unit_types.all()
        ],
    }


@require_GET
def director_properties(request):
    membership, error = _director_membership(request, request.GET.get("agency_id"))
    if error:
        return error
    branches, error = _branch_scope(request, membership)
    if error:
        return error
    today = timezone.localdate()
    properties = (
        Property.objects.filter(branch__in=branches)
        .select_related("branch", "landlord")
        .annotate(
            unit_count=Count("units", distinct=True),
            occupied_count=Count(
                "units",
                filter=Q(units__status=Unit.STATUS_OCCUPIED),
                distinct=True,
            ),
        )
        .prefetch_related(
            "landlord__management_agreements__term_versions",
            "unit_types__utilities",
            "caretaker_assignments__caretaker__profile",
        )
        .order_by("branch__name", "name", "id")
    )
    rows = []
    for item in properties:
        profile = _director_property_profile(item, today)
        agreement = profile["agreement"]
        rows.append(
            {
                "id": item.pk,
                "name": item.name,
                "property_type": item.property_type,
                "location": item.location,
                "address": item.address,
                "branch": {
                    "id": item.branch_id,
                    "name": item.branch.name,
                    "town": item.branch.town,
                },
                "landlord": (
                    {"id": item.landlord_id, "name": item.landlord.name}
                    if item.landlord_id
                    else None
                ),
                "unit_count": item.unit_count,
                "expected_unit_count": item.expected_unit_count,
                "default_unit_type": item.default_unit_type,
                "default_rent": str(item.default_rent),
                "occupied_count": item.occupied_count,
                "occupancy_rate": (
                    round(item.occupied_count * 100 / item.unit_count, 1)
                    if item.unit_count
                    else 0
                ),
                "commission_model": agreement["commission_model"] if agreement else None,
                "commission_rate": agreement["commission_rate"] if agreement else None,
                "agreement_expiry": agreement["effective_to"] if agreement else None,
                "units": [
                    {
                        "id": unit.pk,
                        "code": unit.code,
                        "unit_type": unit.unit_type,
                        "status": unit.status,
                    }
                    for unit in item.units.order_by("code", "id")
                ],
                **profile,
            }
        )
    return JsonResponse(
        {
            "agency": {"id": membership.agency_id, "name": membership.agency.name},
            "branches": list(branches.order_by("name").values("id", "name", "town")),
            "properties": rows,
        }
    )


@require_GET
def director_property_detail(request, property_id):
    membership, error = _director_membership(request, request.GET.get("agency_id"))
    if error:
        return error
    branches, error = _branch_scope(request, membership)
    if error:
        return error
    start, end, error = _month_parameter(request)
    if error:
        return error
    property_obj = (
        Property.objects.filter(pk=property_id, branch__in=branches)
        .select_related("branch", "landlord")
        .prefetch_related(
            "landlord__management_agreements__term_versions",
            "unit_types__utilities",
            "caretaker_assignments__caretaker__profile",
        )
        .first()
    )
    if property_obj is None:
        return _problem(
            404,
            "Property not found",
            "The property is not part of this agency and branch scope.",
            "property-not-found",
        )

    units = list(
        Unit.objects.filter(property=property_obj)
        .select_related("unit_type_definition")
        .prefetch_related("tenancies__tenant")
        .order_by("code", "id")
    )
    unit_ids = [unit.pk for unit in units]
    tenancies = [
        tenancy
        for unit in units
        for tenancy in unit.tenancies.all()
        if tenancy.status != Tenancy.STATUS_CANCELLED
        and tenancy.start_date <= end
        and (tenancy.end_date is None or tenancy.end_date >= start)
    ]
    tenancy_ids = {tenancy.pk for tenancy in tenancies}
    invoices = Invoice.objects.filter(
        tenancy_id__in=[tenancy.pk for tenancy in tenancies],
        status=Invoice.STATUS_ISSUED,
        period_start__range=(start, end),
    )
    summary, invoice_records = _invoice_period_report(invoices)
    _, move_out_refunded = _move_out_refund_totals(
        Branch.objects.filter(pk=property_obj.branch_id),
        start,
        end,
        property_obj,
    )
    expenses = PropertyExpense.objects.filter(
        property=property_obj,
        status=PropertyExpense.STATUS_APPROVED,
        effective_from__range=(start, end),
        approved_at__date__lte=end,
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    invoices_by_tenancy = {}
    for invoice in invoice_records:
        invoices_by_tenancy.setdefault(invoice["tenancy_id"], []).append(invoice)

    charges_by_unit = {}
    for charge in UnitCharge.objects.filter(
        unit_id__in=unit_ids,
        charge_type__in=(UnitCharge.CHARGE_RENT, UnitCharge.CHARGE_RECURRING),
        effective_from__lte=start,
    ).filter(
        Q(effective_to__isnull=True) | Q(effective_to__gte=start)
    ).order_by("unit_id", "charge_type", "charge_code", "effective_from", "id"):
        charges_by_unit.setdefault(charge.unit_id, []).append(charge)

    unit_records = []
    for unit in units:
        active_charges = charges_by_unit.get(unit.pk, [])
        rent_candidates = [
            charge
            for charge in active_charges
            if charge.charge_type == UnitCharge.CHARGE_RENT
        ]
        rent_charge = next(
            (
                charge
                for charge in reversed(rent_candidates)
                if charge.effective_from <= start
                and (charge.effective_to is None or charge.effective_to >= start)
            ),
            rent_candidates[-1] if rent_candidates else None,
        )
        recurring_charges = [
            charge
            for charge in active_charges
            if charge.charge_type == UnitCharge.CHARGE_RECURRING
        ]
        tenancy_records = []
        for tenancy in unit.tenancies.all():
            if tenancy.pk not in tenancy_ids:
                continue
            tenancy_invoices = invoices_by_tenancy.get(tenancy.pk, [])
            invoiced = sum(
                (Decimal(item["total"]) for item in tenancy_invoices),
                Decimal("0.00"),
            )
            paid = sum(
                (Decimal(item["paid"]) for item in tenancy_invoices),
                Decimal("0.00"),
            )
            waived = sum(
                (Decimal(item["waived"]) for item in tenancy_invoices),
                Decimal("0.00"),
            )
            balance = sum(
                (Decimal(item["balance"]) for item in tenancy_invoices),
                Decimal("0.00"),
            )
            tenancy_records.append(
                {
                    "id": tenancy.pk,
                    "tenant_name": tenancy.tenant.name,
                    "tenancy_type": tenancy.tenancy_type,
                    "start_date": tenancy.start_date.isoformat(),
                    "end_date": tenancy.end_date.isoformat() if tenancy.end_date else None,
                    "status": tenancy.status,
                    "invoiced": str(invoiced),
                    "paid": str(paid),
                    "waived": str(waived),
                    "balance": str(balance),
                    "payment_status": (
                        "not_invoiced"
                        if not tenancy_invoices
                        else "cleared"
                        if balance == 0
                        else "partially_paid"
                        if paid > 0 or waived > 0
                        else "unpaid"
                    ),
                    "invoices": tenancy_invoices,
                }
            )
        unit_records.append(
            {
                "id": unit.pk,
                "code": unit.code,
                "unit_type": unit.unit_type,
                "status": unit.status,
                "monthly_rent": str(
                    rent_charge.amount
                    if rent_charge
                    else (
                        unit.unit_type_definition.monthly_rent
                        if unit.unit_type_definition_id
                        else property_obj.default_rent
                    )
                ),
                "fixed_utilities": str(
                    sum(
                        (charge.amount for charge in recurring_charges),
                        Decimal("0.00"),
                    )
                ),
                "fixed_utility_items": [
                    {"name": charge.name, "amount": str(charge.amount)}
                    for charge in recurring_charges
                ],
                "tenancies": tenancy_records,
            }
        )

    return JsonResponse(
        {
            "agency": {"id": membership.agency_id, "name": membership.agency.name},
            "period": {"from": start.isoformat(), "to": end.isoformat()},
            "property": {
                "id": property_obj.pk,
                "name": property_obj.name,
                "property_type": property_obj.property_type,
                "location": property_obj.location,
                "address": property_obj.address,
                "unit_count": len(unit_records),
                "branch": {
                    "id": property_obj.branch_id,
                    "name": property_obj.branch.name,
                    "town": property_obj.branch.town,
                },
                "landlord": (
                    {"id": property_obj.landlord_id, "name": property_obj.landlord.name}
                    if property_obj.landlord_id
                    else None
                ),
                **_director_property_profile(property_obj, start),
            },
            "summary": {
                "invoice_count": summary["invoice_count"],
                "invoiced": str(summary["invoiced"]),
                "move_in_invoiced": str(summary["move_in_invoiced"]),
                "monthly_invoiced": str(summary["monthly_invoiced"]),
                "monthly_paid": str(summary["monthly_paid"]),
                "monthly_waived": str(summary["monthly_waived"]),
                "monthly_balance": str(summary["monthly_balance"]),
                "move_in_paid": str(summary["move_in_paid"]),
                "other_invoiced": str(summary["other_invoiced"]),
                "paid": str(summary["paid"]),
                "waived": str(summary["waived"]),
                "balance": str(summary["balance"]),
                "expenses": str(expenses),
                "move_out_refunded": str(move_out_refunded),
            },
            "units": unit_records,
        }
    )


def _remittance_payload(remittance):
    return {
        "id": remittance.pk,
        "landlord_id": remittance.landlord_id,
        "landlord_name": remittance.landlord.name,
        "branch_id": remittance.landlord.branch_id,
        "branch_name": remittance.landlord.branch.name,
        "period_start": remittance.period_start.isoformat(),
        "period_end": remittance.period_end.isoformat(),
        "revision": remittance.revision,
        "collected_amount": str(remittance.collected_amount),
        "commission_amount": str(remittance.commission_amount),
        "expenses_amount": str(remittance.expenses_amount),
        "tax_amount": str(remittance.tax_amount) if remittance.tax_amount is not None else None,
        "net_payout": str(remittance.net_payout),
        "status": remittance.status,
        "prepared_by": (
            remittance.prepared_by.get_full_name() or remittance.prepared_by.get_username()
            if remittance.prepared_by_id
            else None
        ),
        "prepared_by_id": remittance.prepared_by_id,
        "reviewed_by": (
            remittance.reviewed_by.get_full_name() or remittance.reviewed_by.get_username()
            if remittance.reviewed_by_id
            else None
        ),
        "rejection_reason": remittance.rejection_reason,
        "payout_reference": remittance.payout_reference,
        "payout_date": remittance.payout_date.isoformat() if remittance.payout_date else None,
    }


@require_GET
def director_financials(request):
    membership, error = _director_membership(request, request.GET.get("agency_id"))
    if error:
        return error
    branches, error = _branch_scope(request, membership)
    if error:
        return error
    start, end, error = _financial_period_parameter(request)
    if error:
        return error
    invoice_queryset = Invoice.objects.filter(
        branch__in=branches,
        status=Invoice.STATUS_ISSUED,
        period_start__range=(start, end),
    )
    invoice_summary, invoice_records = _invoice_period_report(invoice_queryset)
    move_in_invoice_ids = [
        item["id"] for item in invoice_records if item["is_move_in"]
    ]
    monthly_invoice_ids = [
        item["id"]
        for item in invoice_records
        if not item["is_move_in"]
        and item["invoice_type"] == Invoice.TYPE_STANDARD
    ]
    monthly_collected = _invoice_collections(monthly_invoice_ids, start, end)
    move_in_collected = _invoice_collections(move_in_invoice_ids)
    remittances = list(
        LandlordRemittance.objects.filter(
            landlord__branch__in=branches,
            period_start__lte=end,
            period_end__gte=start,
        )
        .select_related("landlord__branch", "prepared_by", "reviewed_by")
        .order_by("-period_end", "-revision", "-id")
    )
    commission_revenue = Decimal("0.00")
    for remittance in remittances:
        if remittance.status == LandlordRemittance.STATUS_REJECTED:
            continue
        commission_revenue += remittance.commission_amount

    cash_balances = {
        pot: Decimal("0.00")
        for pot in LedgerPot.values
    }
    cash_account_lines = (
        JournalLine.objects.filter(
            entry__agency=membership.agency,
            entry__posted_at__isnull=False,
            account__account_type=ChartOfAccount.TYPE_ASSET,
            account__pot__in=LedgerPot.values,
        )
        .filter(
            Q(account__is_bank_account=True)
            | Q(account__code__in=("1000", "1050", "1100", "1200"))
        )
        .values("account__pot")
        .annotate(debits=Sum("debit"), credits=Sum("credit"))
    )
    for row in cash_account_lines:
        cash_balances[row["account__pot"]] = (
            (row["debits"] or Decimal("0.00"))
            - (row["credits"] or Decimal("0.00"))
        )
    deposit_liability_balance = (
        DepositAccount.objects.filter(
            tenancy__unit__property__branch__agency=membership.agency,
        ).aggregate(total=Sum("balance"))["total"]
        or Decimal("0.00")
    )

    expense_totals = JournalLine.objects.filter(
        entry__agency=membership.agency,
        entry__posted_at__isnull=False,
        entry__effective_at__date__range=(start, end),
        account__account_type=ChartOfAccount.TYPE_EXPENSE,
        account__pot=LedgerPot.AGENCY_INCOME,
    ).aggregate(debits=Sum("debit"), credits=Sum("credit"))
    agency_operating_expenses = (
        (expense_totals["debits"] or Decimal("0.00"))
        - (expense_totals["credits"] or Decimal("0.00"))
    )
    branch_id = request.GET.get("branch_id")
    if branch_id:
        expense_totals = JournalLine.objects.filter(
            entry__agency=membership.agency,
            entry__posted_at__isnull=False,
            entry__effective_at__date__range=(start, end),
            account__account_type=ChartOfAccount.TYPE_EXPENSE,
            account__pot=LedgerPot.AGENCY_INCOME,
            property__branch__in=branches,
        ).aggregate(debits=Sum("debit"), credits=Sum("credit"))
        agency_operating_expenses = (
            (expense_totals["debits"] or Decimal("0.00"))
            - (expense_totals["credits"] or Decimal("0.00"))
        )
    agency_net_operating_profit = commission_revenue - agency_operating_expenses
    profit_is_agency_wide = not branch_id
    move_out_refund_issued, move_out_refund_paid = _move_out_refund_totals(
        branches,
        start,
        end,
    )

    tax_filings = list(
        TaxFiling.objects.filter(
            agency=membership.agency,
            period_start__lte=end,
            period_end__gte=start,
        ).order_by("due_date", "tax_type", "id")
    )
    tax_totals = {
        TaxFiling.TAX_VAT: Decimal("0.00"),
        TaxFiling.TAX_MRI_WITHHELD: Decimal("0.00"),
        TaxFiling.TAX_MRI_SELF_FILED: Decimal("0.00"),
    }
    for filing in tax_filings:
        tax_totals[filing.tax_type] += filing.tax_amount
    return JsonResponse(
        {
            "agency": {"id": membership.agency_id, "name": membership.agency.name},
            "period": {"from": start.isoformat(), "to": end.isoformat()},
            "summary": {
                "billed_rent": str(invoice_summary["monthly_invoiced"]),
                "gross_rent_expected": str(invoice_summary["monthly_invoiced"]),
                "collected_rent": str(monthly_collected),
                "agency_commission_revenue": str(commission_revenue),
                "agency_operating_expenses": str(agency_operating_expenses),
                "agency_net_operating_profit": str(agency_net_operating_profit),
                "vat_due": str(tax_totals[TaxFiling.TAX_VAT]),
                "mri_withheld": str(tax_totals[TaxFiling.TAX_MRI_WITHHELD]),
                "mri_self_filed": str(tax_totals[TaxFiling.TAX_MRI_SELF_FILED]),
                "move_in_invoiced": str(invoice_summary["move_in_invoiced"]),
                "move_in_collected": str(move_in_collected),
                "move_out_refund_issued": str(move_out_refund_issued),
                "move_out_refund_paid": str(move_out_refund_paid),
                "monthly_invoiced": str(invoice_summary["monthly_invoiced"]),
                "other_invoiced": str(invoice_summary["other_invoiced"]),
                "paid_against_invoices": str(monthly_collected),
                "arrears": str(invoice_summary["monthly_balance"]),
                "paid_payouts": str(sum(
                    (
                        item.net_payout
                        for item in remittances
                        if item.status == LandlordRemittance.STATUS_PAID
                    ),
                    Decimal("0.00"),
                )),
            },
            "three_pot_balances": {
                "agency_income": str(cash_balances[LedgerPot.AGENCY_INCOME]),
                "landlord_trust": str(cash_balances[LedgerPot.LANDLORD_TRUST]),
                "deposit_trust": str(cash_balances[LedgerPot.DEPOSIT_TRUST]),
                "tenant_deposit_liability": str(deposit_liability_balance),
                "scope": "agency",
            },
            "profit_scope": "agency" if profit_is_agency_wide else "branch",
            "tax_filings": [
                {
                    "id": item.pk,
                    "tax_type": item.tax_type,
                    "period_start": item.period_start.isoformat(),
                    "period_end": item.period_end.isoformat(),
                    "due_date": item.due_date.isoformat(),
                    "taxable_amount": str(item.taxable_amount),
                    "tax_amount": str(item.tax_amount),
                    "status": item.status,
                    "receipt_reference": item.receipt_reference or None,
                    "filed_at": item.filed_at.isoformat() if item.filed_at else None,
                }
                for item in tax_filings
            ],
            "remittances": [_remittance_payload(item) for item in remittances],
        }
    )


@require_GET
def director_audit_logs(request):
    membership, error = _director_membership(request, request.GET.get("agency_id"))
    if error:
        return error
    logs = AuditLog.objects.filter(agency=membership.agency).select_related("user")
    action = request.GET.get("action", "").strip()
    user_search = request.GET.get("user", "").strip()
    start_value = request.GET.get("from", "").strip()
    end_value = request.GET.get("to", "").strip()
    try:
        if start_value:
            logs = logs.filter(timestamp__date__gte=date.fromisoformat(start_value))
        if end_value:
            logs = logs.filter(timestamp__date__lte=date.fromisoformat(end_value))
    except ValueError:
        return _problem(400, "Invalid date range", "from and to must use YYYY-MM-DD.", "invalid-date-range")
    if action:
        logs = logs.filter(action__icontains=action)
    if user_search:
        logs = logs.filter(
            Q(user__email__icontains=user_search)
            | Q(user__username__icontains=user_search)
            | Q(user__profile__name__icontains=user_search)
        )
    return JsonResponse(
        {
            "events": [
                {
                    "id": item.pk,
                    "timestamp": item.timestamp.isoformat(),
                    "user": (
                        item.user.profile.name
                        if item.user_id and hasattr(item.user, "profile")
                        else item.user.get_username()
                        if item.user_id
                        else "System"
                    ),
                    "email": item.user.email if item.user_id else None,
                    "action": item.action,
                    "entity": item.entity,
                    "old_values": item.old_values,
                    "new_values": item.new_values,
                    "ip_address": item.ip_address,
                }
                for item in logs.order_by("-timestamp", "-id")[:200]
            ]
        }
    )


def _settings_payload(settings_record, branches):
    branch_rows = []
    for branch in branches.order_by("name", "id"):
        policy = getattr(branch, "arrears_policy", None)
        branch_rows.append(
            {
                "id": branch.pk,
                "name": branch.name,
                "town": branch.town,
                "paybill_numbers": branch.paybill_numbers,
                "grace_period_days": policy.grace_days if policy else settings_record.grace_period_days,
                "penalty_type": policy.penalty_type if policy else settings_record.penalty_type,
                "penalty_rate": str(policy.penalty_rate if policy else settings_record.penalty_rate),
                "penalty_flat_fee": str(policy.penalty_flat_fee if policy else settings_record.penalty_flat_fee),
            }
        )
    return {
        "agency": {"id": settings_record.agency_id, "name": settings_record.agency.name},
        "settings": {
            "mri_tax_rate": str(settings_record.mri_tax_rate),
            "commission_vat_enabled": settings_record.commission_vat_enabled,
            "commission_vat_rate": str(settings_record.commission_vat_rate),
            "grace_period_days": settings_record.grace_period_days,
            "penalty_type": settings_record.penalty_type,
            "penalty_rate": str(settings_record.penalty_rate),
            "penalty_flat_fee": str(settings_record.penalty_flat_fee),
            "sms_templates": settings_record.sms_templates,
            "updated_at": settings_record.updated_at.isoformat(),
        },
        "branches": branch_rows,
    }


@require_http_methods(["GET", "PATCH"])
def director_settings(request):
    if request.method == "GET":
        agency_id = request.GET.get("agency_id")
    else:
        try:
            body = json.loads(request.body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict):
            return _problem(400, "Invalid request", "A JSON object is required.", "invalid-request")
        agency_id = body.get("agency_id")
    membership, error = _director_membership(request, agency_id)
    if error:
        return error
    settings_record, _ = AgencySettings.objects.get_or_create(agency=membership.agency)
    branches = Branch.objects.filter(agency=membership.agency).select_related("arrears_policy")
    if request.method == "GET":
        return JsonResponse(_settings_payload(settings_record, branches))

    allowed = {
        "grace_period_days",
        "penalty_type",
        "penalty_rate",
        "penalty_flat_fee",
        "sms_templates",
        "branch_paybills",
    }
    if set(body) - allowed - {"agency_id"}:
        return _problem(400, "Invalid settings", "The request contains unsupported settings.", "invalid-agency-settings")
    old_values = {
        "mri_tax_rate": str(settings_record.mri_tax_rate),
        "commission_vat_enabled": settings_record.commission_vat_enabled,
        "commission_vat_rate": str(settings_record.commission_vat_rate),
        "grace_period_days": settings_record.grace_period_days,
        "penalty_type": settings_record.penalty_type,
        "penalty_rate": str(settings_record.penalty_rate),
        "penalty_flat_fee": str(settings_record.penalty_flat_fee),
        "sms_templates": settings_record.sms_templates,
        "branch_paybills": {
            str(branch.pk): branch.paybill_numbers for branch in branches
        },
    }
    decimal_fields = ("penalty_rate", "penalty_flat_fee")
    try:
        for field in decimal_fields:
            if field in body:
                setattr(settings_record, field, Decimal(str(body[field])))
        if "grace_period_days" in body:
            value = body["grace_period_days"]
            if isinstance(value, bool):
                raise ValueError
            settings_record.grace_period_days = int(value)
    except (InvalidOperation, TypeError, ValueError):
        return _problem(400, "Invalid settings", "Tax and penalty rates must be valid numbers and grace_period_days must be an integer.", "invalid-agency-settings")
    if "penalty_type" in body:
        settings_record.penalty_type = body["penalty_type"]
    if "sms_templates" in body:
        templates = body["sms_templates"]
        if not isinstance(templates, dict) or any(
            not isinstance(key, str)
            or not isinstance(value, str)
            or len(key) > 80
            or len(value) > 500
            for key, value in templates.items()
        ):
            return _problem(400, "Invalid SMS templates", "SMS templates must be an object with text values no longer than 500 characters.", "invalid-agency-settings")
        settings_record.sms_templates = templates
    branch_paybills = body.get("branch_paybills", {})
    if not isinstance(branch_paybills, dict):
        return _problem(400, "Invalid branch Paybill", "branch_paybills must be an object keyed by assigned branch IDs.", "invalid-agency-settings")
    branch_ids = {str(branch.pk): branch for branch in branches}
    for branch_id, numbers in branch_paybills.items():
        if branch_id not in branch_ids:
            return _problem(400, "Invalid branch Paybill", "A Paybill entry references a branch outside this agency.", "invalid-agency-settings")
        if not isinstance(numbers, list) or any(
            not isinstance(number, str) or not number.strip() or len(number.strip()) > 32
            for number in numbers
        ):
            return _problem(400, "Invalid branch Paybill", "Each branch Paybill value must be a list of non-empty strings up to 32 characters.", "invalid-agency-settings")
    settings_record.updated_by = request.user
    try:
        settings_record.full_clean()
        with transaction.atomic():
            settings_record.save()
            if any(
                field in body
                for field in ("grace_period_days", "penalty_type", "penalty_rate", "penalty_flat_fee")
            ):
                for branch in branches:
                    ArrearsPolicy.objects.update_or_create(
                        branch=branch,
                        defaults={
                            "grace_days": settings_record.grace_period_days,
                            "penalty_type": settings_record.penalty_type,
                            "penalty_rate": settings_record.penalty_rate,
                            "penalty_flat_fee": settings_record.penalty_flat_fee,
                        },
                    )
            for branch_id, numbers in branch_paybills.items():
                branch = branch_ids[branch_id]
                branch.paybill_numbers = list(dict.fromkeys(number.strip() for number in numbers))
                branch.save(update_fields=["paybill_numbers"])
            record_audit_event(
                request,
                "agency.settings_updated",
                "AgencySettings",
                old_values=old_values,
                new_values={
                    "agency_id": membership.agency_id,
                    "mri_tax_rate": str(settings_record.mri_tax_rate),
                    "commission_vat_enabled": settings_record.commission_vat_enabled,
                    "commission_vat_rate": str(settings_record.commission_vat_rate),
                    "grace_period_days": settings_record.grace_period_days,
                    "penalty_type": settings_record.penalty_type,
                    "penalty_rate": str(settings_record.penalty_rate),
                    "penalty_flat_fee": str(settings_record.penalty_flat_fee),
                    "sms_templates": settings_record.sms_templates,
                    "branch_paybills": {
                        str(branch.pk): branch.paybill_numbers
                        for branch in branches
                    },
                },
                agency=membership.agency,
            )
    except (ValidationError, IntegrityError, ValueError) as error:
        return _problem(400, "Invalid settings", str(error), "invalid-agency-settings")
    return JsonResponse(_settings_payload(settings_record, branches))


def _tax_configuration_payload(configuration):
    return {
        "id": configuration.pk,
        "version": configuration.version,
        "effective_from": configuration.effective_from.isoformat(),
        "effective_to": (
            configuration.effective_to.isoformat()
            if configuration.effective_to
            else None
        ),
        "status": configuration.status,
        "vat_registered": configuration.vat_registered,
        "vat_rate": str(configuration.vat_rate),
        "vat_on_commission_mode": configuration.vat_on_commission_mode,
        "mri_rate": str(configuration.mri_rate),
        "default_commission_rate": str(configuration.default_commission_rate),
        "default_letting_fee_rate": str(configuration.default_letting_fee_rate),
        "monthly_remittance_day": configuration.monthly_remittance_day,
        "grace_period_days": configuration.grace_period_days,
        "configured_by": configuration.configured_by.get_full_name()
        or configuration.configured_by.get_username(),
        "configured_at": configuration.created_at.isoformat()
        if configuration.created_at
        else None,
    }


@require_http_methods(["GET", "POST"])
def director_tax_configurations(request):
    if request.method == "GET":
        agency_id = request.GET.get("agency_id")
        body = None
    else:
        try:
            body = json.loads(request.body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict):
            return _problem(400, "Invalid request", "A JSON object is required.", "invalid-request")
        agency_id = body.get("agency_id")
    membership, error = _director_membership(request, agency_id)
    if error:
        return error

    configurations = TaxConfiguration.objects.filter(
        agency=membership.agency,
    ).select_related("configured_by").order_by(
        "-effective_from", "-version"
    )
    if request.method == "GET":
        today = timezone.localdate()
        policy = configurations.filter(
            status=TaxConfiguration.STATUS_APPROVED,
            effective_from__lte=today,
        ).filter(
            Q(effective_to__isnull=True) | Q(effective_to__gte=today)
        ).first()
        latest_approved = configurations.filter(
            status=TaxConfiguration.STATUS_APPROVED,
        ).first()
        form_defaults = policy or latest_approved or TaxConfiguration(
            agency=membership.agency,
            effective_from=next_month_start(),
            configured_by=request.user,
            verification_notice=CPA_K_VERIFICATION_NOTICE,
        )
        response_defaults = _tax_configuration_payload(form_defaults)
        for key in (
            "id",
            "version",
            "effective_to",
            "status",
            "configured_by",
            "configured_at",
            "mri_filing_mode",
        ):
            response_defaults.pop(key, None)
        response_defaults["effective_from"] = next_month_start().isoformat()
        return JsonResponse({
            "active": _tax_configuration_payload(policy) if policy else None,
            "form_defaults": response_defaults,
            "configurations": [
                _tax_configuration_payload(item)
                for item in configurations[:25]
            ],
        })

    allowed = {
        "agency_id",
        "effective_from",
        "vat_registered",
        "vat_rate",
        "vat_on_commission_mode",
        "mri_rate",
        "default_commission_rate",
        "default_letting_fee_rate",
        "monthly_remittance_day",
        "grace_period_days",
    }
    if set(body) - allowed:
        return _problem(400, "Invalid tax policy", "The request contains unsupported fields.", "invalid-tax-policy")
    today = timezone.localdate()
    previous_policy = configurations.filter(
        status=TaxConfiguration.STATUS_APPROVED,
        effective_from__lte=today,
    ).filter(
        Q(effective_to__isnull=True) | Q(effective_to__gte=today)
    ).first()
    try:
        configuration = set_tax_configuration(
            agency=membership.agency,
            configured_by=request.user,
            values={key: value for key, value in body.items() if key != "agency_id"},
        )
    except ValidationError as error:
        detail = error.message_dict if hasattr(error, "message_dict") else str(error)
        return _problem(400, "Invalid tax policy", detail, "invalid-tax-policy")
    record_audit_event(
        request,
        "tax_policy.configured",
        "TaxConfiguration",
        old_values=_tax_configuration_payload(previous_policy) if previous_policy else None,
        new_values=_tax_configuration_payload(configuration),
        agency=membership.agency,
    )
    return JsonResponse(
        {"configuration": _tax_configuration_payload(configuration)},
        status=201,
    )
