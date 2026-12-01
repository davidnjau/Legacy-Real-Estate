import calendar
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum

from users.financial_ledger import ensure_default_chart_of_accounts, post_journal_entry
from users.models import (
    InvoiceLine,
    JournalEntry,
    MoveInPayment,
    MoveInPaymentAllocation,
    PaymentAllocation,
)


CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def first_month_rent_amount(monthly_amount, move_in_date):
    month_days = calendar.monthrange(move_in_date.year, move_in_date.month)[1]
    billable_days = month_days - move_in_date.day + 1
    return (
        Decimal(str(monthly_amount))
        / Decimal(month_days)
        * Decimal(billable_days)
    ).quantize(CENT)


def _decimal(value):
    try:
        amount = Decimal(str(value)).quantize(CENT)
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError("The move-in settlement contains an invalid charge amount.") from None
    if not amount.is_finite() or amount < ZERO:
        raise ValidationError("Move-in charge amounts cannot be negative.")
    return amount


def _move_in_charge_targets(settlement):
    targets = []

    def add(category, description, amount):
        amount = _decimal(amount)
        if amount > ZERO:
            targets.append((category, description.strip() or "Move-in charge", amount))

    add(InvoiceLine.CATEGORY_SECURITY_DEPOSIT, "Security deposit", settlement.deposit_amount)
    utility_deposit_total = ZERO
    for deposit in settlement.utility_deposits or []:
        if not isinstance(deposit, dict):
            raise ValidationError("The move-in settlement utility deposit details are invalid.")
        name = str(deposit.get("name") or "Utility deposit")
        amount = _decimal(deposit.get("amount", 0))
        utility_deposit_total += amount
        add(InvoiceLine.CATEGORY_UTILITY_DEPOSIT, name, amount)
    add(
        InvoiceLine.CATEGORY_UTILITY_DEPOSIT,
        "Water deposit",
        settlement.water_deposit_amount,
    )
    remaining_utility_deposit = max(
        _decimal(settlement.utility_deposit_amount) - utility_deposit_total,
        ZERO,
    )
    if remaining_utility_deposit:
        add(
            InvoiceLine.CATEGORY_UTILITY_DEPOSIT,
            "Utility deposit",
            remaining_utility_deposit,
        )

    add(InvoiceLine.CATEGORY_FIXED_UTILITY, "Garbage", settlement.garbage_amount)
    for utility in settlement.utility_charges or []:
        if not isinstance(utility, dict):
            raise ValidationError("The move-in settlement fixed utility details are invalid.")
        add(
            InvoiceLine.CATEGORY_FIXED_UTILITY,
            str(utility.get("name") or "Fixed utility"),
            utility.get("amount", 0),
        )

    fixed_and_deposits = sum((item[2] for item in targets), ZERO)
    prorated_rent = first_month_rent_amount(
        settlement.rent_amount,
        settlement.expected_move_in_date,
    )
    full_rent = _decimal(settlement.rent_amount)
    required = _decimal(settlement.total_required)
    fee = _decimal(settlement.move_in_letting_fee)
    if fixed_and_deposits + prorated_rent + fee > required and fixed_and_deposits + full_rent + fee == required:
        rent_amount = full_rent
    else:
        rent_amount = prorated_rent
    add(InvoiceLine.CATEGORY_BASE_RENT, "First month rent", rent_amount)
    add(InvoiceLine.CATEGORY_LETTING_FEE, "Letting fee", fee)

    known_total = sum((item[2] for item in targets), ZERO)
    if known_total > required:
        raise ValidationError("The move-in charge breakdown exceeds the settlement total.")
    if known_total < required:
        add(InvoiceLine.CATEGORY_OTHER, "Other move-in charge", required - known_total)
    if sum((item[2] for item in targets), ZERO) != required:
        raise ValidationError("The move-in charge breakdown does not match the settlement total.")
    return targets


@transaction.atomic
def allocate_move_in_payment(payment):
    payment = (
        MoveInPayment.objects.select_for_update()
        .select_related("settlement")
        .get(pk=payment.pk)
    )
    if payment.status != MoveInPayment.STATUS_SUCCESS:
        raise ValidationError("Only successful move-in payments can be allocated.")
    existing = list(payment.charge_allocations.all())
    if existing:
        if sum((row.amount for row in existing), ZERO) != payment.amount:
            raise ValidationError("The recorded move-in payment allocations do not match its amount.")
        return existing

    settlement = payment.settlement
    for prior_payment in (
        MoveInPayment.objects.select_for_update()
        .filter(
            settlement=settlement,
            status=MoveInPayment.STATUS_SUCCESS,
            pk__lt=payment.pk,
        )
        .order_by("pk")
    ):
        if not prior_payment.charge_allocations.exists():
            allocate_move_in_payment(prior_payment)

    prior_totals = defaultdict(lambda: ZERO)
    prior_allocations = MoveInPaymentAllocation.objects.filter(
        payment__settlement=settlement,
        payment__status=MoveInPayment.STATUS_SUCCESS,
    ).exclude(payment=payment)
    for row in prior_allocations.values("charge_category", "description").annotate(
        amount=Sum("amount")
    ):
        prior_totals[(row["charge_category"], row["description"])] = row["amount"]

    remaining_payment = _decimal(payment.amount)
    created = []
    for category, description, target_amount in _move_in_charge_targets(settlement):
        key = (category, description)
        amount_due = max(target_amount - prior_totals[key], ZERO)
        allocated = min(amount_due, remaining_payment)
        if allocated:
            created.append(
                MoveInPaymentAllocation(
                    payment=payment,
                    charge_category=category,
                    description=description,
                    amount=allocated,
                )
            )
            remaining_payment -= allocated
        if remaining_payment == ZERO:
            break
    if remaining_payment > ZERO:
        raise ValidationError("The move-in payment exceeds the remaining settlement charges.")
    return MoveInPaymentAllocation.objects.bulk_create(created)


@transaction.atomic
def post_move_in_payment(payment):
    payment = (
        MoveInPayment.objects.select_for_update()
        .select_related("settlement__unit__property__branch__agency")
        .get(pk=payment.pk)
    )
    if payment.status != MoveInPayment.STATUS_SUCCESS:
        raise ValidationError("Only successful move-in payments can be posted.")
    reference = f"MOVEIN-PAYMENT-{payment.pk}"
    existing = JournalEntry.objects.filter(
        agency=payment.settlement.unit.property.branch.agency,
        reference=reference,
    ).first()
    if existing is not None:
        return existing
    allocations = allocate_move_in_payment(payment)
    if not allocations or sum((row.amount for row in allocations), ZERO) != payment.amount:
        raise ValidationError("The move-in payment allocation is incomplete.")

    agency = payment.settlement.unit.property.branch.agency
    accounts = ensure_default_chart_of_accounts(agency)
    settlement = payment.settlement
    credit_codes = {
        InvoiceLine.CATEGORY_SECURITY_DEPOSIT: "2100",
        InvoiceLine.CATEGORY_UTILITY_DEPOSIT: "2110",
        InvoiceLine.CATEGORY_LETTING_FEE: "2120",
        InvoiceLine.CATEGORY_BASE_RENT: "2000",
        InvoiceLine.CATEGORY_FIXED_UTILITY: "2000",
        InvoiceLine.CATEGORY_METERED_WATER: "2000",
        InvoiceLine.CATEGORY_LATE_PENALTY: "2000",
        InvoiceLine.CATEGORY_OTHER: "2130",
    }
    grouped = defaultdict(lambda: ZERO)
    for allocation in allocations:
        grouped[(credit_codes[allocation.charge_category], allocation.charge_category)] += allocation.amount
    cash_codes = {"2100": "1050", "2110": "1050", "2120": "1100"}
    cash_by_account = defaultdict(lambda: ZERO)
    for (account_code, _), amount in grouped.items():
        cash_by_account[cash_codes.get(account_code, "1000")] += amount
    tenancy = (
        settlement.tenant.tenancies.filter(unit=settlement.unit).first()
        if settlement.tenant_id
        else None
    )
    lines = [
        {
            "account": accounts[account_code],
            "debit": amount,
            "credit": ZERO,
            "property": settlement.unit.property,
            "landlord": settlement.unit.property.landlord,
            "tenancy": tenancy,
            "memo": f"Move-in receipt {payment.pk}",
        }
        for account_code, amount in sorted(cash_by_account.items())
        if amount > ZERO
    ]
    for (account_code, category), amount in grouped.items():
        lines.append(
            {
                "account": accounts[account_code],
                "debit": ZERO,
                "credit": amount,
                "property": settlement.unit.property,
                "landlord": settlement.unit.property.landlord,
                "tenancy": tenancy,
                "charge_category": category,
                "memo": f"Move-in {category.replace('_', ' ')}",
            }
        )
    effective_at = payment.processed_at or payment.created_at
    if effective_at is None:
        raise ValidationError("The move-in payment has no effective timestamp.")
    return post_journal_entry(
        agency=agency,
        reference=reference,
        event_type="move_in_payment",
        description=f"Move-in payment {payment.pk} for {settlement.tenant_name}",
        effective_at=effective_at,
        lines=lines,
        created_by=payment.recorded_by,
        origin_type="move_in_payment",
        origin_id=payment.pk,
    )


@transaction.atomic
def allocate_move_in_invoice_payment(*, move_in_payment, payment, invoice):
    allocations = allocate_move_in_payment(move_in_payment)
    if sum((row.amount for row in allocations), ZERO) != invoice.total:
        raise ValidationError("Move-in payment allocations do not match the move-in invoice.")

    grouped = defaultdict(lambda: ZERO)
    for allocation in allocations:
        grouped[allocation.charge_category] += allocation.amount
    invoice_lines = list(invoice.lines.select_for_update().order_by("id"))
    for category, amount_due in grouped.items():
        matching_lines = [
            line for line in invoice_lines if line.charge_category == category
        ]
        if not matching_lines:
            raise ValidationError(
                f"The move-in invoice is missing a {category.replace('_', ' ')} line."
            )
        for line in matching_lines:
            allocated_to_line = (
                PaymentAllocation.objects.filter(invoice_line=line)
                .aggregate(amount=Sum("amount"))["amount"]
                or ZERO
            )
            available = max(line.amount - allocated_to_line, ZERO)
            amount = min(amount_due, available)
            if amount:
                PaymentAllocation.objects.create(
                    payment=payment,
                    invoice=invoice,
                    invoice_line=line,
                    amount=amount,
                )
                amount_due -= amount
            if amount_due == ZERO:
                break
        if amount_due:
            raise ValidationError(
                f"The move-in invoice does not have enough {category.replace('_', ' ')} charges."
            )
