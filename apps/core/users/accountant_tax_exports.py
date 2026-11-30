import calendar
import csv
import logging
import re
import uuid
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import PurePath

from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from users.audit import record_audit_event
from users.models import (
    Agency,
    AgencyMembership,
    InvoiceLine,
    LandlordRemittance,
    MoveInPayment,
    MoveInPaymentAllocation,
    RemittancePropertyLine,
    TaxConfiguration,
    TaxFiling,
)
from users.object_storage import delete_private_object, read_private_object, upload_private_object
from users.roles import FINANCE_ROLE_NAMES, requires_finance_mfa

logger = logging.getLogger(__name__)

MAX_TAX_EVIDENCE_BYTES = 10 * 1024 * 1024
ALLOWED_TAX_EVIDENCE_TYPES = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
}
APPROVED_REMITTANCE_STATUSES = (
    LandlordRemittance.STATUS_APPROVED,
    LandlordRemittance.STATUS_PAID,
    LandlordRemittance.STATUS_NO_PAYOUT,
)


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


def _agency_for_request(request, agency_id=None):
    if not request.user.is_authenticated:
        return None, _problem(
            401,
            "Authentication required",
            "Sign in with a finance-authorized account.",
            "authentication-required",
        )
    if not requires_finance_mfa(request.user):
        return None, _problem(
            403,
            "Permission denied",
            "Finance authorization is required to access tax exports.",
            "accountant-tax-export-denied",
        )

    memberships = AgencyMembership.objects.filter(
        profile__user=request.user,
        agency__is_active=True,
        is_active=True,
        roles__name__in=FINANCE_ROLE_NAMES,
    ).select_related("agency").distinct()
    if agency_id not in (None, ""):
        try:
            agency_id = int(agency_id)
        except (TypeError, ValueError):
            return None, _problem(400, "Invalid agency", "agency_id must be an integer.", "invalid-agency")
        membership = memberships.filter(agency_id=agency_id).first()
        if membership is None and not request.user.is_superuser:
            return None, _problem(
                403,
                "Permission denied",
                "You cannot access tax records for this agency.",
                "accountant-tax-export-denied",
            )
        if membership is not None:
            return membership.agency, None
        agency = Agency.objects.filter(pk=agency_id, is_active=True).first()
        if agency is None:
            return None, _problem(404, "Agency not found", "The agency is unavailable.", "agency-not-found")
        return agency, None

    agency_ids = list(memberships.values_list("agency_id", flat=True).distinct()[:2])
    if len(agency_ids) == 1:
        return Agency.objects.get(pk=agency_ids[0]), None
    if request.user.is_superuser and not agency_ids:
        return None, _problem(
            400,
            "Agency required",
            "Provide agency_id to select the agency for this export.",
            "invalid-agency",
        )
    if len(agency_ids) > 1:
        return None, _problem(
            400,
            "Agency required",
            "Provide agency_id when your account has access to multiple agencies.",
            "invalid-agency",
        )
    return None, _problem(
        403,
        "Permission denied",
        "No active finance membership grants access to an agency.",
        "accountant-tax-export-denied",
    )


def _period_dates(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}", value):
        return None
    try:
        start = date.fromisoformat(f"{value}-01")
    except ValueError:
        return None
    end = date(start.year, start.month, calendar.monthrange(start.year, start.month)[1])
    return start, end


def _latest_remittance_lines(agency, period_start, period_end):
    remittances = LandlordRemittance.objects.filter(
        landlord__branch__agency=agency,
        period_start=period_start,
        period_end=period_end,
        status__in=APPROVED_REMITTANCE_STATUSES,
    ).select_related("landlord", "landlord__branch").order_by(
        "landlord_id", "-revision", "-id"
    )
    latest_by_landlord = {}
    for remittance in remittances:
        latest_by_landlord.setdefault(remittance.landlord_id, remittance.pk)
    return RemittancePropertyLine.objects.filter(
        remittance_id__in=latest_by_landlord.values(),
    ).select_related(
        "remittance__landlord",
        "property",
    ).order_by("remittance__landlord__name", "property__name", "pk")


def _filing_payload(filing):
    return {
        "id": filing.pk,
        "tax_type": filing.tax_type,
        "period_start": filing.period_start.isoformat(),
        "period_end": filing.period_end.isoformat(),
        "due_date": filing.due_date.isoformat(),
        "taxable_amount": str(filing.taxable_amount),
        "tax_amount": str(filing.tax_amount),
        "status": filing.status,
        "receipt_reference": filing.receipt_reference,
        "filed_at": filing.filed_at.isoformat() if filing.filed_at else None,
        "filed_by": (
            filing.filed_by.get_full_name() or filing.filed_by.get_username()
            if filing.filed_by_id
            else None
        ),
        "has_evidence": bool(filing.evidence_storage_key),
    }


def _tax_export_data(agency, period_start, period_end):
    lines = _latest_remittance_lines(agency, period_start, period_end)
    filings = {
        filing.tax_type: filing
        for filing in TaxFiling.objects.filter(
            agency=agency,
            period_start=period_start,
            period_end=period_end,
        ).select_related("filed_by")
    }
    mri_filing = filings.get(TaxFiling.TAX_MRI_WITHHELD)
    vat_filing = filings.get(TaxFiling.TAX_VAT)
    tax_configuration = TaxConfiguration.objects.filter(
        agency=agency,
        status=TaxConfiguration.STATUS_APPROVED,
        effective_from__lte=period_start,
    ).filter(
        Q(effective_to__isnull=True) | Q(effective_to__gte=period_start)
    ).order_by("-effective_from", "-id").first()

    mri_schedule = []
    vat_schedule = []
    for line in lines:
        landlord = line.remittance.landlord
        mri_mode = line.snapshot.get("mri_mode")
        if mri_mode not in {"agency_withholds", "landlord_self_files", "exempt_commercial"}:
            mri_mode = "agency_withholds" if line.tax_amount > 0 else None
        if (
            mri_mode == "agency_withholds"
            and line.tax_amount > 0
        ):
            mri_schedule.append({
                "landlord_id": landlord.pk,
                "landlord_name": landlord.name,
                "kra_pin": landlord.kra_pin,
                "property_id": line.property_id,
                "property_name": line.property.name,
                "gross_residential_rent": str(line.base_rent_collected),
                "mri_tax_deducted": str(line.tax_amount),
                "filing_deadline": mri_filing.due_date.isoformat() if mri_filing else None,
                "kra_pin_missing": not bool(landlord.kra_pin.strip()),
            })
        if line.vat_amount > 0:
            vat_schedule.append({
                "source_type": "remittance_line",
                "source_id": line.pk,
                "landlord_name": landlord.name,
                "property_name": line.property.name,
                "net_fee": str(line.commission_amount),
                "output_vat": str(line.vat_amount),
                "etims_invoice_reference": line.etims_invoice_reference,
                "fee_type": "Management commission",
            })

    if tax_configuration and tax_configuration.vat_registered:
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
        ).select_related(
            "payment__settlement__unit__property__landlord",
        ).order_by("payment_id", "pk")
        rate = Decimal(str(tax_configuration.vat_rate)) / Decimal("100")
        for allocation in allocations:
            gross_fee = allocation.amount
            if tax_configuration.vat_on_commission_mode == "inclusive":
                vat_amount = (gross_fee * rate / (Decimal("1") + rate)).quantize(
                    Decimal("0.01"),
                    rounding=ROUND_HALF_UP,
                )
                net_fee = gross_fee - vat_amount
            else:
                net_fee = gross_fee
                vat_amount = (gross_fee * rate).quantize(
                    Decimal("0.01"),
                    rounding=ROUND_HALF_UP,
                )
            property_obj = allocation.payment.settlement.unit.property
            landlord_name = property_obj.landlord.name if property_obj.landlord_id else ""
            if vat_amount <= 0:
                continue
            vat_schedule.append({
                "source_type": "move_in_allocation",
                "source_id": allocation.pk,
                "landlord_name": landlord_name,
                "property_name": property_obj.name,
                "net_fee": str(net_fee),
                "output_vat": str(vat_amount),
                "etims_invoice_reference": allocation.etims_invoice_reference,
                "fee_type": "Letting fee",
            })

    return {
        "period": period_start.strftime("%Y-%m"),
        "mri_schedule": mri_schedule,
        "vat_schedule": vat_schedule,
        "filings": [
            _filing_payload(filing)
            for filing in (mri_filing, filings.get(TaxFiling.TAX_MRI_SELF_FILED), vat_filing)
            if filing is not None
        ],
        "mri_filing_id": mri_filing.pk if mri_filing else None,
        "vat_filing_id": vat_filing.pk if vat_filing else None,
        "missing_kra_pin_count": sum(row["kra_pin_missing"] for row in mri_schedule),
        "missing_etims_reference_count": sum(
            not row["etims_invoice_reference"] for row in vat_schedule
        ),
    }


def _csv_response(kind, data):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="legacy-{kind}-{data["period"]}.csv"'
    )
    writer = csv.writer(response)
    if kind == "mri":
        writer.writerow([
            "Landlord Name",
            "Landlord KRA PIN",
            "Property",
            "Gross Residential Rent Collected (KES)",
            "MRI Tax Deducted (KES)",
            "Filing Deadline",
        ])
        for row in data["mri_schedule"]:
            writer.writerow([
                row["landlord_name"],
                row["kra_pin"],
                row["property_name"],
                row["gross_residential_rent"],
                row["mri_tax_deducted"],
                row["filing_deadline"] or "",
            ])
    else:
        writer.writerow([
            "Landlord Name",
            "Property",
            "Fee Type",
            "Net Fee (KES)",
            "Output VAT (KES)",
            "eTIMS Invoice Reference",
        ])
        for row in data["vat_schedule"]:
            writer.writerow([
                row["landlord_name"],
                row["property_name"],
                row["fee_type"],
                row["net_fee"],
                row["output_vat"],
                row["etims_invoice_reference"],
            ])
    return response


@require_http_methods(["GET"])
def accountant_tax_exports(request):
    agency, error = _agency_for_request(request, request.GET.get("agency_id"))
    if error:
        return error
    dates = _period_dates(request.GET.get("period"))
    if dates is None:
        return _problem(
            400,
            "Invalid period",
            "period must use YYYY-MM format.",
            "invalid-tax-period",
        )
    data = _tax_export_data(agency, *dates)
    export_type = request.GET.get("format")
    if export_type in {"mri_csv", "vat_csv"}:
        if export_type == "mri_csv" and data["missing_kra_pin_count"]:
            return _problem(
                409,
                "Landlord KRA PIN required",
                "Complete missing landlord KRA PINs before exporting the MRI schedule.",
                "tax-export-incomplete",
            )
        if export_type == "vat_csv" and data["missing_etims_reference_count"]:
            return _problem(
                409,
                "eTIMS references required",
                "Record every eTIMS invoice reference before exporting the VAT schedule.",
                "tax-export-incomplete",
            )
        return _csv_response(export_type.removesuffix("_csv"), data)
    if export_type:
        return _problem(400, "Invalid export", "format must be mri_csv or vat_csv.", "invalid-tax-export")
    return JsonResponse(data)


@require_http_methods(["POST"])
def accountant_tax_filing_evidence(request, filing_id):
    agency, error = _agency_for_request(request, request.POST.get("agency_id"))
    if error:
        return error
    filing = TaxFiling.objects.filter(pk=filing_id, agency=agency).first()
    if filing is None:
        return _problem(404, "Tax filing not found", "The filing is unavailable.", "tax-filing-not-found")
    if filing.status == TaxFiling.STATUS_FILED:
        return _problem(
            409,
            "Filing already completed",
            "Filed tax periods cannot be changed.",
            "tax-filing-already-filed",
        )
    if filing.status != TaxFiling.STATUS_READY:
        return _problem(
            409,
            "Filing is not ready",
            "Only a tax return marked ready to file can be recorded as filed.",
            "tax-filing-not-ready",
        )
    dates = (filing.period_start, filing.period_end)
    schedules = _tax_export_data(agency, *dates)
    if filing.tax_type == TaxFiling.TAX_MRI_WITHHELD:
        if not schedules["mri_schedule"] or schedules["missing_kra_pin_count"]:
            return _problem(
                409,
                "MRI schedule incomplete",
                "Approved MRI lines with complete landlord KRA PINs are required before filing.",
                "tax-export-incomplete",
            )
    elif filing.tax_type == TaxFiling.TAX_VAT:
        if not schedules["vat_schedule"] or schedules["missing_etims_reference_count"]:
            return _problem(
                409,
                "VAT schedule incomplete",
                "Approved VAT lines with eTIMS invoice references are required before filing.",
                "tax-export-incomplete",
            )
    else:
        return _problem(
            409,
            "Landlord filing",
            "Self-filed landlord returns cannot be recorded as agency filings.",
            "tax-filing-not-agency-managed",
        )
    reference = (request.POST.get("receipt_reference") or "").strip()
    evidence = request.FILES.get("evidence")
    if not reference or len(reference) > 100 or evidence is None:
        return _problem(
            400,
            "Filing evidence required",
            "Provide a KRA receipt reference and an evidence file.",
            "invalid-tax-filing-evidence",
        )
    if evidence.size > MAX_TAX_EVIDENCE_BYTES:
        return _problem(
            400,
            "Evidence file too large",
            "Tax filing evidence must not exceed 10 MB.",
            "invalid-tax-filing-evidence",
        )
    extension = ALLOWED_TAX_EVIDENCE_TYPES.get(evidence.content_type)
    if extension is None:
        return _problem(
            400,
            "Unsupported evidence file",
            "Upload a PDF, JPEG, or PNG receipt.",
            "invalid-tax-filing-evidence",
        )
    signature = evidence.read(8)
    evidence.seek(0)
    valid_signature = (
        evidence.content_type == "application/pdf" and signature.startswith(b"%PDF-")
        or evidence.content_type == "image/png" and signature.startswith(b"\x89PNG\r\n\x1a\n")
        or evidence.content_type == "image/jpeg" and signature.startswith(b"\xff\xd8\xff")
    )
    if not valid_signature:
        return _problem(
            400,
            "Invalid evidence file",
            "The evidence file content does not match its PDF, JPEG, or PNG type.",
            "invalid-tax-filing-evidence",
        )

    safe_name = PurePath(evidence.name).name.replace("/", "_").replace("\\", "_")[:100]
    key = f"tax-filings/{agency.pk}/{filing.pk}/{uuid.uuid4().hex}-{safe_name}"
    try:
        upload_private_object(key, evidence, evidence.content_type)
    except Exception:
        logger.exception("Could not upload KRA filing evidence for filing %s.", filing.pk)
        return _problem(
            503,
            "Evidence storage unavailable",
            "The filing evidence could not be stored. The filing remains unchanged.",
            "tax-filing-storage-unavailable",
        )

    try:
        with transaction.atomic():
            filing = TaxFiling.objects.select_for_update().get(pk=filing.pk, agency=agency)
            if filing.status == TaxFiling.STATUS_FILED:
                delete_private_object(key)
                return _problem(
                    409,
                    "Filing already completed",
                    "Filed tax periods cannot be changed.",
                    "tax-filing-already-filed",
                )
            old_values = _filing_payload(filing)
            filing.status = TaxFiling.STATUS_FILED
            filing.evidence_storage_key = key
            filing.receipt_reference = reference
            filing.filed_by = request.user
            filing.filed_at = timezone.now()
            filing.full_clean()
            filing.save(update_fields=[
                "status",
                "evidence_storage_key",
                "receipt_reference",
                "filed_by",
                "filed_at",
            ])
            record_audit_event(
                request,
                "tax_filing.recorded",
                "TaxFiling",
                old_values=old_values,
                new_values=_filing_payload(filing),
                agency=agency,
            )
    except Exception:
        logger.exception("Could not record KRA filing evidence for filing %s.", filing_id)
        try:
            delete_private_object(key)
        except Exception:
            logger.exception("Could not remove unreferenced KRA filing evidence %s.", key)
        return _problem(
            500,
            "Filing could not be recorded",
            "The filing record was not updated. Please retry.",
            "tax-filing-record-failed",
        )
    return JsonResponse({"filing": _filing_payload(filing)})


@require_http_methods(["GET"])
def accountant_tax_filing_evidence_download(request, filing_id):
    agency, error = _agency_for_request(request, request.GET.get("agency_id"))
    if error:
        return error
    filing = TaxFiling.objects.filter(
        pk=filing_id,
        agency=agency,
        status=TaxFiling.STATUS_FILED,
    ).first()
    if filing is None or not filing.evidence_storage_key:
        return _problem(
            404,
            "Filing evidence not found",
            "No filing evidence is available.",
            "tax-filing-evidence-not-found",
        )
    try:
        content = read_private_object(filing.evidence_storage_key)
    except Exception:
        logger.exception("Could not read KRA filing evidence for filing %s.", filing.pk)
        return _problem(
            503,
            "Evidence storage unavailable",
            "The filing evidence could not be retrieved.",
            "tax-filing-storage-unavailable",
        )
    response = HttpResponse(content, content_type="application/octet-stream")
    response["Content-Disposition"] = f'attachment; filename="tax-filing-{filing.pk}-evidence"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@require_http_methods(["POST"])
def accountant_tax_etims_reference(request, line_id):
    import json

    agency, error = _agency_for_request(request)
    if error:
        return error
    try:
        body = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        body = None
    if not isinstance(body, dict):
        return _problem(400, "Invalid request", "A JSON object is required.", "invalid-request")
    reference = body.get("reference")
    if not isinstance(reference, str) or len(reference.strip()) > 100:
        return _problem(
            400,
            "Invalid eTIMS reference",
            "reference must be text of at most 100 characters.",
            "invalid-etims-reference",
        )
    line = RemittancePropertyLine.objects.select_related(
        "remittance__landlord",
        "property",
    ).filter(
        pk=line_id,
        remittance__landlord__branch__agency=agency,
    ).first()
    if line is None or line.vat_amount <= 0:
        return _problem(404, "VAT line not found", "The VAT line is unavailable.", "vat-line-not-found")
    filing = TaxFiling.objects.filter(
        agency=agency,
        tax_type=TaxFiling.TAX_VAT,
        period_start=line.remittance.period_start,
        period_end=line.remittance.period_end,
        status=TaxFiling.STATUS_FILED,
    ).exists()
    if filing:
        return _problem(
            409,
            "VAT filing completed",
            "eTIMS references cannot be changed after the VAT filing is recorded.",
            "tax-filing-already-filed",
        )
    old_reference = line.etims_invoice_reference
    line.etims_invoice_reference = reference.strip()
    line.save(update_fields=["etims_invoice_reference"])
    record_audit_event(
        request,
        "tax_filing.etims_reference_updated",
        "RemittancePropertyLine",
        old_values={"remittance_line_id": line.pk, "etims_invoice_reference": old_reference},
        new_values={
            "remittance_line_id": line.pk,
            "etims_invoice_reference": line.etims_invoice_reference,
        },
        agency=agency,
    )
    return JsonResponse({
        "remittance_line_id": line.pk,
        "etims_invoice_reference": line.etims_invoice_reference,
    })


@require_http_methods(["POST"])
def accountant_tax_move_in_etims_reference(request, allocation_id):
    import json

    agency, error = _agency_for_request(request)
    if error:
        return error
    try:
        body = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        body = None
    if not isinstance(body, dict):
        return _problem(400, "Invalid request", "A JSON object is required.", "invalid-request")
    reference = body.get("reference")
    if not isinstance(reference, str) or len(reference.strip()) > 100:
        return _problem(
            400,
            "Invalid eTIMS reference",
            "reference must be text of at most 100 characters.",
            "invalid-etims-reference",
        )
    allocation = MoveInPaymentAllocation.objects.select_related(
        "payment__settlement__unit__property__branch",
    ).filter(
        pk=allocation_id,
        payment__settlement__unit__property__branch__agency=agency,
        payment__status=MoveInPayment.STATUS_SUCCESS,
        charge_category=InvoiceLine.CATEGORY_LETTING_FEE,
    ).first()
    if allocation is None:
        return _problem(
            404,
            "VAT line not found",
            "The move-in letting-fee VAT line is unavailable.",
            "vat-line-not-found",
        )
    effective_date = allocation.payment.payment_date
    if effective_date is None and allocation.payment.processed_at:
        effective_date = timezone.localtime(allocation.payment.processed_at).date()
    if effective_date and TaxFiling.objects.filter(
        agency=agency,
        tax_type=TaxFiling.TAX_VAT,
        period_start__lte=effective_date,
        period_end__gte=effective_date,
        status=TaxFiling.STATUS_FILED,
    ).exists():
        return _problem(
            409,
            "VAT filing completed",
            "eTIMS references cannot be changed after the VAT filing is recorded.",
            "tax-filing-already-filed",
        )
    old_reference = allocation.etims_invoice_reference
    allocation.etims_invoice_reference = reference.strip()
    allocation.save(update_fields=["etims_invoice_reference"])
    record_audit_event(
        request,
        "tax_filing.etims_reference_updated",
        "MoveInPaymentAllocation",
        old_values={"allocation_id": allocation.pk, "etims_invoice_reference": old_reference},
        new_values={
            "allocation_id": allocation.pk,
            "etims_invoice_reference": allocation.etims_invoice_reference,
        },
        agency=agency,
    )
    return JsonResponse({
        "allocation_id": allocation.pk,
        "etims_invoice_reference": allocation.etims_invoice_reference,
    })
