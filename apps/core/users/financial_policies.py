from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db import models
from django.utils import timezone

from users.models import AgreementTermVersion, ManagementAgreement, TaxConfiguration


CPA_K_VERIFICATION_NOTICE = (
    "Tax rates and filing deadlines require verification by a CPA-K or qualified tax advisor."
)


def next_month_start(value=None):
    value = value or timezone.localdate()
    year = value.year + (1 if value.month == 12 else 0)
    month = 1 if value.month == 12 else value.month + 1
    return date(year, month, 1)


def _decimal(value, field_name):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({field_name: "Enter a valid amount."}) from None
    if not amount.is_finite() or amount < 0:
        raise ValidationError({field_name: "The amount must be non-negative."})
    return amount


def _integer(value, field_name, *, minimum, maximum):
    if isinstance(value, bool):
        raise ValidationError({field_name: "Enter a whole number."})
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValidationError({field_name: "Enter a whole number."}) from None
    if str(value).strip() not in {str(parsed), f"+{parsed}"} and not isinstance(value, int):
        raise ValidationError({field_name: "Enter a whole number."})
    if not minimum <= parsed <= maximum:
        raise ValidationError({field_name: f"Enter a value between {minimum} and {maximum}."})
    return parsed


def _validate_effective_from(effective_from, today=None):
    if not isinstance(effective_from, date):
        raise ValidationError({"effective_from": "A valid effective date is required."})
    expected = next_month_start(today)
    if effective_from != expected:
        raise ValidationError(
            {"effective_from": f"Approved financial terms must begin on {expected.isoformat()}."}
        )


@transaction.atomic
def propose_agreement_terms(*, agreement, effective_from, terms, requested_by):
    agreement = ManagementAgreement.objects.select_for_update().get(pk=agreement.pk)
    _validate_effective_from(effective_from)
    if not isinstance(terms, dict):
        raise ValidationError({"terms": "Agreement terms must be a JSON object."})
    commission_model = terms.get("commission_model", agreement.commission_model)
    if not isinstance(commission_model, str):
        raise ValidationError({"commission_model": "Choose a supported commission model."})
    if commission_model not in {"percentage", "fixed", "mixed"}:
        raise ValidationError({"terms": "Commission model must be percentage, fixed, or mixed."})
    commission_rate = _decimal(
        terms.get("commission_rate", agreement.commission_rate or 0),
        "commission_rate",
    )
    fixed_fee = _decimal(terms.get("fixed_fee", agreement.fixed_fee or 0), "fixed_fee")
    if commission_model in {"percentage", "mixed"} and commission_rate > 100:
        raise ValidationError({"commission_rate": "Commission rate cannot exceed 100 percent."})
    if commission_model in {"percentage", "mixed"} and commission_rate <= 0:
        raise ValidationError({"commission_rate": "Percentage agreements require a positive rate."})
    if commission_model in {"fixed", "mixed"} and fixed_fee <= 0:
        raise ValidationError({"fixed_fee": "Fixed-fee agreements require a positive fee."})
    if commission_model == "fixed":
        commission_rate = Decimal("0")
    elif commission_model == "percentage":
        fixed_fee = Decimal("0")
    mri_mode = terms.get("mri_mode")
    if mri_mode is not None and (
        not isinstance(mri_mode, str)
        or mri_mode not in {
            "agency_withholds",
            "landlord_self_files",
            "exempt_commercial",
        }
    ):
        raise ValidationError(
            {"mri_mode": "Choose agency_withholds, landlord_self_files, or exempt_commercial."}
        )
    property_classification = terms.get("property_classification")
    if property_classification is not None:
        if agreement.property_id is None:
            raise ValidationError(
                {"property_classification": "Tax classification requires a property-specific agreement."}
            )
        if not isinstance(property_classification, str) or property_classification not in {
            "residential",
            "commercial",
        }:
            raise ValidationError(
                {"property_classification": "Choose residential or commercial."}
            )
        if mri_mode is None:
            raise ValidationError(
                {"mri_mode": "Choose an MRI treatment when proposing a property classification."}
            )
        if (
            property_classification == "commercial"
            and mri_mode != "exempt_commercial"
        ) or (
            property_classification == "residential"
            and mri_mode == "exempt_commercial"
        ):
            raise ValidationError(
                {"mri_mode": "MRI treatment must match the residential or commercial classification."}
            )
    fixed_utilities = terms.get("commissionable_fixed_utilities", False)
    if not isinstance(fixed_utilities, (bool, list)) or (
        isinstance(fixed_utilities, list)
        and any(not isinstance(value, str) or not value.strip() for value in fixed_utilities)
    ):
        raise ValidationError(
            {"commissionable_fixed_utilities": "Use a boolean or list of utility names."}
        )
    if AgreementTermVersion.objects.filter(
        management_agreement=agreement,
        effective_from=effective_from,
        status__in=("pending", "approved"),
    ).exists():
        raise ValidationError({"effective_from": "An agreement version already exists for this effective date."})

    version = (agreement.term_versions.order_by("-version").values_list("version", flat=True).first() or 0) + 1
    normalized_terms = {
        **terms,
        "commission_model": commission_model,
        "commission_rate": str(commission_rate),
        "fixed_fee": str(fixed_fee),
        "commissionable_fixed_utilities": fixed_utilities,
    }
    if mri_mode is not None:
        normalized_terms["mri_mode"] = mri_mode
    if property_classification is not None:
        normalized_terms["property_classification"] = property_classification
    proposal = AgreementTermVersion(
        management_agreement=agreement,
        version=version,
        effective_from=effective_from,
        terms=normalized_terms,
        requested_by=requested_by,
    )
    proposal.full_clean()
    proposal.save()
    return proposal


@transaction.atomic
def approve_agreement_terms(*, version, approved_by):
    version = AgreementTermVersion.objects.select_for_update().get(pk=version.pk)
    if version.status != "pending":
        raise ValidationError("Only pending agreement terms can be approved.")
    if version.requested_by_id == approved_by.pk:
        raise ValidationError("The requester cannot approve their own agreement terms.")
    if version.management_agreement.landlord.portal_user_id == approved_by.pk:
        raise ValidationError(
            "A landlord cannot approve agreement terms affecting their own property."
        )
    _validate_effective_from(version.effective_from)
    previous_versions = AgreementTermVersion.objects.select_for_update().filter(
        management_agreement=version.management_agreement,
        status="approved",
        effective_from__lt=version.effective_from,
    ).filter(
        models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=version.effective_from)
    )
    for previous in previous_versions:
        previous.effective_to = version.effective_from - timedelta(days=1)
        previous.save(update_fields=["effective_to"])
    version.status = "approved"
    version.approved_by = approved_by
    version.approved_at = timezone.now()
    version.full_clean()
    version.save(update_fields=["status", "approved_by", "approved_at"])
    return version


@transaction.atomic
def reject_agreement_terms(*, version, rejected_by, reason):
    version = AgreementTermVersion.objects.select_for_update().get(pk=version.pk)
    if version.status != "pending":
        raise ValidationError("Only pending agreement terms can be rejected.")
    if version.requested_by_id == rejected_by.pk:
        raise ValidationError("The requester cannot reject their own agreement terms.")
    if version.management_agreement.landlord.portal_user_id == rejected_by.pk:
        raise ValidationError(
            "A landlord cannot reject agreement terms affecting their own property."
        )
    if not isinstance(reason, str) or not reason.strip():
        raise ValidationError({"reason": "A reason is required when rejecting agreement terms."})
    version.status = "rejected"
    version.rejected_by = rejected_by
    version.rejected_at = timezone.now()
    version.rejection_reason = reason.strip()
    version.full_clean()
    version.save(update_fields=["status", "rejected_by", "rejected_at", "rejection_reason"])
    return version


@transaction.atomic
def _create_tax_configuration(*, agency, values, configured_by, activate):
    if not isinstance(values, dict):
        raise ValidationError({"configuration": "Tax settings must be a JSON object."})
    effective_from = values.get("effective_from")
    if isinstance(effective_from, str):
        try:
            effective_from = date.fromisoformat(effective_from)
        except ValueError:
            raise ValidationError({"effective_from": "Use an ISO date."}) from None
    _validate_effective_from(effective_from)
    if "effective_to" in values:
        raise ValidationError({"effective_to": "Effective periods close when a replacement is approved."})
    if "vat_registered" in values and not isinstance(values["vat_registered"], bool):
        raise ValidationError({"vat_registered": "vat_registered must be a boolean."})
    vat_mode = values.get("vat_on_commission_mode", "exclusive")
    if not isinstance(vat_mode, str) or vat_mode not in {"exclusive", "inclusive"}:
        raise ValidationError({"vat_on_commission_mode": "Choose VAT-exclusive or VAT-inclusive."})
    filing_mode = values.get("mri_filing_mode", "self_filed")
    if not isinstance(filing_mode, str) or filing_mode not in {"self_filed", "withheld"}:
        raise ValidationError({"mri_filing_mode": "Choose self_filed or withheld."})
    verification_notice = values.get("verification_notice", CPA_K_VERIFICATION_NOTICE)
    if not isinstance(verification_notice, str) or not verification_notice.strip():
        raise ValidationError({"verification_notice": "Enter a CPA-K/tax-advisor verification notice."})

    previous = TaxConfiguration.objects.filter(
        agency=agency,
        status=TaxConfiguration.STATUS_APPROVED,
        effective_from__lte=timezone.localdate(),
    ).order_by("-effective_from", "-version").first()
    base = previous or TaxConfiguration()
    decimal_names = (
        "vat_rate",
        "mri_rate",
        "mri_annual_min_kes",
        "mri_annual_max_kes",
        "mri_annual_threshold",
        "non_resident_wht_rate",
        "default_commission_rate",
        "default_letting_fee_rate",
    )
    decimal_values = {
        name: _decimal(
            values.get(
                name,
                (
                    getattr(base, "mri_annual_min_kes")
                    if name == "mri_annual_threshold" and previous is None
                    else getattr(base, name)
                ),
            ),
            name,
        )
        for name in decimal_names
    }
    if "mri_annual_threshold" not in values:
        decimal_values["mri_annual_threshold"] = decimal_values["mri_annual_min_kes"]
    elif "mri_annual_min_kes" not in values:
        decimal_values["mri_annual_min_kes"] = decimal_values["mri_annual_threshold"]

    integer_names = {
        "vat_deadline_day": (1, 31),
        "mri_deadline_day": (1, 31),
        "mri_withheld_deadline_day": (1, 31),
        "mri_agent_remittance_working_days": (1, 31),
        "mri_self_filing_day_of_month": (1, 31),
        "monthly_remittance_day": (1, 31),
        "grace_period_days": (0, 365),
    }
    integer_values = {
        name: _integer(
            values.get(name, getattr(base, name)),
            name,
            minimum=bounds[0],
            maximum=bounds[1],
        )
        for name, bounds in integer_names.items()
    }
    config = TaxConfiguration(
        agency=agency,
        version=(
            TaxConfiguration.objects.filter(agency=agency, effective_from=effective_from)
            .order_by("-version")
            .values_list("version", flat=True)
            .first()
            or 0
        ) + 1,
        effective_from=effective_from,
        status=(
            TaxConfiguration.STATUS_APPROVED
            if activate
            else TaxConfiguration.STATUS_PENDING
        ),
        approved_by=configured_by if activate else None,
        approved_at=timezone.now() if activate else None,
        vat_registered=values.get("vat_registered", base.vat_registered),
        vat_on_commission_mode=values.get(
            "vat_on_commission_mode",
            base.vat_on_commission_mode,
        ),
        mri_filing_mode=values.get("mri_filing_mode", base.mri_filing_mode),
        verification_notice=verification_notice.strip(),
        configured_by=configured_by,
        **decimal_values,
        **integer_values,
    )
    config.full_clean()
    if not activate and TaxConfiguration.objects.filter(
        agency=agency,
        effective_from=effective_from,
        status=TaxConfiguration.STATUS_PENDING,
    ).exists():
        raise ValidationError({"effective_from": "Pending tax settings already exist for this date."})
    if not activate and TaxConfiguration.objects.filter(
        agency=agency,
        effective_from=effective_from,
        status=TaxConfiguration.STATUS_APPROVED,
    ).exists():
        raise ValidationError({"effective_from": "Tax settings are already approved for this date."})
    if activate:
        previous_versions = TaxConfiguration.objects.select_for_update().filter(
            agency=agency,
            status=TaxConfiguration.STATUS_APPROVED,
            effective_from__lte=effective_from,
        ).filter(
            models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=effective_from)
        )
        for previous in previous_versions:
            previous.effective_to = (
                effective_from - timedelta(days=1)
                if previous.effective_from < effective_from
                else effective_from
            )
            previous.save(update_fields=["effective_to"])
    config.save()
    return config


def propose_tax_configuration(*, agency, values, configured_by):
    return _create_tax_configuration(
        agency=agency,
        values=values,
        configured_by=configured_by,
        activate=False,
    )


def set_tax_configuration(*, agency, values, configured_by):
    return _create_tax_configuration(
        agency=agency,
        values=values,
        configured_by=configured_by,
        activate=True,
    )


@transaction.atomic
def approve_tax_configuration(*, configuration, approved_by):
    configuration = TaxConfiguration.objects.select_for_update().get(pk=configuration.pk)
    if configuration.status != TaxConfiguration.STATUS_PENDING:
        raise ValidationError("Only pending tax settings can be approved.")
    if configuration.configured_by_id == approved_by.pk:
        raise ValidationError("The requester cannot approve their own tax settings.")
    _validate_effective_from(configuration.effective_from)
    previous_versions = TaxConfiguration.objects.select_for_update().filter(
        agency=configuration.agency,
        status=TaxConfiguration.STATUS_APPROVED,
        effective_from__lt=configuration.effective_from,
    ).filter(
        models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=configuration.effective_from)
    )
    for previous in previous_versions:
        previous.effective_to = configuration.effective_from - timedelta(days=1)
        previous.save(update_fields=["effective_to"])
    configuration.status = TaxConfiguration.STATUS_APPROVED
    configuration.approved_by = approved_by
    configuration.approved_at = timezone.now()
    configuration.full_clean()
    configuration.save(update_fields=["status", "approved_by", "approved_at"])
    return configuration


@transaction.atomic
def reject_tax_configuration(*, configuration, rejected_by, reason):
    configuration = TaxConfiguration.objects.select_for_update().get(pk=configuration.pk)
    if configuration.status != TaxConfiguration.STATUS_PENDING:
        raise ValidationError("Only pending tax settings can be rejected.")
    if configuration.configured_by_id == rejected_by.pk:
        raise ValidationError("The requester cannot reject their own tax settings.")
    if not isinstance(reason, str) or not reason.strip():
        raise ValidationError({"reason": "A reason is required when rejecting tax settings."})
    configuration.status = TaxConfiguration.STATUS_REJECTED
    configuration.rejected_by = rejected_by
    configuration.rejected_at = timezone.now()
    configuration.rejection_reason = reason.strip()
    configuration.full_clean()
    configuration.save(
        update_fields=["status", "rejected_by", "rejected_at", "rejection_reason"]
    )
    return configuration
def agreement_for(*, landlord, property_obj, period_start):
    active = ManagementAgreement.objects.filter(
        landlord=landlord,
        effective_from__lte=period_start,
    ).filter(
        models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=period_start)
    )
    if property_obj is not None:
        agreement = active.filter(property=property_obj).first()
        if agreement is not None:
            return agreement
    return active.filter(property__isnull=True).first()


def agreement_terms_for(*, landlord, property_obj, period_start):
    agreement = agreement_for(
        landlord=landlord,
        property_obj=property_obj,
        period_start=period_start,
    )
    if agreement is None:
        raise ValidationError(
            f"No effective management agreement exists for {landlord} and {property_obj}."
        )
    version = agreement.term_versions.filter(
        status="approved",
        effective_from__lte=period_start,
    ).filter(
        models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=period_start)
    ).order_by("-effective_from", "-version").first()
    if version:
        return agreement, {
            "property_classification": (
                version.terms.get("property_classification")
                or getattr(property_obj, "tax_classification", "unclassified")
            ),
            **version.terms,
        }
    return agreement, {
        **agreement.terms,
        "commission_model": agreement.commission_model,
        "commission_rate": str(agreement.commission_rate or 0),
        "fixed_fee": str(agreement.fixed_fee or 0),
        "mri_enabled": agreement.mri_enabled,
        "property_classification": agreement.terms.get("property_classification")
        or getattr(property_obj, "tax_classification", "unclassified"),
        "commissionable_fixed_utilities": False,
    }


def tax_configuration_for(*, agency, period_start):
    configuration = TaxConfiguration.objects.filter(
        agency=agency,
        status=TaxConfiguration.STATUS_APPROVED,
        effective_from__lte=period_start,
    ).filter(
        models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=period_start)
    ).order_by("-effective_from", "-id").first()
    if configuration is None:
        raise ValidationError(
            f"No approved tax configuration exists for {period_start:%B %Y}."
        )
    return configuration


def commissionable_fixed_utility(terms, utility_name):
    value = terms.get("commissionable_fixed_utilities", False)
    if value is True:
        return True
    if isinstance(value, list):
        return utility_name.casefold() in {item.strip().casefold() for item in value}
    return False


def month_end(value):
    return value.replace(day=monthrange(value.year, value.month)[1])
