import calendar
from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from users.financial_categories import charge_category_for
from users.financial_ledger import ensure_default_chart_of_accounts, post_journal_entry
from users.financial_policies import (
    agreement_terms_for,
    commissionable_fixed_utility,
    next_month_start,
    tax_configuration_for,
)
from users.models import (
    AccountingPeriodLock,
    ArrearsWaiver,
    DepositRefundPayable,
    Invoice,
    InvoiceLine,
    JournalEntry,
    LandlordDeficitCarryForward,
    LandlordRemittance,
    MoveInPayment,
    MoveInPaymentAllocation,
    MoveOutSettlement,
    Payment,
    Property,
    PropertyExpense,
    RemittanceBatch,
    RemittancePropertyLine,
    TaxFiling,
    TenantExitReceivable,
)
from users.move_in_accounting import allocate_move_in_payment

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
UNCONFIRMED_INSTRUMENTS = (
    Payment.INSTRUMENT_PENDING,
    Payment.INSTRUMENT_BOUNCED,
)
CATEGORY_PRIORITY = (
    InvoiceLine.CATEGORY_BASE_RENT,
    InvoiceLine.CATEGORY_FIXED_UTILITY,
    InvoiceLine.CATEGORY_METERED_WATER,
    InvoiceLine.CATEGORY_LATE_PENALTY,
    InvoiceLine.CATEGORY_OTHER,
    InvoiceLine.CATEGORY_SECURITY_DEPOSIT,
    InvoiceLine.CATEGORY_UTILITY_DEPOSIT,
    InvoiceLine.CATEGORY_LETTING_FEE,
)


def _money(value):
    try:
        amount = Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError("A financial amount is invalid.") from None
    if not amount.is_finite() or amount < ZERO:
        raise ValidationError("Financial amounts cannot be negative.")
    return amount


def _add_working_days(value, working_days):
    current = value
    added = 0
    while added < working_days:
        current += timedelta(days=1)
        if current.weekday() < 5:
            added += 1
    return current


def _move_in_letting_fee_vat(agency, period_start, period_end, tax_configuration):
    if not tax_configuration.vat_registered:
        return ZERO, ZERO
    allocations = MoveInPaymentAllocation.objects.filter(
        payment__status=MoveInPayment.STATUS_SUCCESS,
        payment__settlement__unit__property__branch__agency=agency,
        charge_category=InvoiceLine.CATEGORY_LETTING_FEE,
    ).filter(
        Q(
            payment__payment_date__gte=period_start,
            payment__payment_date__lte=period_end,
        )
        | Q(
            payment__payment_date__isnull=True,
            payment__processed_at__date__gte=period_start,
            payment__processed_at__date__lte=period_end,
        )
    )
    gross_fees = sum((allocation.amount for allocation in allocations), ZERO)
    if gross_fees <= ZERO:
        return ZERO, ZERO
    rate = tax_configuration.vat_rate / Decimal("100")
    if tax_configuration.vat_on_commission_mode == "inclusive":
        vat_amount = _money(gross_fees * rate / (Decimal("1") + rate))
        taxable_amount = _money(gross_fees - vat_amount)
    else:
        taxable_amount = _money(gross_fees)
        vat_amount = _money(gross_fees * rate)
    return taxable_amount, vat_amount


def _period_bounds(period_start):
    if period_start.day != 1:
        raise ValidationError({"period_start": "Remittance periods must start on the first day of a month."})
    last_day = calendar.monthrange(period_start.year, period_start.month)[1]
    period_end = period_start.replace(day=last_day)
    next_month = period_start.replace(day=28) + timedelta(days=4)
    next_month = next_month.replace(day=1)
    tz = timezone.get_current_timezone()
    start_at = timezone.make_aware(datetime.combine(period_start, time.min), tz)
    end_at = timezone.make_aware(datetime.combine(next_month, time.min), tz)
    return period_end, start_at, end_at


def _cash_period_date(value):
    if value is None:
        return None
    return timezone.localtime(value).date() if timezone.is_aware(value) else value.date()


def _payment_cash_date(payment):
    if (
        payment.source == Payment.SOURCE_CHEQUE
        and payment.instrument_status == Payment.INSTRUMENT_CLEARED
        and payment.clearing_date
    ):
        return payment.clearing_date
    return _cash_period_date(payment.received_at)


def _line_order(line):
    category = line.charge_category or charge_category_for(line.charge_type, line.description, line.metadata)
    return CATEGORY_PRIORITY.index(category) if category in CATEGORY_PRIORITY else len(CATEGORY_PRIORITY)


def _invoice_cash_by_category(property_obj, period_start, start_at, end_at):
    collected = defaultdict(lambda: ZERO)
    fixed_utility_by_name = defaultdict(lambda: ZERO)
    invoices = (
        Invoice.objects.filter(
            tenancy__unit__property=property_obj,
        )
        .filter(
            Q(
                payment_allocations__payment__received_at__gte=start_at,
                payment_allocations__payment__received_at__lt=end_at,
            )
            | Q(
                payment_allocations__payment__source=Payment.SOURCE_CHEQUE,
                payment_allocations__payment__instrument_status=Payment.INSTRUMENT_CLEARED,
                payment_allocations__payment__clearing_date__gte=period_start,
                payment_allocations__payment__clearing_date__lte=_period_bounds(period_start)[0],
            )
        )
        .exclude(status=Invoice.STATUS_VOID)
        .distinct()
        .prefetch_related("lines", "payment_allocations__payment", "payment_allocations__invoice_line")
    )
    for invoice in invoices:
        lines = list(invoice.lines.all())
        if any(isinstance(line.metadata, dict) and "move_in_charge_id" in line.metadata for line in lines):
            continue
        lines.sort(key=lambda line: (_line_order(line), line.pk))
        balances = {line.pk: _money(line.amount) for line in lines}
        allocations = sorted(
            invoice.payment_allocations.all(),
            key=lambda row: (row.payment.received_at, row.pk),
        )
        for allocation in allocations:
            payment = allocation.payment
            if payment.instrument_status in UNCONFIRMED_INSTRUMENTS:
                continue
            cash_date = _payment_cash_date(payment)
            if cash_date is None:
                continue
            current_period = period_start <= cash_date <= _period_bounds(period_start)[0]
            remaining = _money(allocation.amount)
            if allocation.invoice_line_id:
                line = allocation.invoice_line
                if line.invoice_id != invoice.pk:
                    raise ValidationError("A payment allocation references a line from another invoice.")
                category = line.charge_category or charge_category_for(
                    line.charge_type,
                    line.description,
                    line.metadata,
                )
                applied = remaining
                balances[line.pk] = max(balances.get(line.pk, ZERO) - applied, ZERO)
                if current_period:
                    collected[category] += applied
                    if category == InvoiceLine.CATEGORY_FIXED_UTILITY:
                        fixed_utility_by_name[line.description] += applied
                continue

            for line in lines:
                if remaining <= ZERO:
                    break
                category = line.charge_category or charge_category_for(
                    line.charge_type,
                    line.description,
                    line.metadata,
                )
                applied = min(balances[line.pk], remaining)
                if applied:
                    balances[line.pk] -= applied
                    remaining -= applied
                    if current_period:
                        collected[category] += applied
                        if category == InvoiceLine.CATEGORY_FIXED_UTILITY:
                            fixed_utility_by_name[line.description] += applied
            if remaining and current_period:
                collected[InvoiceLine.CATEGORY_OTHER] += remaining
    return collected, fixed_utility_by_name


def _move_in_cash_by_category(property_obj, period_start, start_at, end_at):
    collected = defaultdict(lambda: ZERO)
    fixed_utility_by_name = defaultdict(lambda: ZERO)
    deposits = ZERO
    payments = (
        MoveInPayment.objects.filter(
            settlement__unit__property=property_obj,
            status=MoveInPayment.STATUS_SUCCESS,
        )
        .filter(
            Q(processed_at__gte=start_at, processed_at__lt=end_at)
            | Q(processed_at__isnull=True, created_at__gte=start_at, created_at__lt=end_at)
        )
        .select_related("settlement")
        .prefetch_related("charge_allocations")
        .order_by("processed_at", "created_at", "pk")
    )
    for payment in payments:
        allocations = list(payment.charge_allocations.all())
        if not allocations:
            allocations = allocate_move_in_payment(payment)
        for allocation in allocations:
            amount = _money(allocation.amount)
            category = allocation.charge_category
            if category in {
                InvoiceLine.CATEGORY_SECURITY_DEPOSIT,
                InvoiceLine.CATEGORY_UTILITY_DEPOSIT,
            }:
                deposits += amount
            elif category == InvoiceLine.CATEGORY_LETTING_FEE:
                continue
            else:
                collected[category] += amount
                if category == InvoiceLine.CATEGORY_FIXED_UTILITY:
                    fixed_utility_by_name[allocation.description] += amount
    return collected, fixed_utility_by_name, deposits


def property_period_collections(property_obj, period_start):
    period_end, start_at, end_at = _period_bounds(period_start)
    invoice_collections, invoice_fixed = _invoice_cash_by_category(
        property_obj,
        period_start,
        start_at,
        end_at,
    )
    move_in_collections, move_in_fixed, deposits = _move_in_cash_by_category(
        property_obj,
        period_start,
        start_at,
        end_at,
    )
    categories = defaultdict(lambda: ZERO)
    fixed_utility_by_name = defaultdict(lambda: ZERO)
    for source in (invoice_collections, move_in_collections):
        for category, amount in source.items():
            categories[category] += amount
    for source in (invoice_fixed, move_in_fixed):
        for utility_name, amount in source.items():
            fixed_utility_by_name[utility_name] += amount

    waived = (
        ArrearsWaiver.objects.filter(
            tenancy__unit__property=property_obj,
            approved_at__gte=start_at,
            approved_at__lt=end_at,
        ).aggregate(total=Sum("amount"))["total"]
        or ZERO
    )
    expenses = (
        PropertyExpense.objects.filter(
            property=property_obj,
            status=PropertyExpense.STATUS_PAID,
        )
        .filter(Q(expense_period=period_start) | Q(expense_period__isnull=True, effective_from__gte=period_start, effective_from__lte=period_end))
        .aggregate(total=Sum("amount"))["total"]
        or ZERO
    )
    return {
        "base_rent": _money(categories[InvoiceLine.CATEGORY_BASE_RENT]),
        "fixed_utilities": _money(categories[InvoiceLine.CATEGORY_FIXED_UTILITY]),
        "metered_water": _money(categories[InvoiceLine.CATEGORY_METERED_WATER]),
        "other": _money(
            categories[InvoiceLine.CATEGORY_OTHER]
            + categories[InvoiceLine.CATEGORY_LATE_PENALTY]
        ),
        "deposits": _money(deposits),
        "waived": _money(waived),
        "expenses": _money(expenses),
        "fixed_utility_by_name": dict(fixed_utility_by_name),
    }


@transaction.atomic
def record_property_expense_payment(
    *,
    expense,
    paid_by,
    payment_reference,
    paid_at=None,
):
    expense = (
        PropertyExpense.objects.select_for_update(of=("self",))
        .select_related("property__branch__agency", "property__landlord", "approved_by")
        .get(pk=expense.pk)
    )
    payment_reference = (payment_reference or "").strip()
    if not payment_reference:
        raise ValidationError({"payment_reference": "A payment reference is required."})
    if expense.status == PropertyExpense.STATUS_PAID:
        if expense.payment_reference == payment_reference:
            return expense
        raise ValidationError("This expense has already been paid with another reference.")
    if expense.status != PropertyExpense.STATUS_APPROVED:
        raise ValidationError("Only approved expenses can be paid.")
    if expense.approved_by_id == paid_by.pk:
        raise ValidationError("The expense approver cannot also record its payment.")
    agency = expense.property.branch.agency
    accounts = ensure_default_chart_of_accounts(agency)
    paid_at = paid_at or timezone.now()
    entry = post_journal_entry(
        agency=agency,
        reference=f"PROPERTY-EXPENSE-{expense.pk}",
        event_type="property_expense",
        description=f"Paid property expense: {expense.description}",
        effective_at=paid_at,
        created_by=paid_by,
        origin_type="property_expense",
        origin_id=expense.pk,
        lines=[
            {
                "account": accounts["2000"],
                "debit": expense.amount,
                "credit": ZERO,
                "property": expense.property,
                "landlord": expense.property.landlord,
                "memo": f"Expense {expense.pk} paid for landlord",
            },
            {
                "account": accounts["1000"],
                "debit": ZERO,
                "credit": expense.amount,
                "property": expense.property,
                "landlord": expense.property.landlord,
                "memo": payment_reference,
            },
        ],
    )
    expense.status = PropertyExpense.STATUS_PAID
    expense.paid_by = paid_by
    expense.paid_at = paid_at
    expense.payment_reference = payment_reference
    expense.expense_period = paid_at.astimezone(timezone.get_current_timezone()).date().replace(day=1)
    expense.journal_entry = entry
    expense.full_clean()
    expense.save(
        update_fields=[
            "status",
            "paid_by",
            "paid_at",
            "payment_reference",
            "expense_period",
            "journal_entry",
            "updated_at",
        ]
    )
    return expense


@transaction.atomic
def record_landlord_remittance_payout(*, remittance, paid_by, payment_reference, payout_date):
    remittance = (
        LandlordRemittance.objects.select_for_update()
        .select_related("landlord__branch__agency")
        .get(pk=remittance.pk)
    )
    if remittance.status != LandlordRemittance.STATUS_APPROVED or remittance.net_payout <= ZERO:
        raise ValidationError("Only an approved remittance with a positive payout can be recorded.")
    reference = f"LANDLORD-REMITTANCE-{remittance.pk}-PAYOUT"
    existing = JournalEntry.objects.filter(
        agency=remittance.landlord.branch.agency,
        reference=reference,
    ).first()
    if existing is not None:
        return existing

    agency = remittance.landlord.branch.agency
    accounts = ensure_default_chart_of_accounts(agency)
    property_lines = list(
        remittance.property_lines.select_related("property").order_by("property_id", "id")
    )
    lines = []
    if property_lines:
        total_property_payout = sum((line.net_payout for line in property_lines), ZERO)
        if total_property_payout != remittance.net_payout:
            raise ValidationError("Remittance property payouts do not match the approved payout total.")
        for property_line in property_lines:
            if property_line.net_payout <= ZERO:
                continue
            lines.append(
                {
                    "account": accounts["2000"],
                    "debit": property_line.net_payout,
                    "credit": ZERO,
                    "property": property_line.property,
                    "landlord": remittance.landlord,
                    "memo": f"Manual remittance payout {payment_reference}",
                }
            )
    else:
        lines.append(
            {
                "account": accounts["2000"],
                "debit": remittance.net_payout,
                "credit": ZERO,
                "landlord": remittance.landlord,
                "memo": f"Manual remittance payout {payment_reference}",
            }
        )
    lines.append(
        {
            "account": accounts["1000"],
            "debit": ZERO,
            "credit": remittance.net_payout,
            "landlord": remittance.landlord,
            "memo": payment_reference,
        }
    )
    effective_at = timezone.make_aware(
        datetime.combine(payout_date, time.min),
        timezone.get_current_timezone(),
    )
    return post_journal_entry(
        agency=agency,
        reference=reference,
        event_type="landlord_remittance",
        description=f"Manually recorded landlord remittance {remittance.pk}",
        effective_at=effective_at,
        created_by=paid_by,
        origin_type="landlord_remittance",
        origin_id=remittance.pk,
        lines=lines,
    )


@transaction.atomic
def record_remittance_tax_liabilities(*, remittance, recorded_by, effective_at=None):
    remittance = (
        LandlordRemittance.objects.select_for_update()
        .select_related("landlord__branch__agency")
        .get(pk=remittance.pk)
    )
    if remittance.status not in {
        LandlordRemittance.STATUS_AWAITING_APPROVAL,
        LandlordRemittance.STATUS_APPROVED,
        LandlordRemittance.STATUS_NO_PAYOUT,
    }:
        raise ValidationError("Tax liabilities can only be recorded for a remittance being approved or already approved.")
    reference = f"LANDLORD-REMITTANCE-{remittance.pk}-TAX-ACCRUAL"
    existing = JournalEntry.objects.filter(
        agency=remittance.landlord.branch.agency,
        reference=reference,
    ).first()
    if existing is not None:
        return existing

    agency = remittance.landlord.branch.agency
    accounts = ensure_default_chart_of_accounts(agency)
    lines = []
    for property_line in remittance.property_lines.select_related("property").order_by("property_id", "id"):
        mri_amount = property_line.tax_amount or ZERO
        vat_amount = property_line.vat_amount
        if mri_amount + vat_amount <= ZERO:
            continue
        lines.append(
            {
                "account": accounts["2000"],
                "debit": mri_amount + vat_amount,
                "credit": ZERO,
                "property": property_line.property,
                "landlord": remittance.landlord,
                "memo": f"Tax withheld for remittance {remittance.pk}",
            }
        )
        if mri_amount > ZERO:
            lines.append(
                {
                    "account": accounts["2310"],
                    "debit": ZERO,
                    "credit": mri_amount,
                    "property": property_line.property,
                    "landlord": remittance.landlord,
                    "memo": "Landlord MRI withholding payable",
                }
            )
        if vat_amount > ZERO:
            lines.append(
                {
                    "account": accounts["2320"],
                    "debit": ZERO,
                    "credit": vat_amount,
                    "property": property_line.property,
                    "landlord": remittance.landlord,
                    "memo": "Agency output VAT payable",
                }
            )
    if not lines:
        return None
    return post_journal_entry(
        agency=agency,
        reference=reference,
        event_type="tax_withholding",
        description=f"Tax liabilities accrued for landlord remittance {remittance.pk}",
        effective_at=effective_at or timezone.now(),
        created_by=recorded_by,
        origin_type="landlord_remittance",
        origin_id=remittance.pk,
        lines=lines,
    )


def _move_out_deposit_liability_split(settlement):
    tenancy = settlement.tenancy
    deposit_allocations = (
        MoveInPaymentAllocation.objects.filter(
            payment__status=MoveInPayment.STATUS_SUCCESS,
            payment__settlement__tenant_id=tenancy.tenant_id,
            payment__settlement__unit_id=tenancy.unit_id,
            payment__settlement__expected_move_in_date=tenancy.start_date,
            charge_category__in=(
                InvoiceLine.CATEGORY_SECURITY_DEPOSIT,
                InvoiceLine.CATEGORY_UTILITY_DEPOSIT,
            ),
        )
        .values("charge_category")
        .annotate(total=Sum("amount"))
    )
    totals = {row["charge_category"]: row["total"] or ZERO for row in deposit_allocations}
    security = totals.get(InvoiceLine.CATEGORY_SECURITY_DEPOSIT, ZERO)
    utility = totals.get(InvoiceLine.CATEGORY_UTILITY_DEPOSIT, ZERO)
    source_total = security + utility
    current_balance = _money(settlement.deposit_balance)
    if source_total <= ZERO:
        return current_balance, ZERO
    utility_balance = _money(current_balance * utility / source_total)
    utility_balance = min(utility_balance, current_balance)
    return current_balance - utility_balance, utility_balance


@transaction.atomic
def record_move_out_payout_accounting(
    *,
    settlement,
    paid_by,
    payout_reference,
    payout_date,
):
    settlement = (
        MoveOutSettlement.objects.select_for_update(of=("self",))
        .select_related("tenancy__tenant", "tenancy__unit__property__branch__agency", "tenancy__unit__property__landlord")
        .get(pk=settlement.pk)
    )
    if settlement.status != MoveOutSettlement.STATUS_APPROVED:
        raise ValidationError("Only an approved move-out settlement can be recorded.")
    if settlement.deduction_from_deposit + settlement.refund_amount != settlement.deposit_balance:
        raise ValidationError("Move-out deposit deductions and refund do not reconcile to the deposit balance.")

    agency = settlement.tenancy.unit.property.branch.agency
    reference = f"MOVEOUT-SETTLEMENT-{settlement.pk}-ACCOUNTING"
    existing = JournalEntry.objects.filter(agency=agency, reference=reference).first()
    if existing is not None:
        return existing

    accounts = ensure_default_chart_of_accounts(agency)
    security_balance, utility_balance = _move_out_deposit_liability_split(settlement)
    property_obj = settlement.tenancy.unit.property
    tenancy = settlement.tenancy
    lines = []
    for code, amount, category, memo in (
        ("2100", security_balance, InvoiceLine.CATEGORY_SECURITY_DEPOSIT, "Security deposit released"),
        ("2110", utility_balance, InvoiceLine.CATEGORY_UTILITY_DEPOSIT, "Utility deposit released"),
    ):
        if amount > ZERO:
            lines.append(
                {
                    "account": accounts[code],
                    "debit": amount,
                    "credit": ZERO,
                    "property": property_obj,
                    "landlord": property_obj.landlord,
                    "tenancy": tenancy,
                    "charge_category": category,
                    "memo": memo,
                }
            )
    if settlement.refund_amount > ZERO:
        lines.append(
            {
                "account": accounts["1050"],
                "debit": ZERO,
                "credit": settlement.refund_amount,
                "property": property_obj,
                "landlord": property_obj.landlord,
                "tenancy": tenancy,
                "memo": f"Manual tenant refund {payout_reference}",
            }
        )
    if settlement.deduction_from_deposit > ZERO:
        lines.append(
            {
                "account": accounts["2000"],
                "debit": ZERO,
                "credit": settlement.deduction_from_deposit,
                "property": property_obj,
                "landlord": property_obj.landlord,
                "tenancy": tenancy,
                "memo": "Move-out deductions applied to landlord balance",
            }
        )
    if settlement.shortfall_amount > ZERO:
        lines.extend(
            [
                {
                    "account": accounts["2200"],
                    "debit": settlement.shortfall_amount,
                    "credit": ZERO,
                    "property": property_obj,
                    "landlord": property_obj.landlord,
                    "tenancy": tenancy,
                    "memo": "Tenant move-out shortfall receivable",
                },
                {
                    "account": accounts["2000"],
                    "debit": ZERO,
                    "credit": settlement.shortfall_amount,
                    "property": property_obj,
                    "landlord": property_obj.landlord,
                    "tenancy": tenancy,
                    "memo": "Tenant move-out shortfall due to landlord",
                },
            ]
        )
    if not lines:
        return None

    effective_at = timezone.make_aware(
        datetime.combine(payout_date, time.min),
        timezone.get_current_timezone(),
    )
    entry = post_journal_entry(
        agency=agency,
        reference=reference,
        event_type="move_out_payout",
        description=f"Manually recorded move-out settlement {settlement.pk}",
        effective_at=effective_at,
        created_by=paid_by,
        origin_type="move_out_settlement",
        origin_id=settlement.pk,
        lines=lines,
    )
    if settlement.refund_amount > ZERO:
        DepositRefundPayable.objects.update_or_create(
            settlement=settlement,
            defaults={
                "landlord": property_obj.landlord,
                "tenant": tenancy.tenant,
                "amount": settlement.refund_amount,
                "status": "paid",
                "journal_entry": entry,
                "paid_at": effective_at,
                "payout_reference": payout_reference,
            },
        )
    if settlement.shortfall_amount > ZERO:
        receivable, created = TenantExitReceivable.objects.get_or_create(
            settlement=settlement,
            defaults={
                "tenant": tenancy.tenant,
                "amount": settlement.shortfall_amount,
                "amount_collected": ZERO,
                "journal_entry": entry,
            },
        )
        if not created:
            receivable.amount = settlement.shortfall_amount
            receivable.journal_entry = entry
            receivable.save(update_fields=["amount", "journal_entry"])
    return entry


def _property_opening_deficit(landlord, property_obj, period_start):
    previous = (
        LandlordDeficitCarryForward.objects.filter(
            landlord=landlord,
            property=property_obj,
            period_start__lt=period_start,
        )
        .order_by("-period_start", "-id")
        .first()
    )
    return previous.closing_amount if previous else ZERO


def _agreement_commission(terms, collections):
    eligible = collections["base_rent"]
    for utility_name, amount in collections["fixed_utility_by_name"].items():
        if commissionable_fixed_utility(terms, utility_name):
            eligible += amount
    model = terms.get("commission_model")
    if model == "percentage":
        rate = _money(terms.get("commission_rate", 0))
        commission = eligible * rate / Decimal("100")
    elif model == "fixed":
        fee = _money(terms.get("fixed_fee", 0))
        commission = fee
    elif model == "mixed":
        rate = _money(terms.get("commission_rate", 0))
        fee = _money(terms.get("fixed_fee", 0))
        commission = fee + eligible * rate / Decimal("100")
    else:
        raise ValidationError("The active management agreement has an unsupported commission model.")
    return _money(eligible), _money(commission)


def generate_monthly_remittances(*, agency, period_start):
    period_end, _, _ = _period_bounds(period_start)
    if not AccountingPeriodLock.objects.filter(
        agency=agency,
        period_start=period_start,
        period_end=period_end,
        is_locked=True,
    ).exists():
        raise ValidationError("The accounting period must be locked before remittances are generated.")
    tax_configuration = tax_configuration_for(agency=agency, period_start=period_start)
    batch, created = RemittanceBatch.objects.get_or_create(
        agency=agency,
        period_start=period_start,
        defaults={
            "period_end": period_end,
            "started_at": timezone.now(),
        },
    )
    if not created and batch.status == RemittanceBatch.STATUS_COMPLETE:
        return batch
    batch.status = RemittanceBatch.STATUS_RUNNING
    batch.error = ""
    batch.save(update_fields=["status", "error"])

    try:
        properties = list(
            PropertyExpense.objects.filter(
                property__branch__agency=agency,
                property__landlord__isnull=False,
                status=PropertyExpense.STATUS_PAID,
            )
            .filter(Q(expense_period=period_start) | Q(expense_period__isnull=True, effective_from__gte=period_start, effective_from__lte=period_end))
            .values_list("property_id", flat=True)
            .distinct()
        )
        properties.extend(
            Invoice.objects.filter(
                tenancy__unit__property__branch__agency=agency,
                payment_allocations__payment__received_at__gte=_period_bounds(period_start)[1],
                payment_allocations__payment__received_at__lt=_period_bounds(period_start)[2],
            ).values_list("tenancy__unit__property_id", flat=True).distinct()
        )
        properties.extend(
            MoveInPayment.objects.filter(
                settlement__unit__property__branch__agency=agency,
                status=MoveInPayment.STATUS_SUCCESS,
            ).filter(
                Q(processed_at__gte=_period_bounds(period_start)[1], processed_at__lt=_period_bounds(period_start)[2])
                | Q(processed_at__isnull=True, created_at__gte=_period_bounds(period_start)[1], created_at__lt=_period_bounds(period_start)[2])
            ).values_list("settlement__unit__property_id", flat=True).distinct()
        )
        property_ids = set(properties)
        properties_by_landlord = defaultdict(list)
        for property_obj in (
            Property.objects.filter(
                pk__in=property_ids,
                branch__agency=agency,
                landlord__isnull=False,
            )
            .select_related("landlord", "branch")
            .order_by("landlord_id", "pk")
        ):
            properties_by_landlord[property_obj.landlord].append(property_obj)

        mri_by_remittance = defaultdict(lambda: ZERO)
        vat_by_remittance = defaultdict(lambda: ZERO)
        for landlord, landlord_properties in properties_by_landlord.items():
            property_values = []
            for property_obj in landlord_properties:
                collections = property_period_collections(property_obj, period_start)
                agreement, terms = agreement_terms_for(
                    landlord=landlord,
                    property_obj=property_obj,
                    period_start=period_start,
                )
                eligible, commission = _agreement_commission(terms, collections)
                property_values.append(
                    {
                        "property": property_obj,
                        "agreement": agreement,
                        "terms": terms,
                        "collections": collections,
                        "eligible": eligible,
                        "commission": commission,
                    }
                )

            previous_ytd = (
                RemittancePropertyLine.objects.filter(
                    remittance__landlord=landlord,
                    remittance__period_start__year=period_start.year,
                    remittance__period_start__lt=period_start,
                    remittance__status__in=(
                        LandlordRemittance.STATUS_AWAITING_APPROVAL,
                        LandlordRemittance.STATUS_APPROVED,
                        LandlordRemittance.STATUS_PAID,
                        LandlordRemittance.STATUS_NO_PAYOUT,
                    ),
                ).aggregate(total=Sum("base_rent_collected"))["total"]
                or ZERO
            )
            current_year_rent = sum(
                (
                    value["collections"]["base_rent"]
                    for value in property_values
                ),
                ZERO,
            )
            minimum_annual_rent = (
                tax_configuration.mri_annual_min_kes
                if tax_configuration.mri_annual_min_kes > ZERO
                else tax_configuration.mri_annual_threshold
            )
            mri_threshold_met = (
                previous_ytd + current_year_rent >= minimum_annual_rent
                and previous_ytd + current_year_rent <= tax_configuration.mri_annual_max_kes
            )
            property_lines = []
            for value in property_values:
                property_obj = value["property"]
                collections = value["collections"]
                agreement = value["agreement"]
                terms = value["terms"]
                commission_gross = value["commission"]
                mri_mode = terms.get("mri_mode")
                property_classification = terms.get("property_classification") or property_obj.tax_classification
                if property_classification == "commercial":
                    mri_mode = "exempt_commercial"
                if mri_mode not in {
                    "agency_withholds",
                    "landlord_self_files",
                    "exempt_commercial",
                }:
                    mri_enabled = bool(terms.get("mri_enabled", agreement.mri_enabled))
                    mri_mode = (
                        "agency_withholds"
                        if mri_enabled and tax_configuration.mri_filing_mode == "withheld"
                        else "landlord_self_files"
                        if mri_enabled
                        else "exempt_commercial"
                    )
                mri_due = (
                    _money(collections["base_rent"] * tax_configuration.mri_rate / Decimal("100"))
                    if mri_mode != "exempt_commercial" and mri_threshold_met
                    else ZERO
                )
                mri_withheld = (
                    mri_due
                    if mri_mode == "agency_withholds"
                    else ZERO
                )
                if tax_configuration.vat_registered:
                    vat_rate = tax_configuration.vat_rate / Decimal("100")
                    vat = _money(
                        commission_gross * (
                            vat_rate / (Decimal("1") + vat_rate)
                            if tax_configuration.vat_on_commission_mode == "inclusive"
                            else vat_rate
                        )
                    )
                else:
                    vat = ZERO
                commission = (
                    _money(commission_gross - vat)
                    if tax_configuration.vat_registered
                    and tax_configuration.vat_on_commission_mode == "inclusive"
                    else commission_gross
                )
                available = sum(
                    (
                        collections["base_rent"],
                        collections["fixed_utilities"],
                        collections["metered_water"],
                        collections["other"],
                    ),
                    ZERO,
                )
                opening_deficit = _property_opening_deficit(
                    landlord,
                    property_obj,
                    period_start,
                )
                deductions = commission + vat + mri_withheld + collections["expenses"]
                net_payout = max(available - deductions - opening_deficit, ZERO)
                closing_deficit = max(opening_deficit + deductions - available, ZERO)
                property_lines.append(
                    {
                        **value,
                        "commission": commission,
                        "mri_mode": mri_mode,
                        "mri_due": mri_due,
                        "mri_withheld": mri_withheld,
                        "vat": vat,
                        "available": _money(available),
                        "opening_deficit": _money(opening_deficit),
                        "closing_deficit": _money(closing_deficit),
                        "net_payout": _money(net_payout),
                    }
                )

            with transaction.atomic():
                existing = LandlordRemittance.objects.filter(
                    landlord=landlord,
                    period_start=period_start,
                    period_end=period_end,
                ).order_by("-revision").first()
                if existing:
                    remittance = existing
                    if remittance.status != LandlordRemittance.STATUS_REJECTED:
                        existing_lines = list(remittance.property_lines.all())
                        mri_by_remittance[remittance.pk] = sum(
                            (
                                _money(line.snapshot.get("mri_due", line.tax_amount))
                                for line in existing_lines
                            ),
                            ZERO,
                        )
                        vat_by_remittance[remittance.pk] = sum(
                            (line.vat_amount for line in existing_lines),
                            ZERO,
                        )
                        continue
                    revision = remittance.revision + 1
                else:
                    revision = 1
                collected_total = sum((line["available"] for line in property_lines), ZERO)
                commission_total = sum((line["commission"] for line in property_lines), ZERO)
                expenses_total = sum((line["collections"]["expenses"] for line in property_lines), ZERO)
                mri_total = sum((line["mri_withheld"] for line in property_lines), ZERO)
                vat_total = sum((line["vat"] for line in property_lines), ZERO)
                net_total = sum((line["net_payout"] for line in property_lines), ZERO)
                snapshot = {
                    "period_start": period_start.isoformat(),
                    "period_end": period_end.isoformat(),
                    "tax_configuration_id": tax_configuration.pk,
                    "tax_verification_notice": tax_configuration.verification_notice,
                    "mri_filing_mode": tax_configuration.mri_filing_mode,
                    "vat_on_commission_mode": tax_configuration.vat_on_commission_mode,
                    "mri_due": str(sum((line["mri_due"] for line in property_lines), ZERO)),
                    "properties": [
                        {
                            "property_id": line["property"].pk,
                            "property_name": line["property"].name,
                            "property_classification": (
                                line["terms"].get("property_classification")
                                or line["property"].tax_classification
                            ),
                            "base_rent_collected": str(line["collections"]["base_rent"]),
                            "fixed_utilities_collected": str(line["collections"]["fixed_utilities"]),
                            "metered_water_collected": str(line["collections"]["metered_water"]),
                            "other_collected": str(line["collections"]["other"]),
                            "deposits_collected": str(line["collections"]["deposits"]),
                            "commissionable_collected": str(line["eligible"]),
                            "commission_amount": str(line["commission"]),
                            "commission_gross_amount": str(
                                line["commission"] + line["vat"]
                                if tax_configuration.vat_registered
                                and tax_configuration.vat_on_commission_mode == "inclusive"
                                else line["commission"]
                            ),
                            "expenses_amount": str(line["collections"]["expenses"]),
                            "waived_amount": str(line["collections"]["waived"]),
                            "mri_due": str(line["mri_due"]),
                            "mri_withheld": str(line["mri_withheld"]),
                            "mri_mode": line["mri_mode"],
                            "vat_amount": str(line["vat"]),
                            "opening_deficit": str(line["opening_deficit"]),
                            "closing_deficit": str(line["closing_deficit"]),
                            "net_payout": str(line["net_payout"]),
                            "commissionable_fixed_utilities": line["terms"].get(
                                "commissionable_fixed_utilities",
                                False,
                            ),
                        }
                        for line in property_lines
                    ],
                }
                remittance = LandlordRemittance.objects.create(
                    landlord=landlord,
                    period_start=period_start,
                    period_end=period_end,
                    revision=revision,
                    statement_snapshot=snapshot,
                    collected_amount=_money(collected_total),
                    commission_amount=_money(commission_total),
                    expenses_amount=_money(expenses_total),
                    tax_amount=_money(mri_total + vat_total),
                    net_payout=_money(net_total),
                    prepared_by=None,
                )
                for line in property_lines:
                    collections = line["collections"]
                    RemittancePropertyLine.objects.create(
                        remittance=remittance,
                        property=line["property"],
                        base_rent_collected=collections["base_rent"],
                        fixed_utilities_collected=collections["fixed_utilities"],
                        metered_water_collected=collections["metered_water"],
                        other_collected=collections["other"],
                        deposits_collected=collections["deposits"],
                        commissionable_collected=line["eligible"],
                        waived_amount=collections["waived"],
                        expenses_amount=collections["expenses"],
                        commission_amount=line["commission"],
                        tax_amount=line["mri_withheld"],
                        vat_amount=line["vat"],
                        opening_deficit=line["opening_deficit"],
                        closing_deficit=line["closing_deficit"],
                        net_payout=line["net_payout"],
                        snapshot={
                            "agreement_id": line["agreement"].pk,
                            "mri_due": str(line["mri_due"]),
                            "mri_mode": line["mri_mode"],
                        },
                    )
                    LandlordDeficitCarryForward.objects.update_or_create(
                        landlord=landlord,
                        property=line["property"],
                        period_start=period_start,
                        defaults={
                            "opening_amount": line["opening_deficit"],
                            "deficit_amount": max(
                                line["closing_deficit"] - line["opening_deficit"],
                                ZERO,
                            ),
                            "recovered_amount": max(
                                line["opening_deficit"] - line["closing_deficit"],
                                ZERO,
                            ),
                            "closing_amount": line["closing_deficit"],
                            "remittance": remittance,
                        },
                    )
                mri_by_remittance[remittance.pk] = sum(
                    (line["mri_due"] for line in property_lines),
                    ZERO,
                )
                vat_by_remittance[remittance.pk] = vat_total

        mri_total = sum(mri_by_remittance.values(), ZERO)
        vat_total = sum(vat_by_remittance.values(), ZERO)
        letting_fee_taxable, letting_fee_vat = _move_in_letting_fee_vat(
            agency,
            period_start,
            period_end,
            tax_configuration,
        )
        vat_total += letting_fee_vat
        if mri_total:
            filing_lines = list(
                RemittancePropertyLine.objects.filter(
                    remittance__landlord__branch__agency=agency,
                    remittance__period_start=period_start,
                    remittance__status__in=(
                        LandlordRemittance.STATUS_AWAITING_APPROVAL,
                        LandlordRemittance.STATUS_APPROVED,
                        LandlordRemittance.STATUS_PAID,
                        LandlordRemittance.STATUS_NO_PAYOUT,
                    ),
                )
            )
            mri_by_mode = defaultdict(lambda: {"taxable": ZERO, "tax": ZERO})
            for line in filing_lines:
                mode = line.snapshot.get("mri_mode")
                if mode not in {"agency_withholds", "landlord_self_files"}:
                    mode = (
                        "agency_withholds"
                        if tax_configuration.mri_filing_mode == "withheld"
                        else "landlord_self_files"
                    )
                mri_by_mode[mode]["taxable"] += line.base_rent_collected
                mri_by_mode[mode]["tax"] += Decimal(
                    str(line.snapshot.get("mri_due", line.tax_amount))
                )
            due_period = next_month_start(period_start)
            for mode, totals in mri_by_mode.items():
                if totals["tax"] <= ZERO:
                    continue
                if mode == "agency_withholds":
                    remittance_day = min(
                        tax_configuration.monthly_remittance_day,
                        calendar.monthrange(due_period.year, due_period.month)[1],
                    )
                    due_date = _add_working_days(
                        due_period.replace(day=remittance_day),
                        tax_configuration.mri_agent_remittance_working_days,
                    )
                    tax_type = TaxFiling.TAX_MRI_WITHHELD
                else:
                    filing_day = min(
                        tax_configuration.mri_self_filing_day_of_month,
                        calendar.monthrange(due_period.year, due_period.month)[1],
                    )
                    due_date = due_period.replace(day=filing_day)
                    tax_type = TaxFiling.TAX_MRI_SELF_FILED
                TaxFiling.objects.get_or_create(
                    agency=agency,
                    tax_type=tax_type,
                    period_start=period_start,
                    period_end=period_end,
                    defaults={
                        "due_date": due_date,
                        "taxable_amount": _money(totals["taxable"]),
                        "tax_amount": _money(totals["tax"]),
                        "status": TaxFiling.STATUS_READY,
                    },
                )
        if tax_configuration.vat_registered and vat_total:
            due_period = next_month_start(period_start)
            vat_day = min(tax_configuration.vat_deadline_day, calendar.monthrange(due_period.year, due_period.month)[1])
            commission_taxable = sum(
                (
                    line.commission_amount
                    for line in RemittancePropertyLine.objects.filter(
                        remittance_id__in=vat_by_remittance.keys(),
                    )
                ),
                ZERO,
            )
            TaxFiling.objects.get_or_create(
                agency=agency,
                tax_type=TaxFiling.TAX_VAT,
                period_start=period_start,
                period_end=period_end,
                defaults={
                    "due_date": due_period.replace(day=vat_day),
                    "taxable_amount": _money(commission_taxable + letting_fee_taxable),
                    "tax_amount": vat_total,
                    "status": TaxFiling.STATUS_READY,
                },
            )

        batch.status = RemittanceBatch.STATUS_COMPLETE
        batch.completed_at = timezone.now()
        batch.save(update_fields=["status", "completed_at"])
        return batch
    except ValidationError as exc:
        batch.status = RemittanceBatch.STATUS_FAILED
        batch.error = str(exc)[:4000]
        batch.completed_at = timezone.now()
        batch.save(update_fields=["status", "error", "completed_at"])
        raise
