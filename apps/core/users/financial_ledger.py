from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from users.models import (
    AccountingPeriodLock,
    BankReconciliation,
    ChartOfAccount,
    InterPotTransfer,
    JournalEntry,
    JournalLine,
    LedgerPot,
    SubLedgerType,
)

CENT = Decimal("0.01")
SUB_LEDGER_BY_EVENT = {
    "tenant_payment": SubLedgerType.MONTHLY,
    "move_in_payment": SubLedgerType.MOVE_IN,
    "move_out_approval": SubLedgerType.MOVE_OUT,
    "move_out_payout": SubLedgerType.MOVE_OUT,
    "landlord_remittance": SubLedgerType.MONTHLY,
    "property_expense": SubLedgerType.MONTHLY,
    "commission": SubLedgerType.MONTHLY,
    "tax_withholding": SubLedgerType.MONTHLY,
    "tax_filing": SubLedgerType.MONTHLY,
}


def _money(value, field_name):
    try:
        amount = Decimal(str(value)).quantize(CENT)
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({field_name: "Enter a valid monetary amount."}) from None
    if not amount.is_finite() or amount <= 0:
        raise ValidationError({field_name: "The amount must be greater than zero."})
    return amount


def assert_period_open(agency, effective_at):
    effective_date = timezone.localtime(effective_at).date() if timezone.is_aware(effective_at) else effective_at.date()
    locked = AccountingPeriodLock.objects.filter(
        agency=agency,
        period_start__lte=effective_date,
        period_end__gte=effective_date,
        is_locked=True,
    ).exists()
    if locked:
        raise ValidationError("This accounting period is locked. Post an authorized reversal in an open period.")


@transaction.atomic
def post_journal_entry(
    *,
    agency,
    reference,
    event_type,
    description,
    effective_at,
    lines,
    created_by=None,
    origin_type="",
    origin_id="",
    reversal_of=None,
):
    if not isinstance(reference, str) or not reference.strip():
        raise ValidationError({"reference": "A unique journal reference is required."})
    if not isinstance(description, str) or not description.strip():
        raise ValidationError({"description": "A journal description is required."})
    if not lines or len(lines) < 2:
        raise ValidationError({"lines": "A balanced journal entry requires at least two lines."})
    assert_period_open(agency, effective_at)

    normalized_lines = []
    debit_total = Decimal("0.00")
    credit_total = Decimal("0.00")
    for index, line in enumerate(lines):
        if not isinstance(line, dict):
            raise ValidationError({"lines": f"Journal line {index + 1} must be an object."})
        account = line.get("account")
        if (
            not isinstance(account, ChartOfAccount)
            or account.agency_id != agency.id
            or not account.is_active
            or account.pot not in LedgerPot.values
        ):
            raise ValidationError({"lines": f"Journal line {index + 1} uses an unavailable account."})
        try:
            debit = Decimal(str(line.get("debit", 0))).quantize(CENT)
            credit = Decimal(str(line.get("credit", 0))).quantize(CENT)
        except (InvalidOperation, TypeError, ValueError):
            raise ValidationError({"lines": f"Journal line {index + 1} has an invalid amount."}) from None
        if (
            not debit.is_finite()
            or not credit.is_finite()
            or debit < 0
            or credit < 0
            or ((debit > 0) == (credit > 0))
        ):
            raise ValidationError(
                {"lines": f"Journal line {index + 1} must have exactly one positive debit or credit."}
            )
        for field in ("property", "landlord", "tenancy"):
            related = line.get(field)
            if related is not None and _agency_for_related_object(field, related) != agency.id:
                raise ValidationError({"lines": f"Journal line {index + 1} has a cross-agency {field}."})
        sub_ledger_type = line.get(
            "sub_ledger_type",
            SUB_LEDGER_BY_EVENT.get(event_type, ""),
        )
        if sub_ledger_type not in {"", *SubLedgerType.values}:
            raise ValidationError({"lines": f"Journal line {index + 1} has an invalid sub-ledger type."})
        debit_total += debit
        credit_total += credit
        normalized_lines.append(
            {
                "account": account,
                "debit": debit,
                "credit": credit,
                "sub_ledger_type": sub_ledger_type,
                "property": line.get("property"),
                "landlord": line.get("landlord"),
                "tenancy": line.get("tenancy"),
                "charge_category": line.get("charge_category", ""),
                "memo": line.get("memo", ""),
            }
        )
    if debit_total != credit_total:
        raise ValidationError({"lines": "Journal debits and credits must balance exactly."})

    entry = JournalEntry.objects.create(
        agency=agency,
        reference=reference.strip(),
        event_type=event_type,
        description=description.strip(),
        effective_at=effective_at,
        origin_type=origin_type,
        origin_id=str(origin_id),
        created_by=created_by,
        reversal_of=reversal_of,
    )
    JournalLine.objects.bulk_create(
        [JournalLine(entry=entry, **line) for line in normalized_lines]
    )
    entry.posted_at = timezone.now()
    entry.save(update_fields=["posted_at"])
    return entry


def _agency_for_related_object(field, obj):
    if field == "property":
        return obj.branch.agency_id
    if field == "landlord":
        return obj.branch.agency_id
    if field == "tenancy":
        return obj.unit.property.branch.agency_id
    raise ValidationError("Unsupported journal dimension.")


@transaction.atomic
def ensure_default_chart_of_accounts(agency):
    defaults = (
        ("1000", "Landlord trust cash clearing", "asset", LedgerPot.LANDLORD_TRUST),
        ("1050", "Deposit trust cash clearing", "asset", LedgerPot.DEPOSIT_TRUST),
        ("1100", "Agency income cash clearing", "asset", LedgerPot.AGENCY_INCOME),
        ("1200", "Agency tax cash clearing", "asset", LedgerPot.AGENCY_INCOME),
        ("2000", "Landlord collections payable", "liability", LedgerPot.LANDLORD_TRUST),
        ("2100", "Tenant security deposits", "liability", LedgerPot.DEPOSIT_TRUST),
        ("2110", "Tenant utility deposits", "liability", LedgerPot.DEPOSIT_TRUST),
        ("2120", "Agency fee income", "revenue", LedgerPot.AGENCY_INCOME),
        ("2130", "Unallocated tenant receipts", "liability", LedgerPot.LANDLORD_TRUST),
        ("2200", "Tenant exit receivable", "asset", LedgerPot.LANDLORD_TRUST),
        ("2210", "Tenant move-out refunds payable", "liability", LedgerPot.DEPOSIT_TRUST),
        ("2300", "Agency tax payable", "liability", LedgerPot.AGENCY_INCOME),
        ("2310", "Landlord MRI withholding payable", "liability", LedgerPot.LANDLORD_TRUST),
        ("2320", "Agency output VAT payable", "liability", LedgerPot.AGENCY_INCOME),
        ("3000", "Property operating expenses", "expense", LedgerPot.LANDLORD_TRUST),
    )
    accounts = {}
    for code, name, account_type, pot in defaults:
        account, _ = ChartOfAccount.objects.get_or_create(
            agency=agency,
            code=code,
            defaults={
                "name": name,
                "account_type": account_type,
                "pot": pot,
            },
        )
        accounts[code] = account
    return accounts


@transaction.atomic
def reverse_journal_entry(*, entry, reference, effective_at, reason, created_by):
    entry = JournalEntry.objects.select_for_update().prefetch_related("lines__account").get(pk=entry.pk)
    if entry.posted_at is None:
        raise ValidationError("Only a posted journal entry can be reversed.")
    if hasattr(entry, "reversal"):
        raise ValidationError("This journal entry has already been reversed.")
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"reason": "A reason is required to reverse a journal entry."})
    reversal = post_journal_entry(
        agency=entry.agency,
        reference=reference,
        event_type="reversal",
        description=f"Reversal of {entry.reference}: {reason}"[:255],
        effective_at=effective_at,
        created_by=created_by,
        origin_type="journal_entry",
        origin_id=entry.pk,
        reversal_of=entry,
        lines=[
            {
                "account": line.account,
                "debit": line.credit,
                "credit": line.debit,
                "property": line.property,
                "landlord": line.landlord,
                "tenancy": line.tenancy,
                "charge_category": line.charge_category,
                "sub_ledger_type": line.sub_ledger_type,
                "memo": f"Reversal: {line.memo}"[:255],
            }
            for line in entry.lines.all()
        ],
    )
    return reversal


@transaction.atomic
def record_pot_transfer(
    *,
    from_account,
    to_account,
    amount,
    reference,
    transferred_at,
    transferred_by,
):
    amount = _money(amount, "amount")
    if from_account.agency_id != to_account.agency_id:
        raise ValidationError("Pot transfers must stay within the same agency.")
    if not from_account.is_active or not to_account.is_active:
        raise ValidationError("Both transfer accounts must be active.")
    if from_account.pk == to_account.pk or from_account.pot == to_account.pot:
        raise ValidationError("A transfer must move money between distinct pots.")
    agency = from_account.agency
    existing = InterPotTransfer.objects.select_for_update().filter(
        agency=agency,
        reference=reference,
    ).first()
    if existing:
        if (
            existing.from_account_id == from_account.pk
            and existing.to_account_id == to_account.pk
            and existing.amount == amount
        ):
            return existing
        raise ValidationError("This transfer reference has already been used for different details.")
    entry = post_journal_entry(
        agency=agency,
        reference=f"TRANSFER-{reference}",
        event_type="pot_transfer",
        description=f"Transfer from {from_account.name} to {to_account.name}",
        effective_at=transferred_at,
        created_by=transferred_by,
        origin_type="inter_pot_transfer",
        origin_id=reference,
        lines=[
            {"account": to_account, "debit": amount, "credit": 0, "memo": "Funds received"},
            {"account": from_account, "debit": 0, "credit": amount, "memo": "Funds transferred"},
        ],
    )
    return InterPotTransfer.objects.create(
        agency=agency,
        reference=reference,
        from_account=from_account,
        to_account=to_account,
        amount=amount,
        journal_entry=entry,
        transferred_at=transferred_at,
        transferred_by=transferred_by,
    )


@transaction.atomic
def finalize_bank_reconciliation(*, reconciliation, reconciled_by):
    reconciliation = BankReconciliation.objects.select_for_update().get(pk=reconciliation.pk)
    if not reconciliation.account.is_bank_account:
        raise ValidationError("Only bank accounts can be reconciled.")
    if reconciliation.period_end < reconciliation.period_start:
        raise ValidationError("The reconciliation period is invalid.")
    if reconciliation.variance != 0:
        raise ValidationError({"statement_closing_balance": "The bank and ledger closing balances must match."})
    reconciliation.status = BankReconciliation.STATUS_RECONCILED
    reconciliation.reconciled_by = reconciled_by
    reconciliation.reconciled_at = timezone.now()
    reconciliation.save(update_fields=["status", "reconciled_by", "reconciled_at"])
    return reconciliation


@transaction.atomic
def lock_accounting_period(*, agency, period_start, period_end, locked_at=None):
    if period_end < period_start:
        raise ValidationError("The accounting period end cannot precede its start.")
    bank_accounts = ChartOfAccount.objects.filter(
        agency=agency,
        is_active=True,
        is_bank_account=True,
    )
    if not bank_accounts.exists():
        raise ValidationError("Cannot close this period until the agency's bank accounts are configured.")
    unreconciled = []
    for account in bank_accounts:
        reconciliation = BankReconciliation.objects.filter(
            account=account,
            period_start=period_start,
            period_end=period_end,
            status=BankReconciliation.STATUS_RECONCILED,
        ).first()
        if reconciliation is None or reconciliation.variance != 0:
            unreconciled.append(account.name)
    if unreconciled:
        raise ValidationError(
            "Cannot close this period; reconcile every bank account first: "
            + ", ".join(unreconciled)
        )
    lock, _ = AccountingPeriodLock.objects.update_or_create(
        agency=agency,
        period_start=period_start,
        defaults={
            "period_end": period_end,
            "locked_at": locked_at or timezone.now(),
            "is_locked": True,
            "unlocked_at": None,
            "unlocked_by": None,
            "unlock_reason": "",
        },
    )
    return lock


@transaction.atomic
def unlock_accounting_period(*, period_lock, unlocked_by, reason):
    period_lock = AccountingPeriodLock.objects.select_for_update().get(pk=period_lock.pk)
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"reason": "A reason is required to reopen a locked period."})
    if not period_lock.is_locked:
        raise ValidationError("This accounting period is already open.")
    period_lock.is_locked = False
    period_lock.unlocked_at = timezone.now()
    period_lock.unlocked_by = unlocked_by
    period_lock.unlock_reason = reason
    period_lock.save(update_fields=["is_locked", "unlocked_at", "unlocked_by", "unlock_reason"])
    return period_lock
