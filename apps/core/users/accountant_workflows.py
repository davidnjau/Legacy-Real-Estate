import csv
import json
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from users.accountant_tax_exports import _agency_for_request
from users.arrears import invoice_arrears
from users.audit import record_audit_event
from users.financial_ledger import ensure_default_chart_of_accounts, post_journal_entry, record_pot_transfer
from users.models import (
    Branch,
    CashClose,
    ChartOfAccount,
    DepositAccount,
    DepositEntry,
    DepositRefundPayable,
    Invoice,
    JournalEntry,
    JournalLine,
    LedgerPot,
    MoveInPayment,
    MoveInPaymentAllocation,
    MoveInSettlement,
    Payment,
    Property,
    TenantExitReceivable,
)
from users.tenant_access import deactivate_tenant_portal_if_settled

CENT = Decimal("0.01")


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


def _body(request):
    try:
        value = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _money(value, field, *, positive=False):
    try:
        amount = Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field} must be a valid amount.") from None
    if not amount.is_finite() or amount < 0 or (positive and amount == 0):
        raise ValueError(f"{field} must be {'greater than zero' if positive else 'zero or greater'}.")
    return amount


def _date(value, field):
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO date.")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{field} must be an ISO date.") from None


def _staff_name(user):
    profile = getattr(user, "profile", None)
    return (profile.name if profile and profile.name else user.get_full_name()) or user.get_username()


def _agency_for(request, agency_id=None):
    return _agency_for_request(request, agency_id=agency_id)


def _cash_receipt_totals(agency, close_date):
    payments = Payment.objects.filter(
        tenant__branch__agency=agency,
        received_at__date=close_date,
    )
    cash = payments.filter(source=Payment.SOURCE_CASH).exclude(
        instrument_status__in=(Payment.INSTRUMENT_PENDING, Payment.INSTRUMENT_BOUNCED)
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    cheques = payments.filter(source=Payment.SOURCE_CHEQUE).exclude(
        instrument_status=Payment.INSTRUMENT_BOUNCED
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    return cash, cheques


@require_http_methods(["GET"])
def accountant_treasury(request):
    agency, error = _agency_for(request, request.GET.get("agency_id"))
    if error:
        return error
    try:
        close_date = _date(request.GET.get("date", timezone.localdate().isoformat()), "date")
    except ValueError as exc:
        return _problem(400, "Invalid date", str(exc), "invalid-cash-close-date")
    expected_cash, expected_cheques = _cash_receipt_totals(agency, close_date)
    close = CashClose.objects.filter(agency=agency, close_date=close_date).select_related(
        "prepared_by__profile"
    ).first()
    accounts = ChartOfAccount.objects.filter(
        agency=agency,
        is_active=True,
        account_type=ChartOfAccount.TYPE_ASSET,
    ).order_by("code")
    transfers = agency.pot_transfers.select_related(
        "from_account", "to_account"
    ).order_by("-transferred_at", "-pk")[:50]
    payables = DepositRefundPayable.objects.filter(
        settlement__tenancy__unit__property__branch__agency=agency,
        status="open",
    ).select_related(
        "tenant__portal_user__profile",
        "settlement__tenancy__unit__property",
    ).order_by("created_at", "pk")
    shortfalls = TenantExitReceivable.objects.filter(
        settlement__tenancy__unit__property__branch__agency=agency,
    ).select_related(
        "tenant__portal_user__profile",
        "settlement__tenancy__unit__property",
    ).order_by("created_at", "pk")
    return JsonResponse(
        {
            "agency": {"id": agency.pk, "name": agency.name},
            "accounts": [
                {
                    "id": account.pk,
                    "code": account.code,
                    "name": account.name,
                    "pot": account.pot,
                    "is_bank_account": account.is_bank_account,
                }
                for account in accounts
            ],
            "transfers": [
                {
                    "id": transfer.pk,
                    "reference": transfer.reference,
                    "from_account": f"{transfer.from_account.code} · {transfer.from_account.name}",
                    "to_account": f"{transfer.to_account.code} · {transfer.to_account.name}",
                    "amount": str(transfer.amount),
                    "transferred_at": transfer.transferred_at.isoformat(),
                }
                for transfer in transfers
            ],
            "cash_close": {
                "date": close_date.isoformat(),
                "expected_cash": str(close.expected_cash if close else expected_cash),
                "expected_cheques": str(close.expected_cheques if close else expected_cheques),
                "counted_cash": str(close.counted_cash) if close else None,
                "counted_cheques": str(close.counted_cheques) if close else None,
                "banked_cash": str(close.banked_cash) if close else None,
                "banked_cheques": str(close.banked_cheques) if close else None,
                "cash_variance": str(close.counted_cash - close.expected_cash) if close else None,
                "cheque_variance": str(close.counted_cheques - close.expected_cheques) if close else None,
                "bank_reference": close.bank_reference if close else "",
                "notes": close.notes if close else "",
                "prepared_by": _staff_name(close.prepared_by) if close else None,
                "closed_at": close.closed_at.isoformat() if close else None,
            },
            "deposit_refunds": [
                {
                    "id": payable.pk,
                    "settlement_id": payable.settlement_id,
                    "tenant": payable.tenant.name,
                    "property": payable.settlement.tenancy.unit.property.name,
                    "amount": str(payable.amount),
                    "move_out_date": payable.settlement.actual_move_out_date.isoformat(),
                    "settlement_status": payable.settlement.status,
                }
                for payable in payables
            ],
            "shortfalls": [
                {
                    "id": receivable.pk,
                    "settlement_id": receivable.settlement_id,
                    "tenant": receivable.tenant.name,
                    "property": receivable.settlement.tenancy.unit.property.name,
                    "amount": str(receivable.amount),
                    "amount_collected": str(receivable.amount_collected),
                    "balance": str(receivable.amount - receivable.amount_collected),
                    "move_out_date": receivable.settlement.actual_move_out_date.isoformat(),
                }
                for receivable in shortfalls
                if receivable.amount > receivable.amount_collected
            ],
        }
    )


@require_http_methods(["POST"])
def accountant_create_interpot_transfer(request):
    body = _body(request)
    if body is None:
        return _problem(400, "Invalid request", "A JSON object is required.", "invalid-request")
    agency, error = _agency_for(request, body.get("agency_id"))
    if error:
        return error
    try:
        amount = _money(body.get("amount"), "amount", positive=True)
        transfer_date = _date(body.get("transferred_at"), "transferred_at")
    except ValueError as exc:
        return _problem(400, "Invalid transfer", str(exc), "invalid-interpot-transfer")
    reference = body.get("reference")
    if not isinstance(reference, str) or not reference.strip() or len(reference.strip()) > 100:
        return _problem(400, "Invalid transfer", "A transfer reference of at most 100 characters is required.", "invalid-interpot-transfer")
    from_account = ChartOfAccount.objects.filter(
        pk=body.get("from_account_id"),
        agency=agency,
        is_active=True,
        account_type=ChartOfAccount.TYPE_ASSET,
    ).first()
    to_account = ChartOfAccount.objects.filter(
        pk=body.get("to_account_id"),
        agency=agency,
        is_active=True,
        account_type=ChartOfAccount.TYPE_ASSET,
    ).first()
    if from_account is None or to_account is None:
        return _problem(400, "Invalid transfer accounts", "Select active asset accounts from your agency.", "invalid-interpot-accounts")
    transferred_at = timezone.make_aware(
        datetime.combine(transfer_date, time.min),
        timezone.get_current_timezone(),
    )
    try:
        transfer = record_pot_transfer(
            from_account=from_account,
            to_account=to_account,
            amount=amount,
            reference=reference.strip(),
            transferred_at=transferred_at,
            transferred_by=request.user,
        )
    except ValidationError as exc:
        return _problem(400, "Transfer not posted", "; ".join(exc.messages), "invalid-interpot-transfer")
    except IntegrityError:
        return _problem(409, "Transfer reference already used", "This transfer reference is already recorded.", "interpot-reference-exists")
    record_audit_event(
        request,
        "accountant.interpot_transfer_posted",
        "InterPotTransfer",
        new_values={
            "transfer_id": transfer.pk,
            "reference": transfer.reference,
            "from_account_id": transfer.from_account_id,
            "to_account_id": transfer.to_account_id,
            "amount": str(transfer.amount),
        },
    )
    return JsonResponse(
        {"transfer": {"id": transfer.pk, "reference": transfer.reference, "amount": str(transfer.amount)}},
        status=201,
    )


@require_http_methods(["POST"])
def accountant_cash_close(request):
    body = _body(request)
    if body is None:
        return _problem(400, "Invalid request", "A JSON object is required.", "invalid-request")
    agency, error = _agency_for(request, body.get("agency_id"))
    if error:
        return error
    try:
        close_date = _date(body.get("date"), "date")
        counted_cash = _money(body.get("counted_cash"), "counted_cash")
        counted_cheques = _money(body.get("counted_cheques"), "counted_cheques")
        banked_cash = _money(body.get("banked_cash", 0), "banked_cash")
        banked_cheques = _money(body.get("banked_cheques", 0), "banked_cheques")
    except ValueError as exc:
        return _problem(400, "Invalid cash close", str(exc), "invalid-cash-close")
    if close_date > timezone.localdate():
        return _problem(400, "Invalid cash close", "A future date cannot be closed.", "invalid-cash-close")
    notes = body.get("notes", "")
    bank_reference = body.get("bank_reference", "")
    if not isinstance(notes, str) or not isinstance(bank_reference, str):
        return _problem(400, "Invalid cash close", "Notes and bank reference must be text.", "invalid-cash-close")
    expected_cash, expected_cheques = _cash_receipt_totals(agency, close_date)
    if CashClose.objects.filter(agency=agency, close_date=close_date).exists():
        return _problem(409, "Cash close already recorded", "This agency already has a close for that date.", "cash-close-exists")
    close = CashClose(
        agency=agency,
        close_date=close_date,
        expected_cash=expected_cash,
        expected_cheques=expected_cheques,
        counted_cash=counted_cash,
        counted_cheques=counted_cheques,
        banked_cash=banked_cash,
        banked_cheques=banked_cheques,
        bank_reference=bank_reference.strip(),
        notes=notes.strip(),
        prepared_by=request.user,
    )
    try:
        close.full_clean()
        with transaction.atomic():
            close.save()
            record_audit_event(
                request,
                "accountant.cash_close_recorded",
                "CashClose",
                new_values={
                    "cash_close_id": close.pk,
                    "close_date": close_date.isoformat(),
                    "expected_cash": str(expected_cash),
                    "counted_cash": str(counted_cash),
                    "expected_cheques": str(expected_cheques),
                    "counted_cheques": str(counted_cheques),
                    "banked_cash": str(banked_cash),
                    "banked_cheques": str(banked_cheques),
                },
            )
    except ValidationError as exc:
        return _problem(400, "Invalid cash close", "; ".join(exc.messages), "invalid-cash-close")
    except IntegrityError:
        return _problem(409, "Cash close already recorded", "This agency already has a close for that date.", "cash-close-exists")
    return JsonResponse(
        {
            "cash_close": {
                "id": close.pk,
                "date": close.close_date.isoformat(),
                "cash_variance": str(close.counted_cash - close.expected_cash),
                "cheque_variance": str(close.counted_cheques - close.expected_cheques),
            }
        },
        status=201,
    )


@require_http_methods(["POST"])
def accountant_collect_exit_shortfall(request, receivable_id):
    body = _body(request)
    if body is None:
        return _problem(400, "Invalid request", "A JSON object is required.", "invalid-request")
    agency, error = _agency_for(request, body.get("agency_id"))
    if error:
        return error
    try:
        amount = _money(body.get("amount"), "amount", positive=True)
        received_date = _date(body.get("received_date"), "received_date")
        account_id = int(body.get("account_id"))
    except (TypeError, ValueError) as exc:
        return _problem(400, "Invalid collection", str(exc), "invalid-exit-shortfall-collection")
    reference = body.get("reference")
    if not isinstance(reference, str) or not reference.strip() or len(reference.strip()) > 100:
        return _problem(400, "Invalid collection", "A collection reference of at most 100 characters is required.", "invalid-exit-shortfall-collection")
    if received_date > timezone.localdate():
        return _problem(400, "Invalid collection", "A future collection date is not allowed.", "invalid-exit-shortfall-collection")
    account = ChartOfAccount.objects.filter(
        pk=account_id,
        agency=agency,
        is_active=True,
        account_type=ChartOfAccount.TYPE_ASSET,
        pot=LedgerPot.LANDLORD_TRUST,
    ).first()
    if account is None:
        return _problem(400, "Invalid collection account", "Select an active Pot 2 asset account.", "invalid-exit-shortfall-account")
    with transaction.atomic():
        receivable = TenantExitReceivable.objects.select_for_update().filter(
            pk=receivable_id,
            settlement__tenancy__unit__property__branch__agency=agency,
        ).select_related("tenant", "settlement__tenancy__unit__property").first()
        if receivable is None:
            return _problem(404, "Shortfall not found", "The tenant exit receivable is unavailable.", "exit-shortfall-not-found")
        if amount > receivable.amount - receivable.amount_collected:
            return _problem(400, "Collection exceeds shortfall", "The amount cannot exceed the remaining shortfall.", "exit-shortfall-overpayment")
        journal_reference = f"EXIT-RECEIPT-{reference.strip()}"
        if JournalEntry.objects.filter(agency=agency, reference=journal_reference).exists():
            return _problem(409, "Duplicate collection reference", "This reference has already been recorded.", "exit-shortfall-reference-exists")
        accounts = ensure_default_chart_of_accounts(agency)
        effective_at = timezone.make_aware(
            datetime.combine(received_date, time.min),
            timezone.get_current_timezone(),
        )
        try:
            entry = post_journal_entry(
                agency=agency,
                reference=journal_reference,
                event_type="move_out_payout",
                description=f"Tenant exit shortfall collection {receivable.pk}",
                effective_at=effective_at,
                created_by=request.user,
                origin_type="tenant_exit_receivable_collection",
                origin_id=f"{receivable.pk}:{reference.strip()}",
                lines=[
                    {
                        "account": account,
                        "debit": amount,
                        "credit": Decimal("0.00"),
                        "property": receivable.settlement.tenancy.unit.property,
                        "landlord": receivable.settlement.tenancy.unit.property.landlord,
                        "tenancy": receivable.settlement.tenancy,
                        "memo": f"Shortfall collection {reference.strip()}",
                    },
                    {
                        "account": accounts["2200"],
                        "debit": Decimal("0.00"),
                        "credit": amount,
                        "property": receivable.settlement.tenancy.unit.property,
                        "landlord": receivable.settlement.tenancy.unit.property.landlord,
                        "tenancy": receivable.settlement.tenancy,
                        "memo": "Tenant exit receivable collected",
                    },
                ],
            )
        except ValidationError as exc:
            return _problem(400, "Collection not posted", "; ".join(exc.messages), "invalid-exit-shortfall-collection")
        old_amount = receivable.amount_collected
        receivable.amount_collected += amount
        receivable.save(update_fields=["amount_collected"])
        record_audit_event(
            request,
            "accountant.exit_shortfall_collected",
            "TenantExitReceivable",
            old_values={"amount_collected": str(old_amount)},
            new_values={
                "receivable_id": receivable.pk,
                "amount_collected": str(receivable.amount_collected),
                "reference": reference.strip(),
                "journal_entry_id": entry.pk,
            },
        )
        deactivate_tenant_portal_if_settled(
            receivable.tenant_id,
            request=request,
        )
    return JsonResponse(
        {
            "receivable_id": receivable.pk,
            "amount_collected": str(receivable.amount_collected),
            "balance": str(receivable.amount - receivable.amount_collected),
        }
    )


def _report_dates(request):
    today = timezone.localdate()
    try:
        start = _date(request.GET.get("from", today.replace(day=1).isoformat()), "from")
        end = _date(request.GET.get("to", today.isoformat()), "to")
    except ValueError as exc:
        return None, None, _problem(400, "Invalid report period", str(exc), "invalid-report-period")
    if end < start:
        return None, None, _problem(400, "Invalid report period", "The end date must not precede the start date.", "invalid-report-period")
    return start, end, None


def _report_filters(request, agency):
    branch_id = request.GET.get("branch_id", "").strip()
    property_id = request.GET.get("property_id", "").strip()
    age_bucket = request.GET.get("age_bucket", "").strip()
    branch = None
    property_obj = None
    if branch_id:
        try:
            branch_id = int(branch_id)
        except ValueError:
            return None, _problem(400, "Invalid branch", "Select a branch in this agency.", "invalid-report-filter")
        branch = Branch.objects.filter(pk=branch_id, agency=agency).first()
        if branch is None:
            return None, _problem(400, "Invalid branch", "Select a branch in this agency.", "invalid-report-filter")
    if property_id:
        try:
            property_id = int(property_id)
        except ValueError:
            return None, _problem(400, "Invalid property", "Select a property in this agency.", "invalid-report-filter")
        property_obj = Property.objects.filter(
            pk=property_id,
            branch__agency=agency,
        ).select_related("branch").first()
        if property_obj is None or (branch and property_obj.branch_id != branch.pk):
            return None, _problem(400, "Invalid property", "Select a property in the chosen branch.", "invalid-report-filter")
    if age_bucket and age_bucket not in {"current", "1-30", "31-60", "61-90", "90+"}:
        return None, _problem(400, "Invalid age filter", "Choose a valid arrears age bucket.", "invalid-report-filter")

    try:
        arrears_page = int(request.GET.get("arrears_page", "1"))
        deposits_page = int(request.GET.get("deposits_page", "1"))
        page_size = int(request.GET.get("page_size", "25"))
    except ValueError:
        return None, _problem(400, "Invalid pagination", "Page values must be positive whole numbers.", "invalid-report-pagination")
    if arrears_page < 1 or deposits_page < 1 or not 1 <= page_size <= 100:
        return None, _problem(400, "Invalid pagination", "Pages must be positive and page size must be between 1 and 100.", "invalid-report-pagination")
    return {
        "branch": branch,
        "property_obj": property_obj,
        "age_bucket": age_bucket or None,
        "arrears_page": arrears_page,
        "deposits_page": deposits_page,
        "page_size": page_size,
    }, None


def _paginate(rows, page, page_size):
    total = len(rows)
    total_pages = (total + page_size - 1) // page_size
    start = (page - 1) * page_size
    return rows[start:start + page_size], {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
        "has_previous": page > 1,
        "has_next": page < total_pages,
    }


def _journal_lines(agency, start, end):
    return JournalLine.objects.filter(
        entry__agency=agency,
        entry__posted_at__isnull=False,
        entry__effective_at__date__range=(start, end),
    ).select_related(
        "entry",
        "account",
        "property__branch",
        "landlord",
    ).order_by("entry__effective_at", "entry_id", "pk")


def _report_data(
    agency,
    start,
    end,
    *,
    branch=None,
    property_obj=None,
    age_bucket=None,
    arrears_page=1,
    deposits_page=1,
    page_size=25,
):
    account_totals = JournalLine.objects.filter(
        entry__agency=agency,
        entry__posted_at__isnull=False,
        entry__effective_at__date__lte=end,
    ).values("account_id").annotate(debit=Sum("debit"), credit=Sum("credit"))
    balances = {
        row["account_id"]: (row["debit"] or Decimal("0.00"), row["credit"] or Decimal("0.00"))
        for row in account_totals
    }
    cash_by_pot = {pot: Decimal("0.00") for pot in LedgerPot.values}
    liabilities_by_pot = {pot: Decimal("0.00") for pot in LedgerPot.values}
    bank_accounts = []
    for account in ChartOfAccount.objects.filter(agency=agency, is_active=True).order_by("code"):
        debit, credit = balances.get(account.pk, (Decimal("0.00"), Decimal("0.00")))
        if account.is_bank_account and account.account_type == ChartOfAccount.TYPE_ASSET:
            balance = debit - credit
            cash_by_pot[account.pot] += balance
            bank_accounts.append(
                {"code": account.code, "name": account.name, "pot": account.pot, "balance": str(balance)}
            )
        if account.account_type == ChartOfAccount.TYPE_LIABILITY:
            liabilities_by_pot[account.pot] += credit - debit

    deposit_lines = JournalLine.objects.filter(
        entry__agency=agency,
        entry__posted_at__isnull=False,
        entry__effective_at__date__lte=end,
        account__pot=LedgerPot.DEPOSIT_TRUST,
        account__account_type=ChartOfAccount.TYPE_LIABILITY,
    )
    if branch:
        deposit_lines = deposit_lines.filter(tenancy__unit__property__branch=branch)
    if property_obj:
        deposit_lines = deposit_lines.filter(tenancy__unit__property=property_obj)
    deposit_rows = deposit_lines.filter(
        tenancy__isnull=False,
        charge_category__in=("security_deposit", "utility_deposit"),
    ).values(
        "tenancy_id",
        "tenancy__tenant_id",
        "tenancy__tenant__name",
        "tenancy__unit__code",
        "tenancy__unit__property__name",
        "tenancy__unit__property__branch__name",
        "charge_category",
    ).annotate(debit=Sum("debit"), credit=Sum("credit")).order_by(
        "tenancy__unit__property__branch__name",
        "tenancy__unit__property__name",
        "tenancy__tenant__name",
        "tenancy__unit__code",
        "charge_category",
    )
    deposits_by_tenancy = {}
    categorized_tenancy_ids = set()
    for row in deposit_rows:
        categorized_tenancy_ids.add(row["tenancy_id"])
        deposit = deposits_by_tenancy.setdefault(
            row["tenancy_id"],
            {
                "tenant_id": row["tenancy__tenant_id"],
                "tenant": row["tenancy__tenant__name"],
                "branch": row["tenancy__unit__property__branch__name"],
                "property": row["tenancy__unit__property__name"],
                "unit": row["tenancy__unit__code"],
                "security_deposit": Decimal("0.00"),
                "utility_deposit": Decimal("0.00"),
                "unclassified_deposit": Decimal("0.00"),
            },
        )
        deposit[row["charge_category"]] = (
            row["credit"] or Decimal("0.00")
        ) - (row["debit"] or Decimal("0.00"))
    deposits = []
    for deposit in deposits_by_tenancy.values():
        deposit["total_held"] = deposit["security_deposit"] + deposit["utility_deposit"]
        if deposit["total_held"] > 0:
            deposits.append(
                {
                    **deposit,
                    "security_deposit": str(deposit["security_deposit"]),
                    "utility_deposit": str(deposit["utility_deposit"]),
                    "unclassified_deposit": str(deposit["unclassified_deposit"]),
                    "total_held": str(deposit["total_held"]),
                }
            )

    legacy_accounts = DepositAccount.objects.filter(
        tenancy__unit__property__branch__agency=agency,
    )
    if branch:
        legacy_accounts = legacy_accounts.filter(tenancy__unit__property__branch=branch)
    if property_obj:
        legacy_accounts = legacy_accounts.filter(tenancy__unit__property=property_obj)
    if categorized_tenancy_ids:
        legacy_accounts = legacy_accounts.exclude(tenancy_id__in=categorized_tenancy_ids)
    legacy_accounts = list(
        legacy_accounts.select_related(
            "tenancy__tenant",
            "tenancy__unit__property__branch",
        ).prefetch_related("entries")
    )

    deposit_sources = {}
    if legacy_accounts:
        legacy_tenant_ids = {account.tenancy.tenant_id for account in legacy_accounts}
        legacy_unit_ids = {account.tenancy.unit_id for account in legacy_accounts}
        deposit_allocations = MoveInPaymentAllocation.objects.filter(
            payment__status=MoveInPayment.STATUS_SUCCESS,
            payment__settlement__tenant_id__in=legacy_tenant_ids,
            payment__settlement__unit_id__in=legacy_unit_ids,
            payment__settlement__expected_move_in_date__lte=end,
            payment__settlement__unit__property__branch__agency=agency,
            charge_category__in=("security_deposit", "utility_deposit"),
        ).values(
            "payment__settlement__tenant_id",
            "payment__settlement__unit_id",
            "payment__settlement__expected_move_in_date",
            "charge_category",
        ).annotate(total=Sum("amount"))
        legacy_keys = {
            (account.tenancy.tenant_id, account.tenancy.unit_id, account.tenancy.start_date)
            for account in legacy_accounts
        }
        for row in deposit_allocations:
            key = (
                row["payment__settlement__tenant_id"],
                row["payment__settlement__unit_id"],
                row["payment__settlement__expected_move_in_date"],
            )
            if key not in legacy_keys:
                continue
            source = deposit_sources.setdefault(key, {"security": Decimal("0.00"), "utility": Decimal("0.00")})
            source["security" if row["charge_category"] == "security_deposit" else "utility"] += row["total"] or Decimal("0.00")
        for settlement in MoveInSettlement.objects.filter(
            tenant_id__in=legacy_tenant_ids,
            unit_id__in=legacy_unit_ids,
            unit__property__branch__agency=agency,
            expected_move_in_date__lte=end,
        ).order_by("created_at").values(
            "tenant_id",
            "unit_id",
            "expected_move_in_date",
            "deposit_amount",
            "utility_deposit_amount",
            "water_deposit_amount",
            "utility_deposits",
        ):
            key = (
                settlement["tenant_id"],
                settlement["unit_id"],
                settlement["expected_move_in_date"],
            )
            if key not in legacy_keys or key in deposit_sources:
                continue
            utility_items = settlement["utility_deposits"] or []
            utility_amount = (settlement["utility_deposit_amount"] or Decimal("0.00")) + (
                settlement["water_deposit_amount"] or Decimal("0.00")
            )
            if isinstance(utility_items, list):
                utility_amount += sum(
                    (
                        Decimal(str(item.get("amount", 0)))
                        for item in utility_items
                        if isinstance(item, dict)
                    ),
                    Decimal("0.00"),
                )
            deposit_sources[key] = {
                "security": settlement["deposit_amount"] or Decimal("0.00"),
                "utility": utility_amount or Decimal("0.00"),
            }

    today = timezone.localdate()
    for account in legacy_accounts:
        tenancy = account.tenancy
        if end >= today:
            balance = account.balance
        else:
            balance = sum(
                (
                    entry.amount
                    if entry.entry_type in {DepositEntry.TYPE_RECEIPT, DepositEntry.TYPE_TOP_UP, DepositEntry.TYPE_ADJUSTMENT}
                    else -entry.amount
                    for entry in account.entries.all()
                    if timezone.localtime(entry.created_at).date() <= end
                ),
                Decimal("0.00"),
            )
        if balance <= 0:
            continue
        source = deposit_sources.get(
            (tenancy.tenant_id, tenancy.unit_id, tenancy.start_date),
            {"security": Decimal("0.00"), "utility": Decimal("0.00")},
        )
        source_total = source["security"] + source["utility"]
        utility_balance = (
            (balance * source["utility"] / source_total).quantize(CENT, rounding=ROUND_HALF_UP)
            if source_total > 0
            else Decimal("0.00")
        )
        deposits.append(
            {
                "tenant_id": tenancy.tenant_id,
                "tenant": tenancy.tenant.name,
                "branch": tenancy.unit.property.branch.name,
                "property": tenancy.unit.property.name,
                "unit": tenancy.unit.code,
                "security_deposit": str(balance - utility_balance) if source_total > 0 else "0.00",
                "utility_deposit": str(utility_balance),
                "unclassified_deposit": "0.00" if source_total > 0 else str(balance),
                "total_held": str(balance),
            }
        )
    deposits.sort(key=lambda row: (row["branch"], row["property"], row["tenant"], row["unit"]))

    invoices = Invoice.objects.filter(
        tenancy__unit__property__branch__agency=agency,
        status=Invoice.STATUS_ISSUED,
        due_date__lte=end,
    ).select_related(
        "tenancy__tenant__portal_user__profile",
        "tenancy__unit__property__branch",
    ).prefetch_related("arrears_waivers", "lines")
    if branch:
        invoices = invoices.filter(tenancy__unit__property__branch=branch)
    if property_obj:
        invoices = invoices.filter(tenancy__unit__property=property_obj)
    invoices = invoices.order_by("due_date", "number")
    buckets = {key: {"count": 0, "amount": Decimal("0.00")} for key in ("current", "1-30", "31-60", "61-90", "90+")}
    rent_roll = []
    for invoice in invoices:
        arrears = invoice_arrears(invoice, end)
        if arrears["total_due"] <= 0:
            continue
        buckets[arrears["bucket"]]["count"] += 1
        buckets[arrears["bucket"]]["amount"] += arrears["total_due"]
        if age_bucket and arrears["bucket"] != age_bucket:
            continue
        rent_roll.append(
            {
                "invoice_number": invoice.number,
                "tenant": invoice.tenancy.tenant.name,
                "property": invoice.tenancy.unit.property.name,
                "branch": invoice.tenancy.unit.property.branch.name,
                "unit": invoice.tenancy.unit.code,
                "due_date": invoice.due_date.isoformat(),
                "days_overdue": arrears["days_overdue"],
                "ageing_bucket": arrears["bucket"],
                "amount_due": str(arrears["total_due"]),
            }
        )
    all_rent_roll = rent_roll
    all_deposits = deposits
    rent_roll, arrears_pagination = _paginate(all_rent_roll, arrears_page, page_size)
    deposits, deposits_pagination = _paginate(all_deposits, deposits_page, page_size)

    branch_totals = {}
    lines = _journal_lines(agency, start, end)
    for line in lines.filter(account__account_type__in=(ChartOfAccount.TYPE_REVENUE, ChartOfAccount.TYPE_EXPENSE)):
        branch_name = line.property.branch.name if line.property_id else "Agency-wide"
        totals = branch_totals.setdefault(branch_name, {"revenue": Decimal("0.00"), "expenses": Decimal("0.00")})
        if line.account.account_type == ChartOfAccount.TYPE_REVENUE:
            totals["revenue"] += line.credit - line.debit
        else:
            totals["expenses"] += line.debit - line.credit
    operating_statement = [
        {
            "branch": branch,
            "revenue": str(values["revenue"]),
            "expenses": str(values["expenses"]),
            "net_operating_profit": str(values["revenue"] - values["expenses"]),
        }
        for branch, values in sorted(branch_totals.items())
    ]
    landlord_cash = cash_by_pot[LedgerPot.LANDLORD_TRUST]
    landlord_payables = liabilities_by_pot[LedgerPot.LANDLORD_TRUST]
    deposit_cash = cash_by_pot[LedgerPot.DEPOSIT_TRUST]
    deposits_held = liabilities_by_pot[LedgerPot.DEPOSIT_TRUST]
    return {
        "period": {"from": start.isoformat(), "to": end.isoformat(), "as_of": end.isoformat()},
        "trust_balance_sheet": {
            "bank_accounts": bank_accounts,
            "cash_by_pot": {pot: str(value) for pot, value in cash_by_pot.items()},
            "liabilities_by_pot": {pot: str(value) for pot, value in liabilities_by_pot.items()},
            "landlord_trust_solvency": {
                "cash": str(landlord_cash),
                "open_payables": str(landlord_payables),
                "surplus": str(landlord_cash - landlord_payables),
                "bank_accounts_configured": any(row["pot"] == LedgerPot.LANDLORD_TRUST for row in bank_accounts),
            },
            "deposit_trust_solvency": {
                "cash": str(deposit_cash),
                "deposits_held": str(deposits_held),
                "surplus": str(deposit_cash - deposits_held),
                "bank_accounts_configured": any(row["pot"] == LedgerPot.DEPOSIT_TRUST for row in bank_accounts),
            },
        },
        "arrears_ageing": {
            key: {"count": value["count"], "amount": str(value["amount"])}
            for key, value in buckets.items()
        },
        "rent_roll": rent_roll,
        "deposits_held": deposits,
        "arrears_pagination": arrears_pagination,
        "deposits_pagination": deposits_pagination,
        "filter_options": {
            "branches": [
                {"id": row.pk, "name": row.name}
                for row in Branch.objects.filter(agency=agency).order_by("name", "pk")
            ],
            "properties": [
                {"id": row.pk, "name": row.name, "branch_id": row.branch_id}
                for row in Property.objects.filter(branch__agency=agency)
                .order_by("name", "pk")
            ],
        },
        "filters": {
            "branch_id": branch.pk if branch else None,
            "property_id": property_obj.pk if property_obj else None,
            "age_bucket": age_bucket,
        },
        "_rent_roll_export_rows": all_rent_roll,
        "_deposits_export_rows": all_deposits,
        "operating_statement": operating_statement,
        "journal_line_count": lines.count(),
    }


def _csv_response(filename, headers, rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(headers)
    writer.writerows(rows)
    return response


@require_http_methods(["GET"])
def accountant_financial_reports(request):
    agency, error = _agency_for(request, request.GET.get("agency_id"))
    if error:
        return error
    start, end, date_error = _report_dates(request)
    if date_error:
        return date_error
    export_format = request.GET.get("format")
    if export_format in {"quickbooks_csv", "sage_csv", "xero_csv"}:
        lines = _journal_lines(agency, start, end)
        if export_format == "quickbooks_csv":
            headers = ["Date", "Transaction Type", "Num", "Name", "Memo", "Account", "Debit", "Credit"]
            rows = (
                [line.entry.effective_at.date(), line.entry.get_event_type_display(), line.entry.reference,
                 line.landlord.name if line.landlord_id else "", line.memo or line.entry.description,
                 line.account.name, line.debit, line.credit]
                for line in lines
            )
        elif export_format == "sage_csv":
            headers = ["Date", "Reference", "Account", "Description", "Debit", "Credit"]
            rows = (
                [line.entry.effective_at.date(), line.entry.reference, line.account.code,
                 line.memo or line.entry.description, line.debit, line.credit]
                for line in lines
            )
        else:
            headers = ["*Date", "*Amount", "*Description", "*AccountCode", "Reference", "TaxRate"]
            rows = (
                [line.entry.effective_at.date(), line.debit - line.credit,
                 line.memo or line.entry.description, line.account.code, line.entry.reference, ""]
                for line in lines
            )
        return _csv_response(f"{export_format.removesuffix('_csv')}-journals-{start}-{end}.csv", headers, rows)

    filters, filter_error = _report_filters(request, agency)
    if filter_error:
        return filter_error
    data = _report_data(agency, start, end, **filters)
    if export_format == "csv":
        report = request.GET.get("report", "")
        if report == "rent-roll":
            return _csv_response(
                f"rent-roll-{start}-{end}.csv",
                ["Invoice", "Tenant", "Property", "Branch", "Unit", "Due date", "Days overdue", "Ageing bucket", "Amount due"],
                ([row["invoice_number"], row["tenant"], row["property"], row["branch"], row["unit"],
                  row["due_date"], row["days_overdue"], row["ageing_bucket"], row["amount_due"]]
                 for row in data["_rent_roll_export_rows"]),
            )
        if report == "deposits":
            return _csv_response(
                f"tenant-deposits-{end}.csv",
                ["Tenant", "Branch", "Property", "Unit", "Security deposit", "Utility deposit", "Unclassified deposit", "Total deposits held"],
                ([row["tenant"], row["branch"], row["property"], row["unit"],
                  row["security_deposit"], row["utility_deposit"], row["unclassified_deposit"], row["total_held"]]
                 for row in data["_deposits_export_rows"]),
            )
        if report == "branch-profit":
            return _csv_response(
                f"branch-operating-statement-{start}-{end}.csv",
                ["Branch", "Revenue", "Expenses", "Net operating profit"],
                ([row["branch"], row["revenue"], row["expenses"], row["net_operating_profit"]]
                 for row in data["operating_statement"]),
            )
        if report == "trust":
            return _csv_response(
                f"three-pot-bank-balances-{end}.csv",
                ["Account code", "Account", "Pot", "Balance"],
                ([row["code"], row["name"], row["pot"], row["balance"]]
                 for row in data["trust_balance_sheet"]["bank_accounts"]),
            )
        return _problem(400, "Invalid report export", "Choose rent-roll, deposits, branch-profit, or trust.", "invalid-report-export")
    return JsonResponse({key: value for key, value in data.items() if not key.startswith("_")})
