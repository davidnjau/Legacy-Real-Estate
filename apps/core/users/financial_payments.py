from collections import defaultdict
from datetime import datetime, time
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from users.financial_categories import charge_category_for
from users.financial_ledger import ensure_default_chart_of_accounts, post_journal_entry
from users.models import (
    InvoiceLine,
    JournalEntry,
    JournalLine,
    MoveInPayment,
    Payment,
    PaymentAllocation,
)


ZERO = Decimal("0.00")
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
ACCOUNT_BY_CATEGORY = {
    InvoiceLine.CATEGORY_SECURITY_DEPOSIT: "2100",
    InvoiceLine.CATEGORY_UTILITY_DEPOSIT: "2110",
    InvoiceLine.CATEGORY_LETTING_FEE: "2120",
}
CASH_ACCOUNT_BY_CREDIT_ACCOUNT = {
    "2100": "1050",
    "2110": "1050",
    "2120": "1100",
}


def _line_category(line):
    return line.charge_category or charge_category_for(
        line.charge_type,
        line.description,
        line.metadata,
    )


def _line_order(line):
    category = _line_category(line)
    return (
        CATEGORY_PRIORITY.index(category)
        if category in CATEGORY_PRIORITY
        else len(CATEGORY_PRIORITY),
        line.pk,
    )


def _receipt_effective_at(payment):
    if (
        payment.source == Payment.SOURCE_CHEQUE
        and payment.instrument_status == Payment.INSTRUMENT_CLEARED
        and payment.clearing_date
    ):
        return timezone.make_aware(
            datetime.combine(payment.clearing_date, time.min),
            timezone.get_current_timezone(),
        )
    return payment.received_at


def _payment_allocation_targets(payment, agency_id):
    target_allocations = list(
        PaymentAllocation.objects.filter(payment_id=payment.pk)
        .select_related(
            "invoice__tenancy__tenant",
            "invoice__tenancy__unit__property__landlord",
            "invoice_line",
        )
        .order_by("created_at", "pk")
    )
    invoice_ids = {allocation.invoice_id for allocation in target_allocations}

    all_allocations = list(
        PaymentAllocation.objects.filter(invoice_id__in=invoice_ids)
        .select_related(
            "payment",
            "invoice__tenancy__unit__property__landlord",
            "invoice_line",
        )
        .prefetch_related("invoice__lines")
        .order_by("created_at", "pk")
    )
    invoice_objects = {
        allocation.invoice_id: allocation.invoice
        for allocation in all_allocations
    }
    if any(
        allocation.invoice.tenancy.unit.property.branch.agency_id != agency_id
        for allocation in target_allocations
    ):
        raise ValidationError("A tenant payment cannot be allocated across agencies.")

    lines_by_invoice = defaultdict(list)
    for invoice in invoice_objects.values():
        lines_by_invoice[invoice.pk] = list(invoice.lines.all())
    balances = {
        line.pk: line.amount
        for lines in lines_by_invoice.values()
        for line in lines
    }
    desired = defaultdict(lambda: ZERO)
    dimensions = {}
    for allocation in all_allocations:
        invoice = invoice_objects[allocation.invoice_id]
        property_obj = invoice.tenancy.unit.property
        if allocation.invoice_line_id:
            line = allocation.invoice_line
            if line.invoice_id != invoice.pk:
                raise ValidationError("A payment allocation references a line from another invoice.")
            category = _line_category(line)
            applied = min(max(balances.get(line.pk, ZERO), ZERO), allocation.amount)
            balances[line.pk] = max(balances.get(line.pk, ZERO) - applied, ZERO)
            remaining = allocation.amount - applied
            chunks = [(category, applied)] if applied else []
            if remaining:
                chunks.append((InvoiceLine.CATEGORY_OTHER, remaining))
        else:
            remaining = allocation.amount
            chunks = []
            for line in sorted(lines_by_invoice[allocation.invoice_id], key=_line_order):
                if remaining <= ZERO:
                    break
                available = max(balances[line.pk], ZERO)
                applied = min(available, remaining)
                if applied:
                    category = _line_category(line)
                    chunks.append((category, applied))
                    balances[line.pk] -= applied
                    remaining -= applied
            if remaining:
                chunks.append((InvoiceLine.CATEGORY_OTHER, remaining))

        if allocation.payment_id != payment.pk:
            continue
        for category, amount in chunks:
            account_code = ACCOUNT_BY_CATEGORY.get(category, "2000")
            key = (
                account_code,
                category,
                property_obj.pk,
                property_obj.landlord_id,
                invoice.tenancy_id,
            )
            desired[key] += amount
            dimensions[key] = (property_obj, property_obj.landlord, invoice.tenancy)
    return desired, dimensions


@transaction.atomic
def post_tenant_payment_accounting(payment):
    payment = (
        Payment.objects.select_for_update(of=("self",))
        .select_related("tenant__branch__agency")
        .get(pk=payment.pk)
    )
    if payment.instrument_status in {
        Payment.INSTRUMENT_PENDING,
        Payment.INSTRUMENT_BOUNCED,
    }:
        return None
    if MoveInPayment.objects.filter(
        transaction_reference=payment.reference,
        amount=payment.amount,
        settlement__tenant_id=payment.tenant_id,
        status=MoveInPayment.STATUS_SUCCESS,
    ).exists():
        return None

    allocations = list(
        PaymentAllocation.objects.filter(payment=payment)
        .select_related("invoice__tenancy__unit__property__branch")
    )
    allocation_agencies = {
        allocation.invoice.tenancy.unit.property.branch.agency_id
        for allocation in allocations
    }
    if len(allocation_agencies) > 1:
        raise ValidationError("A tenant payment cannot be allocated across agencies.")
    if payment.tenant_id:
        agency = payment.tenant.branch.agency
        if allocation_agencies and allocation_agencies != {agency.pk}:
            raise ValidationError("The payment tenant and invoice allocations belong to different agencies.")
    elif allocation_agencies:
        agency_id = next(iter(allocation_agencies))
        agency = allocations[0].invoice.tenancy.unit.property.branch.agency
        if agency.pk != agency_id:
            raise ValidationError("The payment allocations belong to inconsistent agencies.")
    else:
        return None

    accounts = ensure_default_chart_of_accounts(agency)
    receipt_reference = f"TENANT-PAYMENT-{payment.pk}-RECEIPT"
    receipt = JournalEntry.objects.filter(
        agency=agency,
        reference=receipt_reference,
    ).first()
    if receipt is None:
        receipt = post_journal_entry(
            agency=agency,
            reference=receipt_reference,
            event_type="tenant_payment",
            description=f"Tenant payment receipt {payment.reference}",
            effective_at=_receipt_effective_at(payment),
            created_by=payment.collected_by,
            origin_type="tenant_payment",
            origin_id=payment.pk,
            lines=[
                {
                    "account": accounts["1000"],
                    "debit": payment.amount,
                    "credit": ZERO,
                    "memo": payment.reference,
                },
                {
                    "account": accounts["2130"],
                    "debit": ZERO,
                    "credit": payment.amount,
                    "memo": "Unallocated tenant receipt",
                },
            ],
        )

    desired, dimensions = _payment_allocation_targets(payment, agency.pk)
    already_reclassified = defaultdict(lambda: ZERO)
    for row in JournalLine.objects.filter(
        entry__agency=agency,
        entry__origin_type="tenant_payment_allocation",
        entry__origin_id=str(payment.pk),
        credit__gt=ZERO,
    ).values(
        "account__code",
        "charge_category",
        "property_id",
        "landlord_id",
        "tenancy_id",
    ).annotate(total=Sum("credit")):
        key = (
            row["account__code"],
            row["charge_category"],
            row["property_id"],
            row["landlord_id"],
            row["tenancy_id"],
        )
        already_reclassified[key] += row["total"] or ZERO

    pending = {
        key: amount - already_reclassified[key]
        for key, amount in desired.items()
        if amount > already_reclassified[key]
    }
    pending_total = sum(pending.values(), ZERO)
    if pending_total <= ZERO:
        return receipt

    suspense_totals = JournalLine.objects.filter(
        entry__agency=agency,
        entry__origin_type__in=("tenant_payment", "tenant_payment_allocation"),
        entry__origin_id=str(payment.pk),
        account=accounts["2130"],
    ).aggregate(debits=Sum("debit"), credits=Sum("credit"))
    suspense_balance = (suspense_totals["credits"] or ZERO) - (
        suspense_totals["debits"] or ZERO
    )
    if suspense_balance < pending_total:
        raise ValidationError("Tenant payment allocations exceed the receipt balance in suspense.")

    next_sequence = (
        JournalEntry.objects.filter(
            agency=agency,
            origin_type="tenant_payment_allocation",
            origin_id=str(payment.pk),
        ).count()
        + 1
    )
    journal_lines = [
        {
            "account": accounts["2130"],
            "debit": pending_total,
            "credit": ZERO,
            "memo": "Reclassify allocated tenant receipt",
        }
    ]
    for (
        account_code,
        category,
        property_id,
        landlord_id,
        tenancy_id,
    ), amount in pending.items():
        property_obj, landlord, tenancy = dimensions[
            (account_code, category, property_id, landlord_id, tenancy_id)
        ]
        journal_lines.append(
            {
                "account": accounts[account_code],
                "debit": ZERO,
                "credit": amount,
                "property": property_obj,
                "landlord": landlord,
                "tenancy": tenancy,
                "charge_category": category,
                "memo": f"Tenant payment allocated to {category.replace('_', ' ')}",
            }
        )
        cash_account_code = CASH_ACCOUNT_BY_CREDIT_ACCOUNT.get(account_code, "1000")
        if cash_account_code != "1000":
            journal_lines.extend(
                [
                    {
                        "account": accounts[cash_account_code],
                        "debit": amount,
                        "credit": ZERO,
                        "property": property_obj,
                        "landlord": landlord,
                        "tenancy": tenancy,
                        "memo": f"Receipt allocated to {category.replace('_', ' ')}",
                    },
                    {
                        "account": accounts["1000"],
                        "debit": ZERO,
                        "credit": amount,
                        "property": property_obj,
                        "landlord": landlord,
                        "tenancy": tenancy,
                        "memo": f"Transfer from landlord trust for {category.replace('_', ' ')}",
                    },
                ]
            )
    return post_journal_entry(
        agency=agency,
        reference=f"TENANT-PAYMENT-{payment.pk}-ALLOCATION-{next_sequence}",
        event_type="tenant_payment",
        description=f"Allocation of tenant payment {payment.reference}",
        effective_at=timezone.now(),
        created_by=payment.collected_by,
        origin_type="tenant_payment_allocation",
        origin_id=payment.pk,
        lines=journal_lines,
    )
