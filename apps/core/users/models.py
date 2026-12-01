import builtins
import re
import uuid
from datetime import date

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower
from django.utils import timezone

from users.roles import SUPER_ADMIN_ROLE


class Agency(models.Model):
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return self.name


class AgencySettings(models.Model):
    agency = models.OneToOneField(
        Agency,
        on_delete=models.CASCADE,
        related_name="settings",
    )
    mri_tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=7.50)
    commission_vat_enabled = models.BooleanField(default=True)
    commission_vat_rate = models.DecimalField(max_digits=5, decimal_places=2, default=16.00)
    grace_period_days = models.PositiveSmallIntegerField(default=5)
    penalty_type = models.CharField(
        max_length=12,
        choices=(("percentage", "Percentage"), ("flat", "Flat fee")),
        default="percentage",
    )
    penalty_rate = models.DecimalField(max_digits=7, decimal_places=4, default=0)
    penalty_flat_fee = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    sms_templates = models.JSONField(default=dict, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="updated_agency_settings",
        blank=True,
        null=True,
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(mri_tax_rate__gte=0)
                    & models.Q(mri_tax_rate__lte=100)
                    & models.Q(commission_vat_rate__gte=0)
                    & models.Q(commission_vat_rate__lte=100)
                    & models.Q(penalty_rate__gte=0)
                    & models.Q(penalty_rate__lte=100)
                    & models.Q(penalty_flat_fee__gte=0)
                    & models.Q(grace_period_days__lte=365)
                ),
                name="users_agency_settings_values_valid",
            ),
        ]

    def clean(self):
        super().clean()
        if self.penalty_type not in {"percentage", "flat"}:
            raise ValidationError({"penalty_type": "Choose percentage or flat fee."})
        if not isinstance(self.sms_templates, dict):
            raise ValidationError({"sms_templates": "SMS templates must be an object."})


class LedgerPot(models.TextChoices):
    AGENCY_INCOME = "agency_income", "Agency income"
    LANDLORD_TRUST = "landlord_trust", "Landlord trust"
    DEPOSIT_TRUST = "deposit_trust", "Deposit trust"


class SubLedgerType(models.TextChoices):
    MOVE_IN = "move_in", "Move-in"
    MONTHLY = "monthly", "Monthly"
    MOVE_OUT = "move_out", "Move-out"


class ChartOfAccount(models.Model):
    TYPE_ASSET = "asset"
    TYPE_LIABILITY = "liability"
    TYPE_EQUITY = "equity"
    TYPE_REVENUE = "revenue"
    TYPE_EXPENSE = "expense"
    TYPE_CHOICES = (
        (TYPE_ASSET, "Asset"),
        (TYPE_LIABILITY, "Liability"),
        (TYPE_EQUITY, "Equity"),
        (TYPE_REVENUE, "Revenue"),
        (TYPE_EXPENSE, "Expense"),
    )
    POT_AGENCY_INCOME = LedgerPot.AGENCY_INCOME
    POT_LANDLORD_TRUST = LedgerPot.LANDLORD_TRUST
    POT_DEPOSIT_TRUST = LedgerPot.DEPOSIT_TRUST
    POT_CHOICES = LedgerPot.choices
    POT_OPERATING = POT_AGENCY_INCOME
    POT_TRUST = POT_LANDLORD_TRUST
    POT_TAX = POT_AGENCY_INCOME

    agency = models.ForeignKey(Agency, on_delete=models.PROTECT, related_name="chart_of_accounts")
    code = models.CharField(max_length=30)
    name = models.CharField(max_length=120)
    account_type = models.CharField(max_length=12, choices=TYPE_CHOICES)
    pot = models.CharField(max_length=20, choices=POT_CHOICES)
    is_active = models.BooleanField(default=True)
    is_bank_account = models.BooleanField(default=False)
    bank_name = models.CharField(max_length=120, blank=True)
    account_identifier = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code", "id"]
        constraints = [
            models.UniqueConstraint(fields=["agency", "code"], name="users_chart_account_agency_code_unique"),
        ]


class JournalEntry(models.Model):
    EVENT_CHOICES = (
        ("tenant_payment", "Tenant payment"),
        ("move_in_payment", "Move-in payment"),
        ("move_out_approval", "Move-out approval"),
        ("move_out_payout", "Move-out payout"),
        ("landlord_remittance", "Landlord remittance"),
        ("property_expense", "Property expense"),
        ("commission", "Management commission"),
        ("tax_withholding", "Tax withholding"),
        ("pot_transfer", "Pot transfer"),
        ("tax_filing", "Tax filing"),
        ("payroll", "Payroll"),
        ("reversal", "Reversal"),
        ("adjustment", "Adjustment"),
    )

    agency = models.ForeignKey(Agency, on_delete=models.PROTECT, related_name="journal_entries")
    reference = models.CharField(max_length=100)
    event_type = models.CharField(max_length=30, choices=EVENT_CHOICES)
    description = models.CharField(max_length=255)
    effective_at = models.DateTimeField()
    posted_at = models.DateTimeField(blank=True, null=True)
    origin_type = models.CharField(max_length=60, blank=True)
    origin_id = models.CharField(max_length=80, blank=True)
    reversal_of = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        related_name="reversal",
        blank=True,
        null=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_journal_entries",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-effective_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["agency", "reference"], name="users_journal_agency_reference_unique"),
        ]
        indexes = [models.Index(fields=["agency", "effective_at"])]

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).values("posted_at").first()
            if previous and previous["posted_at"] is not None:
                raise ValidationError("Posted journal entries are immutable; post a reversal instead.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.posted_at is not None:
            raise ValidationError("Posted journal entries cannot be deleted; post a reversal instead.")
        return super().delete(*args, **kwargs)


class JournalLine(models.Model):
    SUB_LEDGER_CHOICES = SubLedgerType.choices

    entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="lines")
    account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name="journal_lines")
    debit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    credit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    sub_ledger_type = models.CharField(max_length=20, choices=SUB_LEDGER_CHOICES, blank=True)
    property = models.ForeignKey(
        "Property",
        on_delete=models.PROTECT,
        related_name="journal_lines",
        blank=True,
        null=True,
    )
    landlord = models.ForeignKey(
        "Landlord",
        on_delete=models.PROTECT,
        related_name="journal_lines",
        blank=True,
        null=True,
    )
    tenancy = models.ForeignKey(
        "Tenancy",
        on_delete=models.PROTECT,
        related_name="journal_lines",
        blank=True,
        null=True,
    )
    charge_category = models.CharField(max_length=30, blank=True)
    memo = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    (models.Q(debit__gt=0) & models.Q(credit=0))
                    | (models.Q(credit__gt=0) & models.Q(debit=0))
                ),
                name="users_journal_line_one_positive_side",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.entry_id and self.entry.posted_at is not None:
            raise ValidationError("Lines in a posted journal entry are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.entry.posted_at is not None:
            raise ValidationError("Lines in a posted journal entry are immutable.")
        return super().delete(*args, **kwargs)


class InterPotTransfer(models.Model):
    agency = models.ForeignKey(Agency, on_delete=models.PROTECT, related_name="pot_transfers")
    from_account = models.ForeignKey(
        ChartOfAccount,
        on_delete=models.PROTECT,
        related_name="transfers_out",
    )
    to_account = models.ForeignKey(
        ChartOfAccount,
        on_delete=models.PROTECT,
        related_name="transfers_in",
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    reference = models.CharField(max_length=100)
    journal_entry = models.OneToOneField(
        JournalEntry,
        on_delete=models.PROTECT,
        related_name="pot_transfer",
    )
    transferred_at = models.DateTimeField()
    transferred_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="inter_pot_transfers",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["agency", "reference"], name="users_pot_transfer_agency_ref_unique"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="users_pot_transfer_amount_positive"),
        ]


class BankReconciliation(models.Model):
    STATUS_OPEN = "open"
    STATUS_RECONCILED = "reconciled"
    STATUS_CHOICES = ((STATUS_OPEN, "Open"), (STATUS_RECONCILED, "Reconciled"))

    account = models.ForeignKey(ChartOfAccount, on_delete=models.PROTECT, related_name="reconciliations")
    period_start = models.DateField()
    period_end = models.DateField()
    opening_balance = models.DecimalField(max_digits=14, decimal_places=2)
    statement_closing_balance = models.DecimalField(max_digits=14, decimal_places=2)
    ledger_closing_balance = models.DecimalField(max_digits=14, decimal_places=2)
    statement_reference = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_OPEN)
    reconciled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="bank_reconciliations",
        blank=True,
        null=True,
    )
    reconciled_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-period_end", "account_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["account", "period_start", "period_end"],
                name="users_bank_reconciliation_period_unique",
            ),
        ]

    @property
    def variance(self):
        return self.statement_closing_balance - self.ledger_closing_balance

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk, status=self.STATUS_RECONCILED).exists():
            raise ValidationError("Completed bank reconciliations are immutable.")
        super().save(*args, **kwargs)


class CashClose(models.Model):
    agency = models.ForeignKey(Agency, on_delete=models.PROTECT, related_name="cash_closes")
    close_date = models.DateField()
    expected_cash = models.DecimalField(max_digits=14, decimal_places=2)
    expected_cheques = models.DecimalField(max_digits=14, decimal_places=2)
    counted_cash = models.DecimalField(max_digits=14, decimal_places=2)
    counted_cheques = models.DecimalField(max_digits=14, decimal_places=2)
    banked_cash = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    banked_cheques = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    bank_reference = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    prepared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="prepared_cash_closes",
    )
    closed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-close_date", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["agency", "close_date"], name="users_cash_close_agency_date_unique"),
            models.CheckConstraint(
                condition=(
                    models.Q(expected_cash__gte=0)
                    & models.Q(expected_cheques__gte=0)
                    & models.Q(counted_cash__gte=0)
                    & models.Q(counted_cheques__gte=0)
                    & models.Q(banked_cash__gte=0)
                    & models.Q(banked_cheques__gte=0)
                ),
                name="users_cash_close_amounts_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if (
            self.counted_cash != self.expected_cash
            or self.counted_cheques != self.expected_cheques
        ) and not self.notes.strip():
            raise ValidationError({"notes": "Explain any cash or cheque variance before closing."})
        if (self.banked_cash or self.banked_cheques) and not self.bank_reference.strip():
            raise ValidationError({"bank_reference": "A bank reference is required for deposited funds."})


class AccountingPeriodLock(models.Model):
    agency = models.ForeignKey(Agency, on_delete=models.PROTECT, related_name="accounting_period_locks")
    period_start = models.DateField()
    period_end = models.DateField()
    locked_at = models.DateTimeField()
    is_locked = models.BooleanField(default=True)
    unlocked_at = models.DateTimeField(blank=True, null=True)
    unlocked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="unlocked_accounting_periods",
        blank=True,
        null=True,
    )
    unlock_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-period_start"]
        constraints = [
            models.UniqueConstraint(fields=["agency", "period_start"], name="users_period_lock_agency_start_unique"),
            models.CheckConstraint(condition=models.Q(period_end__gte=models.F("period_start")), name="users_period_lock_dates_valid"),
        ]


class AgreementTermVersion(models.Model):
    management_agreement = models.ForeignKey(
        "ManagementAgreement",
        on_delete=models.PROTECT,
        related_name="term_versions",
    )
    version = models.PositiveSmallIntegerField()
    effective_from = models.DateField()
    effective_to = models.DateField(blank=True, null=True)
    terms = models.JSONField()
    status = models.CharField(
        max_length=12,
        choices=(("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected")),
        default="pending",
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="requested_agreement_versions",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_agreement_versions",
        blank=True,
        null=True,
    )
    approved_at = models.DateTimeField(blank=True, null=True)
    rejected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="rejected_agreement_versions",
        blank=True,
        null=True,
    )
    rejected_at = models.DateTimeField(blank=True, null=True)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-effective_from", "-version"]
        constraints = [
            models.UniqueConstraint(
                fields=["management_agreement", "version"],
                name="users_agreement_version_number_unique",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.get(pk=self.pk)
            immutable_fields = (
                "management_agreement_id",
                "version",
                "effective_from",
                "terms",
                "requested_by_id",
            )
            if any(getattr(previous, field) != getattr(self, field) for field in immutable_fields):
                raise ValidationError("Agreement terms are immutable; create a new version.")
            is_closing_version = (
                previous.status == "approved"
                and self.status == "approved"
                and previous.effective_to is None
                and self.effective_to is not None
                and self.approved_by_id == previous.approved_by_id
                and self.approved_at == previous.approved_at
                and self.rejected_by_id == previous.rejected_by_id
                and self.rejected_at == previous.rejected_at
                and self.rejection_reason == previous.rejection_reason
            )
            if not is_closing_version and (
                previous.status != "pending" or self.status not in {"approved", "rejected"}
            ):
                raise ValidationError("Agreement term versions may only transition once from pending.")
            if self.status == "approved" and (
                not self.approved_by_id
                or not self.approved_at
                or self.approved_by_id == self.requested_by_id
            ):
                raise ValidationError("Agreement terms require approval by a different user.")
            if self.status == "rejected" and (
                not self.rejected_by_id
                or not self.rejected_at
                or self.rejected_by_id == self.requested_by_id
                or not self.rejection_reason.strip()
            ):
                raise ValidationError("Rejected agreement terms require a different reviewer and reason.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Agreement term versions are immutable.")

    def clean(self):
        super().clean()
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValidationError({"effective_to": "The agreement end date cannot precede its start date."})


class TaxConfiguration(models.Model):
    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"
    agency = models.ForeignKey(Agency, on_delete=models.PROTECT, related_name="tax_configurations")
    version = models.PositiveSmallIntegerField(default=1)
    effective_from = models.DateField()
    effective_to = models.DateField(blank=True, null=True)
    vat_registered = models.BooleanField(default=False)
    vat_rate = models.DecimalField(max_digits=5, decimal_places=2, default=16)
    vat_on_commission_mode = models.CharField(
        max_length=12,
        choices=(("exclusive", "VAT exclusive"), ("inclusive", "VAT inclusive")),
        default="exclusive",
    )
    vat_deadline_day = models.PositiveSmallIntegerField(default=20)
    mri_rate = models.DecimalField(max_digits=5, decimal_places=2, default=7.5)
    mri_annual_min_kes = models.DecimalField(max_digits=14, decimal_places=2, default=288000)
    mri_annual_max_kes = models.DecimalField(max_digits=14, decimal_places=2, default=15000000)
    mri_annual_threshold = models.DecimalField(max_digits=14, decimal_places=2, default=288000)
    mri_deadline_day = models.PositiveSmallIntegerField(default=20)
    mri_withheld_deadline_day = models.PositiveSmallIntegerField(default=20)
    mri_agent_remittance_working_days = models.PositiveSmallIntegerField(default=5)
    mri_self_filing_day_of_month = models.PositiveSmallIntegerField(default=20)
    non_resident_wht_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    default_commission_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    default_letting_fee_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    monthly_remittance_day = models.PositiveSmallIntegerField(default=10)
    grace_period_days = models.PositiveSmallIntegerField(default=5)
    mri_filing_mode = models.CharField(
        max_length=16,
        choices=(("self_filed", "Self-filed"), ("withheld", "Withheld")),
        default="self_filed",
    )
    verification_notice = models.CharField(max_length=255)
    status = models.CharField(
        max_length=12,
        choices=(
            (STATUS_PENDING, "Pending approval"),
            (STATUS_APPROVED, "Approved"),
            (STATUS_REJECTED, "Rejected"),
        ),
        default=STATUS_PENDING,
    )
    configured_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="configured_tax_policies",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_tax_policies",
        blank=True,
        null=True,
    )
    approved_at = models.DateTimeField(blank=True, null=True)
    rejected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="rejected_tax_policies",
        blank=True,
        null=True,
    )
    rejected_at = models.DateTimeField(blank=True, null=True)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-effective_from", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["agency", "effective_from", "version"],
                name="users_tax_config_version_unique",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(vat_rate__gte=0)
                    & models.Q(vat_rate__lte=100)
                    & models.Q(vat_deadline_day__gte=1)
                    & models.Q(vat_deadline_day__lte=31)
                    & models.Q(mri_annual_min_kes__gte=0)
                    & models.Q(mri_annual_max_kes__gte=models.F("mri_annual_min_kes"))
                    & models.Q(mri_rate__gte=0)
                    & models.Q(mri_rate__lte=100)
                    & models.Q(mri_annual_threshold__gte=0)
                    & models.Q(mri_deadline_day__gte=1)
                    & models.Q(mri_deadline_day__lte=31)
                    & models.Q(mri_withheld_deadline_day__gte=1)
                    & models.Q(mri_withheld_deadline_day__lte=31)
                    & models.Q(mri_agent_remittance_working_days__gte=1)
                    & models.Q(mri_agent_remittance_working_days__lte=31)
                    & models.Q(mri_self_filing_day_of_month__gte=1)
                    & models.Q(mri_self_filing_day_of_month__lte=31)
                    & models.Q(non_resident_wht_rate__gte=0)
                    & models.Q(non_resident_wht_rate__lte=100)
                    & models.Q(default_commission_rate__gte=0)
                    & models.Q(default_commission_rate__lte=100)
                    & models.Q(default_letting_fee_rate__gte=0)
                    & models.Q(default_letting_fee_rate__lte=100)
                    & models.Q(monthly_remittance_day__gte=1)
                    & models.Q(monthly_remittance_day__lte=31)
                    & models.Q(grace_period_days__lte=365)
                ),
                name="users_tax_config_values_valid",
            ),
        ]

    def clean(self):
        super().clean()
        if not self.verification_notice.strip():
            raise ValidationError(
                {"verification_notice": "Include the CPA-K/tax-advisor verification notice."}
            )
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValidationError({"effective_to": "The tax period end cannot precede its start."})
        if self.vat_on_commission_mode not in {"exclusive", "inclusive"}:
            raise ValidationError({"vat_on_commission_mode": "Choose VAT-exclusive or VAT-inclusive."})
        if self.status == self.STATUS_APPROVED and (
            self.approved_by_id is None
            or self.approved_at is None
        ):
            raise ValidationError({"approved_by": "Active tax settings require a configuring actor and timestamp."})
        if self.status == self.STATUS_REJECTED and (
            self.rejected_by_id is None
            or self.rejected_at is None
            or self.rejected_by_id == self.configured_by_id
            or not self.rejection_reason.strip()
        ):
            raise ValidationError({"rejected_by": "Rejected tax settings require a different reviewer and reason."})

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.get(pk=self.pk)
            immutable_fields = (
                "agency_id",
                "version",
                "effective_from",
                "vat_registered",
                "vat_rate",
                "vat_on_commission_mode",
                "vat_deadline_day",
                "mri_rate",
                "mri_annual_min_kes",
                "mri_annual_max_kes",
                "mri_annual_threshold",
                "mri_deadline_day",
                "mri_withheld_deadline_day",
                "mri_agent_remittance_working_days",
                "mri_self_filing_day_of_month",
                "non_resident_wht_rate",
                "default_commission_rate",
                "default_letting_fee_rate",
                "monthly_remittance_day",
                "grace_period_days",
                "mri_filing_mode",
                "verification_notice",
                "configured_by_id",
            )
            if any(getattr(previous, field) != getattr(self, field) for field in immutable_fields):
                raise ValidationError("Tax settings are immutable; create a new effective-dated version.")
            is_closing_version = (
                previous.status == self.STATUS_APPROVED
                and self.status == self.STATUS_APPROVED
                and previous.effective_to is None
                and self.effective_to is not None
                and self.approved_by_id == previous.approved_by_id
                and self.approved_at == previous.approved_at
                and self.rejected_by_id == previous.rejected_by_id
                and self.rejected_at == previous.rejected_at
                and self.rejection_reason == previous.rejection_reason
            )
            if not is_closing_version and (
                previous.status != self.STATUS_PENDING
                or self.status not in {self.STATUS_APPROVED, self.STATUS_REJECTED}
            ):
                raise ValidationError("Tax settings may only transition once from pending to approved or rejected.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Tax configuration versions cannot be deleted.")


class LandlordDeficitCarryForward(models.Model):
    landlord = models.ForeignKey("Landlord", on_delete=models.PROTECT, related_name="deficit_carry_forwards")
    property = models.ForeignKey("Property", on_delete=models.PROTECT, related_name="deficit_carry_forwards")
    period_start = models.DateField()
    opening_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    deficit_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    recovered_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    closing_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    remittance = models.ForeignKey(
        "LandlordRemittance",
        on_delete=models.PROTECT,
        related_name="deficit_carry_forwards",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-period_start", "property_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["landlord", "property", "period_start"],
                name="users_landlord_deficit_period_unique",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(opening_amount__gte=0)
                    & models.Q(deficit_amount__gte=0)
                    & models.Q(recovered_amount__gte=0)
                    & models.Q(closing_amount__gte=0)
                ),
                name="users_landlord_deficit_amounts_nonnegative",
            ),
        ]


class RemittanceBatch(models.Model):
    STATUS_RUNNING = "running"
    STATUS_COMPLETE = "complete"
    STATUS_FAILED = "failed"
    agency = models.ForeignKey(Agency, on_delete=models.PROTECT, related_name="remittance_batches")
    period_start = models.DateField()
    period_end = models.DateField()
    status = models.CharField(
        max_length=12,
        choices=((STATUS_RUNNING, "Running"), (STATUS_COMPLETE, "Complete"), (STATUS_FAILED, "Failed")),
        default=STATUS_RUNNING,
    )
    started_at = models.DateTimeField()
    completed_at = models.DateTimeField(blank=True, null=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["agency", "period_start"], name="users_remittance_batch_period_unique"),
        ]


class RemittancePropertyLine(models.Model):
    remittance = models.ForeignKey(
        "LandlordRemittance",
        on_delete=models.PROTECT,
        related_name="property_lines",
    )
    property = models.ForeignKey("Property", on_delete=models.PROTECT, related_name="remittance_lines")
    base_rent_collected = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    fixed_utilities_collected = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    metered_water_collected = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    other_collected = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    deposits_collected = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    commissionable_collected = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    waived_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    expenses_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    commission_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    vat_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    etims_invoice_reference = models.CharField(max_length=100, blank=True)
    opening_deficit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    closing_deficit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    net_payout = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    snapshot = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["property__name", "property_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["remittance", "property"],
                name="users_remittance_property_unique",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(base_rent_collected__gte=0)
                    & models.Q(fixed_utilities_collected__gte=0)
                    & models.Q(metered_water_collected__gte=0)
                    & models.Q(other_collected__gte=0)
                    & models.Q(deposits_collected__gte=0)
                    & models.Q(commissionable_collected__gte=0)
                    & models.Q(waived_amount__gte=0)
                    & models.Q(expenses_amount__gte=0)
                    & models.Q(commission_amount__gte=0)
                    & models.Q(tax_amount__gte=0)
                    & models.Q(vat_amount__gte=0)
                    & models.Q(opening_deficit__gte=0)
                    & models.Q(closing_deficit__gte=0)
                    & models.Q(net_payout__gte=0)
                ),
                name="users_remittance_property_amounts_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.remittance_id and self.property_id and self.remittance.landlord_id != self.property.landlord_id:
            raise ValidationError({"property": "The property must belong to the remittance landlord."})


class TaxFiling(models.Model):
    TAX_VAT = "vat"
    TAX_MRI_WITHHELD = "mri_withheld"
    TAX_MRI_SELF_FILED = "mri_self_filed"
    TAX_CHOICES = (
        (TAX_VAT, "VAT"),
        (TAX_MRI_WITHHELD, "MRI withheld"),
        (TAX_MRI_SELF_FILED, "MRI self-filed"),
    )
    STATUS_DRAFT = "draft"
    STATUS_READY = "ready"
    STATUS_FILED = "filed"
    STATUS_CHOICES = (
        (STATUS_DRAFT, "Draft"),
        (STATUS_READY, "Ready to file"),
        (STATUS_FILED, "Filed"),
    )
    PAYMENT_STATUS_UNPAID = "unpaid"
    PAYMENT_STATUS_PAID = "paid"
    PAYMENT_STATUS_CHOICES = (
        (PAYMENT_STATUS_UNPAID, "Unpaid"),
        (PAYMENT_STATUS_PAID, "Paid"),
    )

    agency = models.ForeignKey(Agency, on_delete=models.PROTECT, related_name="tax_filings")
    tax_type = models.CharField(max_length=20, choices=TAX_CHOICES)
    period_start = models.DateField()
    period_end = models.DateField()
    due_date = models.DateField()
    taxable_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    evidence_storage_key = models.CharField(max_length=500, blank=True)
    receipt_reference = models.CharField(max_length=100, blank=True)
    filed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="filed_tax_returns",
        blank=True,
        null=True,
    )
    filed_at = models.DateTimeField(blank=True, null=True)
    payment_status = models.CharField(
        max_length=12,
        choices=PAYMENT_STATUS_CHOICES,
        default=PAYMENT_STATUS_UNPAID,
    )
    payment_prn = models.CharField(max_length=100, blank=True)
    payment_amount = models.DecimalField(max_digits=14, decimal_places=2, blank=True, null=True)
    payment_date = models.DateField(blank=True, null=True)
    payment_source_account = models.ForeignKey(
        ChartOfAccount,
        on_delete=models.PROTECT,
        related_name="tax_filing_payments",
        blank=True,
        null=True,
    )
    payment_evidence_storage_key = models.CharField(max_length=500, blank=True)
    payment_recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_tax_filing_payments",
        blank=True,
        null=True,
    )
    payment_recorded_at = models.DateTimeField(blank=True, null=True)
    payment_journal = models.OneToOneField(
        JournalEntry,
        on_delete=models.PROTECT,
        related_name="tax_filing_payment",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-period_end", "tax_type"]
        constraints = [
            models.UniqueConstraint(
                fields=["agency", "tax_type", "period_start", "period_end"],
                name="users_tax_filing_period_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(taxable_amount__gte=0) & models.Q(tax_amount__gte=0),
                name="users_tax_filing_amounts_nonnegative",
            ),
            models.UniqueConstraint(
                fields=["agency", "payment_prn"],
                condition=models.Q(payment_status="paid", payment_prn__gt=""),
                name="users_paid_tax_payment_prn_unique",
            ),
        ]

    def clean(self):
        super().clean()
        if self.period_end < self.period_start:
            raise ValidationError({"period_end": "The filing period end cannot precede its start."})
        if self.status == self.STATUS_FILED and (
            self.filed_by_id is None or self.filed_at is None or not self.receipt_reference.strip()
        ):
            raise ValidationError({"receipt_reference": "Filed returns require filing evidence and reference."})
        if self.payment_status == self.PAYMENT_STATUS_PAID and (
            self.status != self.STATUS_FILED
            or not self.payment_prn.strip()
            or self.payment_amount is None
            or self.payment_amount != self.tax_amount
            or self.payment_date is None
            or self.payment_source_account_id is None
            or not self.payment_evidence_storage_key
            or self.payment_recorded_by_id is None
            or self.payment_recorded_at is None
            or self.payment_journal_id is None
        ):
            raise ValidationError(
                {"payment_status": "Paid filings require filed-return details and complete payment evidence."}
            )


class PayrollRun(models.Model):
    STATUS_DRAFT = "draft"
    STATUS_PENDING = "pending_approval"
    STATUS_APPROVED = "approved"
    STATUS_PAID = "paid"
    STATUS_CHOICES = (
        (STATUS_DRAFT, "Draft"),
        (STATUS_PENDING, "Pending approval"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_PAID, "Paid"),
    )

    agency = models.ForeignKey(Agency, on_delete=models.PROTECT, related_name="payroll_runs")
    period_start = models.DateField()
    period_end = models.DateField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    total_gross = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_deductions = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_net = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    prepared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="prepared_payroll_runs",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_payroll_runs",
        blank=True,
        null=True,
    )
    approved_at = models.DateTimeField(blank=True, null=True)
    paid_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-period_start"]
        constraints = [
            models.UniqueConstraint(fields=["agency", "period_start"], name="users_payroll_period_unique"),
            models.CheckConstraint(
                condition=(
                    models.Q(total_gross__gte=0)
                    & models.Q(total_deductions__gte=0)
                    & models.Q(total_net__gte=0)
                ),
                name="users_payroll_totals_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.period_end < self.period_start:
            raise ValidationError({"period_end": "The payroll period end cannot precede its start."})
        if self.total_net != self.total_gross - self.total_deductions:
            raise ValidationError({"total_net": "Net pay must equal gross less deductions."})
        if self.status in {self.STATUS_APPROVED, self.STATUS_PAID} and (
            not self.approved_by_id
            or not self.approved_at
            or self.approved_by_id == self.prepared_by_id
        ):
            raise ValidationError({"approved_by": "Payroll approval requires a different user."})


class PayrollItem(models.Model):
    run = models.ForeignKey(PayrollRun, on_delete=models.PROTECT, related_name="items")
    staff_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="payroll_items",
    )
    gross_amount = models.DecimalField(max_digits=12, decimal_places=2)
    deductions = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    net_amount = models.DecimalField(max_digits=12, decimal_places=2)
    deduction_breakdown = models.JSONField(default=dict, blank=True)
    payout_reference = models.CharField(max_length=100, blank=True)
    paid_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["staff_user_id", "id"]
        constraints = [
            models.UniqueConstraint(fields=["run", "staff_user"], name="users_payroll_item_staff_unique"),
            models.CheckConstraint(
                condition=(
                    models.Q(gross_amount__gte=0)
                    & models.Q(deductions__gte=0)
                    & models.Q(net_amount__gte=0)
                ),
                name="users_payroll_item_amounts_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.net_amount != self.gross_amount - self.deductions:
            raise ValidationError({"net_amount": "Net pay must equal gross less deductions."})


class DepositRefundPayable(models.Model):
    settlement = models.OneToOneField(
        "MoveOutSettlement",
        on_delete=models.PROTECT,
        related_name="deposit_refund_payable",
    )
    landlord = models.ForeignKey(
        "Landlord",
        on_delete=models.PROTECT,
        related_name="deposit_refund_payables",
        blank=True,
        null=True,
    )
    tenant = models.ForeignKey("Tenant", on_delete=models.PROTECT, related_name="deposit_refund_payables")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(
        max_length=12,
        choices=(("open", "Open"), ("paid", "Paid")),
        default="open",
    )
    journal_entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.PROTECT,
        related_name="deposit_refund_payables",
        blank=True,
        null=True,
    )
    paid_at = models.DateTimeField(blank=True, null=True)
    payout_reference = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="users_deposit_refund_amount_positive"),
        ]


class TenantExitReceivable(models.Model):
    settlement = models.OneToOneField(
        "MoveOutSettlement",
        on_delete=models.PROTECT,
        related_name="exit_receivable",
    )
    tenant = models.ForeignKey("Tenant", on_delete=models.PROTECT, related_name="exit_receivables")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    amount_collected = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    journal_entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.PROTECT,
        related_name="tenant_exit_receivables",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0) & models.Q(amount_collected__gte=0),
                name="users_exit_receivable_amounts_valid",
            ),
        ]

    def __str__(self):
        return f"Settings for {self.agency}"


class Branch(models.Model):
    agency = models.ForeignKey(
        Agency,
        on_delete=models.PROTECT,
        related_name="branches",
    )
    name = models.CharField(max_length=100)
    town = models.CharField(max_length=100)
    paybill_numbers = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["agency__name", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["agency", "name"],
                name="users_branch_agency_name_unique",
            )
        ]

    def __str__(self):
        return self.name


class Landlord(models.Model):
    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        related_name="landlords",
    )
    portal_user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="landlord_record",
        blank=True,
        null=True,
    )
    name = models.CharField(max_length=255)
    id_or_registration_number = models.CharField(max_length=100)
    kra_pin = models.CharField(max_length=20, blank=True)
    phone = models.CharField(
        max_length=12,
        validators=[
            RegexValidator(
                r"^254[17]\d{8}$",
                "Use international format 2547XXXXXXXX or 2541XXXXXXXX.",
            )
        ],
    )
    email = models.EmailField(blank=True)
    payout_details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "id_or_registration_number"],
                name="users_landlord_branch_identity_unique",
            )
        ]

    def __str__(self):
        return self.name


class ManagementAgreement(models.Model):
    landlord = models.ForeignKey(
        Landlord,
        on_delete=models.PROTECT,
        related_name="management_agreements",
    )
    property = models.ForeignKey(
        "Property",
        on_delete=models.PROTECT,
        related_name="management_agreements",
        blank=True,
        null=True,
    )
    effective_from = models.DateField()
    effective_to = models.DateField(blank=True, null=True)
    commission_model = models.CharField(max_length=50)
    commission_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        blank=True,
        null=True,
    )
    fixed_fee = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True,
    )
    payout_day = models.PositiveSmallIntegerField(blank=True, null=True)
    mri_enabled = models.BooleanField(default=False)
    terms = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-effective_from", "-id"]

    def clean(self):
        super().clean()
        if self.property_id and self.property.landlord_id != self.landlord_id:
            raise ValidationError({"property": "The property must belong to this agreement's landlord."})
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValidationError(
                {"effective_to": "The agreement end date cannot be before its start date."}
            )
        if self.payout_day is not None and not 1 <= self.payout_day <= 31:
            raise ValidationError({"payout_day": "Payout day must be between 1 and 31."})
        if self.commission_rate is not None and self.commission_rate < 0:
            raise ValidationError({"commission_rate": "Commission rate cannot be negative."})
        if self.fixed_fee is not None and self.fixed_fee < 0:
            raise ValidationError({"fixed_fee": "Fixed fee cannot be negative."})

    def __str__(self):
        return f"{self.landlord} agreement from {self.effective_from}"


class LandlordRemittance(models.Model):
    STATUS_AWAITING_APPROVAL = "awaiting_approval"
    STATUS_REJECTED = "rejected"
    STATUS_APPROVED = "approved"
    STATUS_PAID = "paid"
    STATUS_NO_PAYOUT = "no_payout"
    STATUS_CHOICES = (
        (STATUS_AWAITING_APPROVAL, "Awaiting approval"),
        (STATUS_REJECTED, "Rejected"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_PAID, "Paid"),
        (STATUS_NO_PAYOUT, "No payout due"),
    )

    landlord = models.ForeignKey(
        Landlord,
        on_delete=models.PROTECT,
        related_name="remittances",
    )
    period_start = models.DateField()
    period_end = models.DateField()
    revision = models.PositiveSmallIntegerField(default=1)
    statement_snapshot = models.JSONField()
    collected_amount = models.DecimalField(max_digits=12, decimal_places=2)
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2)
    expenses_amount = models.DecimalField(max_digits=12, decimal_places=2)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    net_payout = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default=STATUS_AWAITING_APPROVAL,
    )
    prepared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="prepared_landlord_remittances",
        blank=True,
        null=True,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reviewed_landlord_remittances",
        blank=True,
        null=True,
    )
    reviewed_at = models.DateTimeField(blank=True, null=True)
    rejection_reason = models.TextField(blank=True)
    payout_reference = models.CharField(max_length=100, blank=True, null=True, unique=True)
    payout_date = models.DateField(blank=True, null=True)
    payout_recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_landlord_remittances",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-period_end", "-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["landlord", "period_start", "period_end", "revision"],
                name="users_landlordremittance_period_revision_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(period_end__gte=models.F("period_start")),
                name="users_landlordremittance_period_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(collected_amount__gte=0)
                    & models.Q(commission_amount__gte=0)
                    & models.Q(expenses_amount__gte=0)
                    & models.Q(net_payout__gte=0)
                    & (
                        models.Q(tax_amount__isnull=True)
                        | models.Q(tax_amount__gte=0)
                    )
                ),
                name="users_landlordremittance_amounts_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.period_end < self.period_start:
            raise ValidationError({"period_end": "The remittance period end cannot precede its start."})
        if self.status in {
            self.STATUS_REJECTED,
            self.STATUS_APPROVED,
            self.STATUS_PAID,
            self.STATUS_NO_PAYOUT,
        } and (self.reviewed_by_id is None or self.reviewed_at is None):
            raise ValidationError({"reviewed_by": "Reviewed remittances require an approver and approval time."})
        if self.status == self.STATUS_REJECTED and not self.rejection_reason.strip():
            raise ValidationError({"rejection_reason": "Rejected remittances require a reason."})
        if self.status == self.STATUS_PAID and (
            self.net_payout <= 0
            or not self.payout_reference
            or self.payout_date is None
            or self.payout_recorded_by_id is None
        ):
            raise ValidationError({"payout_reference": "Paid remittances require payout details."})
        if self.status == self.STATUS_NO_PAYOUT and self.net_payout != 0:
            raise ValidationError({"status": "Only zero-value remittances can be closed without a payout."})

    def __str__(self):
        return f"{self.landlord} remittance {self.period_start} to {self.period_end} (revision {self.revision})"


class Property(models.Model):
    TAX_CLASSIFICATION_UNCLASSIFIED = "unclassified"
    TAX_CLASSIFICATION_RESIDENTIAL = "residential"
    TAX_CLASSIFICATION_COMMERCIAL = "commercial"
    TAX_CLASSIFICATION_CHOICES = (
        (TAX_CLASSIFICATION_UNCLASSIFIED, "Unclassified"),
        (TAX_CLASSIFICATION_RESIDENTIAL, "Residential"),
        (TAX_CLASSIFICATION_COMMERCIAL, "Commercial"),
    )
    BILLING_MODE_METERED_WATER = "metered_water"
    BILLING_MODE_FIXED_UTILITIES = "fixed_utilities"
    BILLING_MODE_CHOICES = (
        (BILLING_MODE_METERED_WATER, "Metered water"),
        (BILLING_MODE_FIXED_UTILITIES, "Fixed utilities"),
    )

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="properties")
    landlord = models.ForeignKey(
        Landlord,
        on_delete=models.PROTECT,
        related_name="properties",
        blank=True,
        null=True,
    )
    name = models.CharField(max_length=255)
    property_type = models.CharField(max_length=100)
    tax_classification = models.CharField(
        max_length=20,
        choices=TAX_CLASSIFICATION_CHOICES,
        default=TAX_CLASSIFICATION_UNCLASSIFIED,
    )
    location = models.CharField(max_length=255)
    address = models.CharField(max_length=255, blank=True)
    currency_code = models.CharField(
        max_length=3,
        default="KES",
        validators=[RegexValidator(r"^[A-Z]{3}$")],
    )
    timezone = models.CharField(max_length=64, default="Africa/Nairobi")
    rent_due_day = models.PositiveSmallIntegerField(default=10)
    billing_mode = models.CharField(
        max_length=20,
        choices=BILLING_MODE_CHOICES,
        default=BILLING_MODE_METERED_WATER,
    )
    expected_unit_count = models.PositiveSmallIntegerField(default=0)
    default_unit_type = models.CharField(max_length=100, blank=True)
    default_rent = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    security_deposit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    move_in_letting_fee = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    water_deposit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    default_garbage_charge = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    default_water_rate = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    default_handover_items = models.JSONField(default=list, blank=True)
    gps_coordinates = models.JSONField(default=dict, blank=True)
    amenities = models.JSONField(default=list, blank=True)
    house_rules = models.JSONField(default=dict, blank=True)
    photos = models.JSONField(default=list, blank=True)
    caretakers = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="assigned_properties",
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(rent_due_day__gte=1)
                    & models.Q(rent_due_day__lte=28)
                    & models.Q(default_rent__gte=0)
                    & models.Q(security_deposit__gte=0)
                    & models.Q(move_in_letting_fee__gte=0)
                    & models.Q(water_deposit__gte=0)
                    & models.Q(default_garbage_charge__gte=0)
                    & models.Q(default_water_rate__gte=0)
                ),
                name="users_property_billing_defaults_valid",
            ),
        ]

    def __str__(self):
        return self.name


class PropertyBillingSettings(models.Model):
    property = models.OneToOneField(
        Property,
        on_delete=models.PROTECT,
        related_name="billing_settings",
    )
    paybill_number = models.CharField(max_length=32, blank=True)
    account_number = models.CharField(max_length=64, blank=True)
    universal_security_deposit = models.DecimalField(max_digits=12, decimal_places=2, default=8000)
    universal_water_deposit = models.DecimalField(max_digits=12, decimal_places=2, default=500)
    first_online_billing_month = models.CharField(
        max_length=7,
        blank=True,
        validators=[RegexValidator(r"^\d{4}-(0[1-9]|1[0-2])$")],
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="updated_property_billing_settings",
        blank=True,
        null=True,
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(universal_security_deposit__gte=0)
                & models.Q(universal_water_deposit__gte=0),
                name="users_property_billing_deposits_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.first_online_billing_month and not re.fullmatch(
            r"\d{4}-(0[1-9]|1[0-2])", self.first_online_billing_month
        ):
            raise ValidationError(
                {"first_online_billing_month": "Use a valid YYYY-MM billing month."}
            )

    def __str__(self):
        return f"Billing settings for {self.property}"


class PropertyRecurringCharge(models.Model):
    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name="recurring_charges",
    )
    name = models.CharField(max_length=80)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                "property",
                Lower("name"),
                name="users_property_recurring_charge_name_ci_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gte=0),
                name="users_property_recurring_charge_amount_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if not self.name.strip():
            raise ValidationError({"name": "A recurring charge name is required."})
        if self.amount < 0:
            raise ValidationError({"amount": "Recurring charges cannot be negative."})

    def __str__(self):
        return f"{self.property} - {self.name}"


class PropertyUnitType(models.Model):
    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name="unit_types",
    )
    name = models.CharField(max_length=100)
    unit_count = models.PositiveSmallIntegerField(default=0)
    monthly_rent = models.DecimalField(max_digits=12, decimal_places=2)
    security_deposit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                "property",
                Lower("name"),
                name="users_property_unit_type_name_ci_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(monthly_rent__gte=0)
                & models.Q(security_deposit__gte=0),
                name="users_property_unit_type_amounts_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValidationError({"name": "A unit type name is required."})
        if self.monthly_rent < 0 or self.security_deposit < 0:
            raise ValidationError("Rent and security deposits cannot be negative.")

    def __str__(self):
        return f"{self.property} - {self.name}"


class PropertyUnitTypeUtility(models.Model):
    UTILITY_WATER = "water"
    UTILITY_ELECTRICITY = "electricity"
    UTILITY_OTHER = "other"
    UTILITY_CHOICES = (
        (UTILITY_WATER, "Water"),
        (UTILITY_ELECTRICITY, "Electricity"),
        (UTILITY_OTHER, "Other"),
    )
    METHOD_FIXED = "fixed"
    METHOD_METERED = "metered"
    BILLING_METHOD_CHOICES = (
        (METHOD_FIXED, "Fixed"),
        (METHOD_METERED, "Metered"),
    )

    unit_type = models.ForeignKey(
        PropertyUnitType,
        on_delete=models.PROTECT,
        related_name="utilities",
    )
    utility_type = models.CharField(max_length=30, choices=UTILITY_CHOICES)
    name = models.CharField(max_length=100)
    billing_method = models.CharField(max_length=20, choices=BILLING_METHOD_CHOICES)
    fixed_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    rate_per_unit = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    deposit_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["utility_type", "name", "id"]
        constraints = [
            models.UniqueConstraint(
                "unit_type",
                Lower("name"),
                name="users_property_unit_type_utility_name_ci_unique",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(fixed_amount__isnull=True)
                    | models.Q(fixed_amount__gte=0)
                )
                & (
                    models.Q(rate_per_unit__isnull=True)
                    | models.Q(rate_per_unit__gte=0)
                )
                & (
                    models.Q(deposit_amount__isnull=True)
                    | models.Q(deposit_amount__gte=0)
                ),
                name="users_property_unit_type_utility_amounts_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValidationError({"name": "A utility name is required."})
        if self.billing_method == self.METHOD_FIXED:
            if self.fixed_amount is None or self.fixed_amount < 0:
                raise ValidationError(
                    {"fixed_amount": "Fixed utilities need a non-negative monthly amount."}
                )
            if self.rate_per_unit is not None:
                raise ValidationError(
                    {"rate_per_unit": "Fixed utilities cannot have a metered rate."}
                )
        elif self.billing_method == self.METHOD_METERED:
            if self.rate_per_unit is None or self.rate_per_unit < 0:
                raise ValidationError(
                    {"rate_per_unit": "Metered utilities need a non-negative rate per unit."}
                )
            if self.fixed_amount is not None:
                raise ValidationError(
                    {"fixed_amount": "Metered utilities cannot have a fixed monthly amount."}
                )
        if self.deposit_amount is not None and self.deposit_amount < 0:
            raise ValidationError({"deposit_amount": "Utility deposits cannot be negative."})

    def __str__(self):
        return f"{self.unit_type} - {self.name}"


class PropertyCaretakerAssignment(models.Model):
    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name="caretaker_assignments",
    )
    caretaker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="property_caretaker_assignments",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_caretaker_assignments",
    )
    assigned_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(blank=True, null=True)
    ended_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ended_caretaker_assignments",
        blank=True,
        null=True,
    )

    class Meta:
        ordering = ["-assigned_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["property", "caretaker"],
                condition=models.Q(ended_at__isnull=True),
                name="users_active_property_caretaker_unique",
            ),
        ]
        indexes = [
            models.Index(fields=["caretaker", "ended_at"]),
            models.Index(fields=["property", "ended_at"]),
        ]

    @builtins.property
    def is_active(self):
        return self.ended_at is None

    def __str__(self):
        return f"{self.caretaker} assigned to {self.property}"


class CaretakerInvitation(models.Model):
    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name="caretaker_invitations",
    )
    properties = models.ManyToManyField(
        Property,
        related_name="multi_caretaker_invitations",
        blank=True,
    )
    email = models.EmailField()
    full_name = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=12, blank=True)
    id_or_registration_number = models.CharField(max_length=100, blank=True)
    kra_pin = models.CharField(max_length=20, blank=True)
    token_hash = models.CharField(max_length=64, unique=True)
    code_hash = models.CharField(max_length=128, blank=True, null=True)
    failed_attempts = models.PositiveSmallIntegerField(default=0)
    email_sent_at = models.DateTimeField(blank=True, null=True)
    email_delivery_error = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_caretaker_invitations",
    )
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(blank=True, null=True)
    used_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="accepted_caretaker_invitations",
        blank=True,
        null=True,
    )
    revoked_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["property", "created_at"]),
            models.Index(fields=["email", "expires_at"]),
        ]

    @builtins.property
    def status(self):
        if self.used_at is not None:
            return "used"
        if self.revoked_at is not None:
            return "revoked"
        if self.expires_at <= timezone.now():
            return "expired"
        return "active"

    @builtins.property
    def is_usable(self):
        return self.status == "active"

    def __str__(self):
        return f"{self.email} invited to {self.property}"


class Vendor(models.Model):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="vendors")
    name = models.CharField(max_length=255)
    trade = models.CharField(max_length=100)
    phone = models.CharField(
        max_length=12,
        validators=[
            RegexValidator(
                r"^254[17]\d{8}$",
                "Use international format 2547XXXXXXXX or 2541XXXXXXXX.",
            )
        ],
    )
    email = models.EmailField(blank=True)
    mpesa_number = models.CharField(
        max_length=12,
        blank=True,
        validators=[
            RegexValidator(
                r"^254[17]\d{8}$",
                "Use international format 2547XXXXXXXX or 2541XXXXXXXX.",
            )
        ],
    )
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=0)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "phone"],
                name="users_vendor_branch_phone_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(rating__gte=0) & models.Q(rating__lte=5),
                name="users_vendor_rating_valid",
            ),
        ]

    def clean(self):
        super().clean()
        if self.rating < 0 or self.rating > 5:
            raise ValidationError({"rating": "Rating must be between 0 and 5."})

    def __str__(self):
        return f"{self.name} ({self.trade})"


class MaintenanceTicket(models.Model):
    CATEGORY_PLUMBING = "plumbing"
    CATEGORY_ELECTRICAL = "electrical"
    CATEGORY_STRUCTURAL = "structural"
    CATEGORY_SECURITY = "security"
    CATEGORY_OTHER = "other"
    CATEGORY_CHOICES = (
        (CATEGORY_PLUMBING, "Plumbing"),
        (CATEGORY_ELECTRICAL, "Electrical"),
        (CATEGORY_STRUCTURAL, "Structural"),
        (CATEGORY_SECURITY, "Security"),
        (CATEGORY_OTHER, "Other"),
    )
    PRIORITY_LOW = "low"
    PRIORITY_NORMAL = "normal"
    PRIORITY_HIGH = "high"
    PRIORITY_URGENT = "urgent"
    PRIORITY_CHOICES = (
        (PRIORITY_LOW, "Low"),
        (PRIORITY_NORMAL, "Normal"),
        (PRIORITY_HIGH, "High"),
        (PRIORITY_URGENT, "Urgent"),
    )
    STATUS_OPEN = "open"
    STATUS_ASSIGNED = "assigned"
    STATUS_QUOTATION = "quotation"
    STATUS_AWAITING_LANDLORD_APPROVAL = "awaiting_landlord_approval"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_COMPLETED = "completed"
    STATUS_CLOSED = "closed"
    STATUS_CHOICES = (
        (STATUS_OPEN, "Open"),
        (STATUS_ASSIGNED, "Assigned"),
        (STATUS_QUOTATION, "Quotation"),
        (STATUS_AWAITING_LANDLORD_APPROVAL, "Awaiting landlord approval"),
        (STATUS_IN_PROGRESS, "In progress"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_CLOSED, "Closed"),
    )
    ALLOWED_TRANSITIONS = {
        STATUS_OPEN: {STATUS_ASSIGNED},
        STATUS_ASSIGNED: {STATUS_QUOTATION, STATUS_IN_PROGRESS},
        STATUS_QUOTATION: {STATUS_AWAITING_LANDLORD_APPROVAL, STATUS_IN_PROGRESS},
        STATUS_AWAITING_LANDLORD_APPROVAL: {STATUS_QUOTATION, STATUS_IN_PROGRESS},
        STATUS_IN_PROGRESS: {STATUS_COMPLETED},
        STATUS_COMPLETED: {STATUS_CLOSED},
        STATUS_CLOSED: set(),
    }

    property = models.ForeignKey(Property, on_delete=models.PROTECT, related_name="maintenance_tickets")
    unit = models.ForeignKey(
        "Unit",
        on_delete=models.PROTECT,
        related_name="maintenance_tickets",
        blank=True,
        null=True,
    )
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reported_maintenance_tickets",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assigned_maintenance_tickets",
        blank=True,
        null=True,
    )
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.PROTECT,
        related_name="maintenance_tickets",
        blank=True,
        null=True,
    )
    title = models.CharField(max_length=255)
    description = models.TextField()
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default=PRIORITY_NORMAL)
    status = models.CharField(max_length=40, choices=STATUS_CHOICES, default=STATUS_OPEN)
    photos = models.JSONField(default=list, blank=True)
    resolution_notes = models.TextField(blank=True)
    resolution_fundi_name = models.CharField(max_length=255, blank=True)
    repair_cost = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(blank=True, null=True)
    closed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["property", "status"]),
            models.Index(fields=["assigned_to", "status"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(repair_cost__isnull=True) | models.Q(repair_cost__gte=0),
                name="users_maintenanceticket_repair_cost_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.unit_id and self.unit.property_id != self.property_id:
            raise ValidationError({"unit": "The unit must belong to the ticket property."})
        if self.vendor_id and self.vendor.branch_id != self.property.branch_id:
            raise ValidationError({"vendor": "The vendor must belong to the ticket property's branch."})
        if not isinstance(self.photos, list):
            raise ValidationError({"photos": "Photos must be an array."})
        if self.status == self.STATUS_OPEN and self.assigned_to_id:
            raise ValidationError({"assigned_to": "Open tickets cannot be assigned."})
        if self.status != self.STATUS_OPEN and self.assigned_to_id is None:
            raise ValidationError({"assigned_to": "Non-open tickets require an assignee."})
        if self.status == self.STATUS_COMPLETED and self.completed_at is None:
            raise ValidationError({"completed_at": "Completed tickets require a completion time."})
        if self.status == self.STATUS_CLOSED and self.closed_at is None:
            raise ValidationError({"closed_at": "Closed tickets require a closure time."})

    def transition_to(self, new_status):
        if new_status not in dict(self.STATUS_CHOICES):
            raise ValidationError({"status": "This maintenance status is not supported."})
        if new_status == self.status:
            return
        if new_status not in self.ALLOWED_TRANSITIONS[self.status]:
            raise ValidationError(
                {"status": f"Tickets cannot transition from {self.status} to {new_status}."}
            )
        if new_status != self.STATUS_OPEN and self.assigned_to_id is None:
            raise ValidationError({"assigned_to": "Assign the ticket before changing its status."})
        self.status = new_status
        now = timezone.now()
        if new_status == self.STATUS_COMPLETED:
            self.completed_at = now
        if new_status == self.STATUS_CLOSED:
            self.closed_at = now

    def __str__(self):
        return f"{self.property} - {self.title} ({self.status})"


class MaintenanceTicketComment(models.Model):
    ticket = models.ForeignKey(MaintenanceTicket, on_delete=models.PROTECT, related_name="comments")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="maintenance_ticket_comments",
    )
    body = models.TextField()
    photos = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def clean(self):
        super().clean()
        if not self.body.strip():
            raise ValidationError({"body": "A comment is required."})
        if not isinstance(self.photos, list):
            raise ValidationError({"photos": "Photos must be an array."})

    def __str__(self):
        return f"Comment on {self.ticket_id} by {self.author_id}"


class MaintenanceQuotation(models.Model):
    STATUS_DRAFT = "draft"
    STATUS_SUBMITTED = "submitted"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = (
        (STATUS_DRAFT, "Draft"),
        (STATUS_SUBMITTED, "Submitted"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    )

    ticket = models.ForeignKey(MaintenanceTicket, on_delete=models.PROTECT, related_name="quotations")
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT, related_name="maintenance_quotations")
    description = models.TextField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    valid_until = models.DateField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_maintenance_quotations",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_maintenance_quotations",
        blank=True,
        null=True,
    )
    approved_at = models.DateTimeField(blank=True, null=True)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="users_maintenancequotation_amount_positive",
            ),
        ]

    def clean(self):
        super().clean()
        if self.amount <= 0:
            raise ValidationError({"amount": "Quotation amount must be positive."})
        if self.vendor.branch_id != self.ticket.property.branch_id:
            raise ValidationError({"vendor": "The vendor must belong to the ticket property branch."})
        if self.status == self.STATUS_APPROVED and (
            self.approved_by_id is None or self.approved_at is None
        ):
            raise ValidationError({"approved_by": "Approved quotations require an approver and approval time."})
        if self.status == self.STATUS_REJECTED and not self.rejection_reason.strip():
            raise ValidationError({"rejection_reason": "Rejected quotations require a reason."})

    def __str__(self):
        return f"{self.ticket_id} - {self.vendor} - {self.amount}"


class MaintenanceCostAllocation(models.Model):
    TARGET_LANDLORD = "landlord"
    TARGET_TENANT = "tenant"
    TARGET_CHOICES = (
        (TARGET_LANDLORD, "Landlord"),
        (TARGET_TENANT, "Tenant"),
    )

    quotation = models.ForeignKey(
        MaintenanceQuotation,
        on_delete=models.PROTECT,
        related_name="allocations",
    )
    target = models.CharField(max_length=20, choices=TARGET_CHOICES)
    landlord = models.ForeignKey(
        Landlord,
        on_delete=models.PROTECT,
        related_name="maintenance_cost_allocations",
        blank=True,
        null=True,
    )
    tenant = models.ForeignKey(
        "Tenant",
        on_delete=models.PROTECT,
        related_name="maintenance_cost_allocations",
        blank=True,
        null=True,
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.TextField(blank=True)
    allocated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_maintenance_cost_allocations",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="users_maintenanceallocation_amount_positive",
            ),
        ]

    def clean(self):
        super().clean()
        if self.amount <= 0:
            raise ValidationError({"amount": "Allocated amount must be positive."})
        if self.target == self.TARGET_LANDLORD:
            if self.landlord_id is None or self.tenant_id is not None:
                raise ValidationError({"landlord": "Landlord allocations require only a landlord."})
            if self.landlord_id != self.quotation.ticket.property.landlord_id:
                raise ValidationError(
                    {"landlord": "The landlord must own the ticket property."}
                )
        elif self.target == self.TARGET_TENANT:
            if self.tenant_id is None or self.landlord_id is not None:
                raise ValidationError({"tenant": "Tenant allocations require only a tenant."})
            if self.tenant.branch_id != self.quotation.ticket.property.branch_id:
                raise ValidationError({"tenant": "The tenant must belong to the ticket branch."})
        else:
            raise ValidationError({"target": "This allocation target is not supported."})

    def __str__(self):
        return f"{self.quotation_id} - {self.target} - {self.amount}"


class PropertyExpense(models.Model):
    RECURRENCE_ONE_OFF = "one_off"
    RECURRENCE_MONTHLY = "monthly"
    RECURRENCE_QUARTERLY = "quarterly"
    RECURRENCE_ANNUAL = "annual"
    RECURRENCE_CHOICES = (
        (RECURRENCE_ONE_OFF, "One-off"),
        (RECURRENCE_MONTHLY, "Monthly"),
        (RECURRENCE_QUARTERLY, "Quarterly"),
        (RECURRENCE_ANNUAL, "Annual"),
    )
    STATUS_SUBMITTED = "submitted"
    STATUS_APPROVED = "approved"
    STATUS_PAID = "paid"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = (
        (STATUS_SUBMITTED, "Submitted"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_PAID, "Paid"),
        (STATUS_REJECTED, "Rejected"),
    )

    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name="expenses",
    )
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.PROTECT,
        related_name="expenses",
        blank=True,
        null=True,
    )
    category = models.CharField(max_length=100)
    description = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    recurrence = models.CharField(max_length=20, choices=RECURRENCE_CHOICES, default=RECURRENCE_ONE_OFF)
    effective_from = models.DateField()
    effective_to = models.DateField(blank=True, null=True)
    expense_period = models.DateField(blank=True, null=True)
    receipt_storage_key = models.CharField(max_length=500, blank=True)
    next_due_date = models.DateField(blank=True, null=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_property_expenses",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_property_expenses",
        blank=True,
        null=True,
    )
    approved_at = models.DateTimeField(blank=True, null=True)
    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="paid_property_expenses",
        blank=True,
        null=True,
    )
    paid_at = models.DateTimeField(blank=True, null=True)
    payment_reference = models.CharField(max_length=100, blank=True)
    journal_entry = models.OneToOneField(
        "JournalEntry",
        on_delete=models.PROTECT,
        related_name="property_expense",
        blank=True,
        null=True,
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_SUBMITTED)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-effective_from", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="users_propertyexpense_amount_positive",
            ),
        ]

    def clean(self):
        super().clean()
        if self.amount <= 0:
            raise ValidationError({"amount": "Expense amount must be positive."})
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValidationError({"effective_to": "The expense end date cannot be before its start date."})
        if self.recurrence == self.RECURRENCE_ONE_OFF and self.next_due_date is not None:
            raise ValidationError({"next_due_date": "One-off expenses cannot have a next due date."})
        if self.recurrence != self.RECURRENCE_ONE_OFF and self.next_due_date is None:
            raise ValidationError({"next_due_date": "Recurring expenses require a next due date."})
        if self.status == self.STATUS_PAID and (
            self.paid_by_id is None or self.paid_at is None or not self.payment_reference.strip()
        ):
            raise ValidationError({"payment_reference": "Paid expenses require payout details."})
        if self.vendor_id and self.vendor.branch_id != self.property.branch_id:
            raise ValidationError({"vendor": "The vendor must belong to the property branch."})
        if self.status == self.STATUS_APPROVED and (
            self.approved_by_id is None or self.approved_at is None
        ):
            raise ValidationError({"approved_by": "Approved expenses require an approver and approval time."})
        if self.status == self.STATUS_REJECTED and not self.rejection_reason.strip():
            raise ValidationError({"rejection_reason": "Rejected expenses require a reason."})

    def __str__(self):
        return f"{self.property} - {self.description} - {self.amount}"


class Announcement(models.Model):
    STATUS_DRAFT = "draft"
    STATUS_PUBLISHED = "published"
    STATUS_ARCHIVED = "archived"
    STATUS_CHOICES = (
        (STATUS_DRAFT, "Draft"),
        (STATUS_PUBLISHED, "Published"),
        (STATUS_ARCHIVED, "Archived"),
    )

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="announcements")
    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name="announcements",
        blank=True,
        null=True,
    )
    title = models.CharField(max_length=255)
    body = models.TextField()
    publish_at = models.DateTimeField(blank=True, null=True)
    expires_at = models.DateTimeField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_announcements",
    )
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="published_announcements",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-publish_at", "-created_at", "-id"]
        indexes = [
            models.Index(fields=["branch", "status", "publish_at"]),
            models.Index(fields=["property", "status", "publish_at"]),
        ]

    def clean(self):
        super().clean()
        if self.property_id and self.property.branch_id != self.branch_id:
            raise ValidationError({"property": "The property must belong to the announcement branch."})
        if self.expires_at and self.publish_at and self.expires_at <= self.publish_at:
            raise ValidationError({"expires_at": "The expiry must be after publication."})
        if self.status == self.STATUS_PUBLISHED and (
            self.publish_at is None or self.published_by_id is None
        ):
            raise ValidationError({"published_by": "Published announcements require publication details."})

    def __str__(self):
        return self.title


class Block(models.Model):
    property = models.ForeignKey(Property, on_delete=models.PROTECT, related_name="blocks")
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["property", "name"], name="users_block_property_name_unique")
        ]

    def __str__(self):
        return f"{self.property} - {self.name}"


class Floor(models.Model):
    block = models.ForeignKey(Block, on_delete=models.PROTECT, related_name="floors")
    name = models.CharField(max_length=100)
    level = models.PositiveIntegerField()

    class Meta:
        ordering = ["level", "id"]
        constraints = [
            models.UniqueConstraint(fields=["block", "level"], name="users_floor_block_level_unique")
        ]

    def __str__(self):
        return f"{self.block} - {self.name}"


class PropertyDocument(models.Model):
    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name="documents",
    )
    document_type = models.CharField(max_length=100)
    name = models.CharField(max_length=255)
    storage_key = models.CharField(max_length=500)
    metadata = models.JSONField(default=dict, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_property_documents",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.name


class PropertyInspection(models.Model):
    STATUS_SCHEDULED = "scheduled"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = (
        (STATUS_SCHEDULED, "Scheduled"),
        (STATUS_IN_PROGRESS, "In progress"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_CANCELLED, "Cancelled"),
    )

    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name="inspections",
    )
    unit = models.ForeignKey(
        "Unit",
        on_delete=models.PROTECT,
        related_name="inspections",
        blank=True,
        null=True,
    )
    move_out_notice = models.ForeignKey(
        "MoveOutNotice",
        on_delete=models.PROTECT,
        related_name="inspections",
        blank=True,
        null=True,
    )
    title = models.CharField(max_length=255)
    inspection_type = models.CharField(max_length=100)
    scheduled_for = models.DateTimeField()
    responsible_staff = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="responsible_property_inspections",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_property_inspections",
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_SCHEDULED)
    checklist = models.JSONField(default=list, blank=True)
    photos = models.JSONField(default=list, blank=True)
    actual_move_out_date = models.DateField(blank=True, null=True)
    final_readings = models.JSONField(default=list, blank=True)
    closing_utility_invoice = models.ForeignKey(
        "Invoice",
        on_delete=models.PROTECT,
        related_name="move_out_inspections",
        blank=True,
        null=True,
    )
    damage_items = models.JSONField(default=list, blank=True)
    maintenance_required = models.BooleanField(default=False)
    findings = models.TextField(blank=True)
    recommendations = models.TextField(blank=True)
    completed_at = models.DateTimeField(blank=True, null=True)
    share_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    shared_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["scheduled_for", "id"]
        indexes = [
            models.Index(fields=["property", "scheduled_for"]),
            models.Index(fields=["responsible_staff", "status"]),
        ]

    def clean(self):
        super().clean()
        if self.unit_id and self.unit.property_id != self.property_id:
            raise ValidationError({"unit": "The unit must belong to the inspected property."})
        if not isinstance(self.checklist, list):
            raise ValidationError({"checklist": "Checklist must be an array."})
        if not isinstance(self.photos, list):
            raise ValidationError({"photos": "Photos must be an array."})
        if self.status == self.STATUS_COMPLETED and self.completed_at is None:
            raise ValidationError({"completed_at": "Completed inspections require a completion time."})

    def __str__(self):
        return f"{self.property} - {self.title} ({self.scheduled_for:%Y-%m-%d})"


class Unit(models.Model):
    STATUS_DRAFT = "Draft"
    STATUS_VACANT = "Vacant"
    STATUS_BOOKED = "Booked"
    STATUS_OCCUPIED = "Occupied"
    STATUS_NOTICE_GIVEN = "Notice Given"
    STATUS_DEPOSIT_PENDING = "Deposit Pending"
    STATUS_MAINTENANCE = "Maintenance"
    STATUS_ARCHIVED = "Archived"
    STATUS_CHOICES = (
        (STATUS_DRAFT, "Draft"),
        (STATUS_VACANT, "Vacant"),
        (STATUS_BOOKED, "Booked"),
        (STATUS_OCCUPIED, "Occupied"),
        (STATUS_NOTICE_GIVEN, "Notice Given"),
        (STATUS_DEPOSIT_PENDING, "Deposit Pending"),
        (STATUS_MAINTENANCE, "Maintenance"),
        (STATUS_ARCHIVED, "Archived"),
    )
    ALLOWED_STATUS_TRANSITIONS = {
        STATUS_DRAFT: {STATUS_VACANT, STATUS_ARCHIVED},
        STATUS_VACANT: {STATUS_BOOKED, STATUS_OCCUPIED, STATUS_NOTICE_GIVEN, STATUS_MAINTENANCE, STATUS_ARCHIVED},
        STATUS_BOOKED: {STATUS_VACANT, STATUS_OCCUPIED, STATUS_MAINTENANCE, STATUS_ARCHIVED},
        STATUS_OCCUPIED: {STATUS_NOTICE_GIVEN, STATUS_MAINTENANCE, STATUS_ARCHIVED},
        STATUS_NOTICE_GIVEN: {
            STATUS_VACANT,
            STATUS_OCCUPIED,
            STATUS_DEPOSIT_PENDING,
            STATUS_MAINTENANCE,
            STATUS_ARCHIVED,
        },
        STATUS_DEPOSIT_PENDING: {STATUS_VACANT, STATUS_MAINTENANCE, STATUS_ARCHIVED},
        STATUS_MAINTENANCE: {STATUS_VACANT, STATUS_OCCUPIED, STATUS_ARCHIVED},
        STATUS_ARCHIVED: set(),
    }

    property = models.ForeignKey(Property, on_delete=models.PROTECT, related_name="units")
    unit_type_definition = models.ForeignKey(
        PropertyUnitType,
        on_delete=models.PROTECT,
        related_name="units",
        blank=True,
        null=True,
    )
    floor = models.ForeignKey(
        Floor,
        on_delete=models.PROTECT,
        related_name="units",
        blank=True,
        null=True,
    )
    code = models.CharField(max_length=100)
    unit_type = models.CharField(max_length=100)
    bedrooms = models.PositiveSmallIntegerField(default=0)
    characteristics = models.JSONField(default=dict, blank=True)
    meters = models.JSONField(default=dict, blank=True)
    listing_enabled = models.BooleanField(default=False)
    is_migrated = models.BooleanField(default=False)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["property", "code"],
                name="users_unit_property_code_unique",
            )
        ]

    def clean(self):
        super().clean()
        if (
            self.unit_type_definition_id
            and self.unit_type_definition.property_id != self.property_id
        ):
            raise ValidationError(
                {"unit_type_definition": "The unit type definition must belong to the unit's property."}
            )
        if self.floor_id and self.floor.block.property_id != self.property_id:
            raise ValidationError({"floor": "The floor must belong to the unit's property."})
        if self.listing_enabled and self.status not in {
            self.STATUS_VACANT,
            self.STATUS_NOTICE_GIVEN,
        }:
            raise ValidationError(
                {"listing_enabled": "Only vacant or notice-given units can be listed."}
            )

    def transition_to(self, new_status):
        if new_status not in dict(self.STATUS_CHOICES):
            raise ValidationError({"status": "This unit status is not supported."})
        if new_status == self.status:
            return
        if new_status not in self.ALLOWED_STATUS_TRANSITIONS[self.status]:
            raise ValidationError(
                {"status": f"Units cannot transition from {self.status} to {new_status}."}
            )
        self.status = new_status
        if new_status not in {self.STATUS_VACANT, self.STATUS_NOTICE_GIVEN}:
            self.listing_enabled = False

    def __str__(self):
        return f"{self.property} - {self.code}"


class UnitCharge(models.Model):
    CHARGE_RENT = "rent"
    CHARGE_DEPOSIT = "deposit"
    CHARGE_RECURRING = "recurring"
    CHARGE_TYPE_CHOICES = (
        (CHARGE_RENT, "Rent"),
        (CHARGE_DEPOSIT, "Deposit"),
        (CHARGE_RECURRING, "Recurring"),
    )

    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="charges")
    charge_type = models.CharField(max_length=20, choices=CHARGE_TYPE_CHOICES)
    charge_code = models.CharField(max_length=50, default="default")
    name = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    effective_from = models.DateField()
    effective_to = models.DateField(blank=True, null=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["effective_from", "charge_type", "name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gte=0),
                name="users_unitcharge_amount_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValidationError(
                {"effective_to": "The charge end date cannot be before its start date."}
            )
        if self.effective_to is not None:
            overlapping = UnitCharge.objects.filter(
                unit=self.unit,
                charge_type=self.charge_type,
                charge_code=self.charge_code,
                effective_from__lte=self.effective_to,
            ).filter(
                models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=self.effective_from)
            ).exclude(pk=self.pk)
        else:
            overlapping = UnitCharge.objects.filter(
                unit=self.unit,
                charge_type=self.charge_type,
                charge_code=self.charge_code,
                effective_from__lte=self.effective_from,
            ).filter(
                models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=self.effective_from)
            ).exclude(pk=self.pk)
        if overlapping.exists():
            raise ValidationError(
                {"effective_from": "This charge period overlaps an existing charge of the same type."}
            )

    def __str__(self):
        return f"{self.unit} - {self.name} ({self.effective_from})"


class UtilityConfiguration(models.Model):
    UTILITY_WATER = "water"
    UTILITY_ELECTRICITY = "electricity"
    UTILITY_OTHER = "other"
    UTILITY_CHOICES = (
        (UTILITY_WATER, "Water"),
        (UTILITY_ELECTRICITY, "Electricity"),
        (UTILITY_OTHER, "Other"),
    )
    METHOD_FIXED = "fixed"
    METHOD_METERED = "metered"
    BILLING_METHOD_CHOICES = (
        (METHOD_FIXED, "Fixed"),
        (METHOD_METERED, "Metered"),
    )

    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="utilities")
    utility_type = models.CharField(max_length=30, choices=UTILITY_CHOICES)
    name = models.CharField(max_length=100)
    billing_method = models.CharField(max_length=20, choices=BILLING_METHOD_CHOICES)
    fixed_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    rate_per_unit = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    minimum_charge = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["effective_from", "utility_type", "id"]

    def clean(self):
        super().clean()
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValidationError({"effective_to": "The utility period cannot end before it starts."})
        if self.minimum_charge < 0:
            raise ValidationError({"minimum_charge": "The minimum charge cannot be negative."})
        if self.billing_method == self.METHOD_FIXED:
            if self.fixed_amount is None or self.fixed_amount < 0:
                raise ValidationError({"fixed_amount": "Fixed utilities require a non-negative fixed amount."})
            if self.rate_per_unit is not None:
                raise ValidationError({"rate_per_unit": "Fixed utilities cannot have a per-unit rate."})
        elif self.billing_method == self.METHOD_METERED:
            if self.rate_per_unit is None or self.rate_per_unit < 0:
                raise ValidationError({"rate_per_unit": "Metered utilities require a non-negative per-unit rate."})
            if self.fixed_amount is not None:
                raise ValidationError({"fixed_amount": "Metered utilities cannot have a fixed amount."})
        overlapping = UtilityConfiguration.objects.filter(
            unit=self.unit,
            utility_type=self.utility_type,
            effective_from__lte=self.effective_to or date.max,
        ).filter(
            models.Q(effective_to__isnull=True)
            | models.Q(effective_to__gte=self.effective_from)
        ).exclude(pk=self.pk)
        if overlapping.exists():
            raise ValidationError({"effective_from": "This utility period overlaps an existing configuration."})

    def __str__(self):
        return f"{self.unit} - {self.name} ({self.effective_from})"


class MeterReading(models.Model):
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="meter_readings")
    meter = models.CharField(max_length=100)
    period = models.DateField()
    previous_value = models.DecimalField(max_digits=14, decimal_places=4)
    current_value = models.DecimalField(max_digits=14, decimal_places=4)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_meter_readings",
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    photo_key = models.CharField(max_length=500, blank=True)
    photo_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-period", "-submitted_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["unit", "meter", "period"],
                name="users_meterreading_unit_meter_period_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(previous_value__gte=0)
                & models.Q(current_value__gte=0)
                & models.Q(current_value__gte=models.F("previous_value")),
                name="users_meterreading_values_valid",
            ),
        ]

    def clean(self):
        super().clean()
        if not self.meter.strip():
            raise ValidationError({"meter": "A meter identifier is required."})
        if not self.previous_value.is_finite() or not self.current_value.is_finite():
            raise ValidationError({"current_value": "Meter values must be finite numbers."})
        if self.previous_value < 0 or self.current_value < 0:
            raise ValidationError({"current_value": "Meter values cannot be negative."})
        if self.current_value < self.previous_value:
            raise ValidationError(
                {"current_value": "The current reading cannot be lower than the previous reading."}
            )
        if self.photo_key:
            content_type = self.photo_metadata.get("content_type")
            if content_type not in {"image/jpeg", "image/png", "image/webp"}:
                raise ValidationError(
                    {"photo_metadata": "Meter evidence must be a JPEG, PNG, or WebP image."}
                )
            size_bytes = self.photo_metadata.get("size_bytes")
            if (
                not isinstance(size_bytes, int)
                or isinstance(size_bytes, bool)
                or size_bytes < 0
                or size_bytes > 10 * 1024 * 1024
            ):
                raise ValidationError(
                    {"photo_metadata": "Meter evidence size must be an integer from 0 to 10 MB."}
                )

    def __str__(self):
        return f"{self.unit} - {self.meter} ({self.period})"


class UnitReservation(models.Model):
    STATUS_ACTIVE = "active"
    STATUS_RELEASED = "released"
    STATUS_EXPIRED = "expired"
    STATUS_CHOICES = (
        (STATUS_ACTIVE, "Active"),
        (STATUS_RELEASED, "Released"),
        (STATUS_EXPIRED, "Expired"),
    )

    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="reservations")
    applicant = models.ForeignKey(
        "Tenant",
        on_delete=models.PROTECT,
        related_name="unit_reservations",
    )
    expires_at = models.DateTimeField()
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_ACTIVE,
    )
    listing_enabled_before_reservation = models.BooleanField(default=False)
    reserved_at = models.DateTimeField(auto_now_add=True)
    released_at = models.DateTimeField(blank=True, null=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_unit_reservations",
    )

    class Meta:
        ordering = ["-reserved_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["unit"],
                condition=models.Q(status="active"),
                name="users_unitreservation_one_active_per_unit",
            ),
        ]

    def clean(self):
        super().clean()
        if self.expires_at <= (self.reserved_at or timezone.now()):
            raise ValidationError({"expires_at": "The reservation must expire in the future."})
        if self.status == self.STATUS_ACTIVE and self.released_at is not None:
            raise ValidationError({"released_at": "Active reservations cannot have a release time."})
        if self.applicant_id and self.unit_id:
            if self.applicant.branch_id != self.unit.property.branch_id:
                raise ValidationError(
                    {"applicant": "The applicant must belong to the unit's branch."}
                )
        if self.status != self.STATUS_ACTIVE and self.released_at is None:
            raise ValidationError({"released_at": "Released and expired reservations need a release time."})

    def release(self, status=STATUS_RELEASED, released_at=None):
        if status not in {self.STATUS_RELEASED, self.STATUS_EXPIRED}:
            raise ValidationError({"status": "A reservation can only be released or expired."})
        if self.status != self.STATUS_ACTIVE:
            return
        self.status = status
        self.released_at = released_at or timezone.now()

    def __str__(self):
        return f"{self.unit} reserved for {self.applicant} ({self.status})"


class MeterReadingDraft(models.Model):
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="meter_reading_drafts")
    meter = models.CharField(max_length=100)
    period = models.DateField()
    previous_value = models.DecimalField(max_digits=14, decimal_places=4)
    current_value = models.DecimalField(max_digits=14, decimal_places=4)
    photo_key = models.CharField(max_length=500, blank=True)
    photo_metadata = models.JSONField(default=dict, blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="meter_reading_drafts",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["unit__property_id", "unit__code", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["unit", "meter", "period"],
                name="users_meterreadingdraft_unit_meter_period_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(previous_value__gte=0)
                & models.Q(current_value__gte=models.F("previous_value")),
                name="users_meterreadingdraft_values_valid",
            ),
        ]

    def clean(self):
        super().clean()
        if not self.meter.strip():
            raise ValidationError({"meter": "A meter identifier is required."})
        if not self.previous_value.is_finite() or not self.current_value.is_finite():
            raise ValidationError({"current_value": "Meter values must be finite numbers."})
        if self.previous_value < 0 or self.current_value < self.previous_value:
            raise ValidationError(
                {"current_value": "The current reading cannot be lower than the previous reading."}
            )
        if self.photo_key:
            content_type = self.photo_metadata.get("content_type")
            if content_type not in {"image/jpeg", "image/png", "image/webp"}:
                raise ValidationError(
                    {"photo_metadata": "Meter evidence must be a JPEG, PNG, or WebP image."}
                )
            size_bytes = self.photo_metadata.get("size_bytes")
            if (
                not isinstance(size_bytes, int)
                or isinstance(size_bytes, bool)
                or size_bytes < 1
                or size_bytes > 5 * 1024 * 1024
            ):
                raise ValidationError(
                    {"photo_metadata": "Meter evidence size must be an integer from 1 byte to 5 MB."}
                )


class Tenancy(models.Model):
    TYPE_FIXED_TERM = "fixed_term"
    TYPE_MONTH_TO_MONTH = "month_to_month"
    TENANCY_TYPE_CHOICES = (
        (TYPE_FIXED_TERM, "Fixed term"),
        (TYPE_MONTH_TO_MONTH, "Month to month"),
    )
    STATUS_ACTIVE = "active"
    STATUS_ENDED = "ended"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = (
        (STATUS_ACTIVE, "Active"),
        (STATUS_ENDED, "Ended"),
        (STATUS_CANCELLED, "Cancelled"),
    )

    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="tenancies")
    tenant = models.ForeignKey("Tenant", on_delete=models.PROTECT, related_name="tenancies")
    tenancy_type = models.CharField(max_length=30, choices=TENANCY_TYPE_CHOICES)
    start_date = models.DateField()
    end_date = models.DateField(blank=True, null=True)
    base_water_meter_reading = models.DecimalField(
        max_digits=14,
        decimal_places=4,
        blank=True,
        null=True,
    )
    due_day = models.PositiveSmallIntegerField(default=1)
    grace_period_days = models.PositiveSmallIntegerField(default=0)
    notice_period_days = models.PositiveSmallIntegerField(default=30)
    rent_escalation_terms = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_date", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(base_water_meter_reading__isnull=True)
                    | models.Q(base_water_meter_reading__gte=0)
                ),
                name="users_tenancy_base_water_reading_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.tenancy_type not in dict(self.TENANCY_TYPE_CHOICES):
            raise ValidationError({"tenancy_type": "This tenancy type is not supported."})
        if self.tenancy_type == self.TYPE_FIXED_TERM and self.end_date is None:
            raise ValidationError({"end_date": "Fixed-term tenancies require an end date."})
        if self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "The tenancy end date cannot be before its start date."})
        if self.base_water_meter_reading is not None and (
            not self.base_water_meter_reading.is_finite()
            or self.base_water_meter_reading < 0
        ):
            raise ValidationError(
                {"base_water_meter_reading": "The base water reading must be a finite, non-negative value."}
            )
        if not 1 <= self.due_day <= 31:
            raise ValidationError({"due_day": "The due day must be between 1 and 31."})
        if self.tenant_id and self.unit_id:
            if self.tenant.branch_id != self.unit.property.branch_id:
                raise ValidationError({"tenant": "The tenant must belong to the unit's branch."})
        if not isinstance(self.rent_escalation_terms, dict):
            raise ValidationError({"rent_escalation_terms": "Escalation terms must be an object."})
        if self.status == self.STATUS_ACTIVE:
            periods = Tenancy.objects.filter(
                unit=self.unit,
                status=self.STATUS_ACTIVE,
                start_date__lte=self.end_date or date.max,
            ).filter(
                models.Q(end_date__isnull=True) | models.Q(end_date__gte=self.start_date)
            ).exclude(pk=self.pk)
            if periods.exists():
                raise ValidationError({"unit": "The unit already has an overlapping active tenancy."})

    def __str__(self):
        return f"{self.unit} - {self.tenant} ({self.start_date})"


class ViewingLead(models.Model):
    STATUS_NEW = "new"
    STATUS_VIEWING_BOOKED = "viewing_booked"
    STATUS_APPLIED = "applied"
    STATUS_CONVERTED = "converted"
    STATUS_LOST = "lost"
    STATUS_CHOICES = (
        (STATUS_NEW, "New inquiry"),
        (STATUS_VIEWING_BOOKED, "Viewing booked"),
        (STATUS_APPLIED, "Applied"),
        (STATUS_CONVERTED, "Converted"),
        (STATUS_LOST, "Lost"),
    )

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="viewing_leads")
    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name="viewing_leads",
        blank=True,
        null=True,
    )
    unit = models.ForeignKey(
        Unit,
        on_delete=models.PROTECT,
        related_name="viewing_leads",
        blank=True,
        null=True,
    )
    full_name = models.CharField(max_length=255)
    phone = models.CharField(max_length=30)
    email = models.EmailField(blank=True)
    preference = models.TextField(blank=True)
    budget = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default=STATUS_NEW)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_viewing_leads",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(budget__isnull=True) | models.Q(budget__gte=0),
                name="users_viewinglead_budget_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.property_id and self.property.branch_id != self.branch_id:
            raise ValidationError({"property": "The property must belong to the lead branch."})
        if self.unit_id and (
            self.unit.property.branch_id != self.branch_id
            or (self.property_id and self.unit.property_id != self.property_id)
        ):
            raise ValidationError({"unit": "The unit must belong to the lead property and branch."})


class PropertyViewing(models.Model):
    STATUS_SCHEDULED = "scheduled"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = (
        (STATUS_SCHEDULED, "Scheduled"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_CANCELLED, "Cancelled"),
    )

    lead = models.ForeignKey(ViewingLead, on_delete=models.PROTECT, related_name="viewings")
    scheduled_for = models.DateTimeField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_SCHEDULED)
    notes = models.TextField(blank=True)
    scheduled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="scheduled_property_viewings",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assigned_property_viewings",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["scheduled_for", "id"]

    def clean(self):
        super().clean()
        if self.status not in dict(self.STATUS_CHOICES):
            raise ValidationError({"status": "This viewing status is not supported."})
        if self.assigned_to_id:
            profile = UserProfile.objects.filter(user_id=self.assigned_to_id).first()
            if profile is None or not profile.accessible_branches().filter(pk=self.lead.branch_id).exists():
                raise ValidationError({"assigned_to": "The assignee must have access to the lead branch."})


class InvoiceNumberSequence(models.Model):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="invoice_sequences")
    year = models.PositiveSmallIntegerField()
    next_number = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "year"],
                name="users_invoice_sequence_branch_year_unique",
            ),
        ]


class Invoice(models.Model):
    TYPE_STANDARD = "standard"
    TYPE_MOVE_OUT_UTILITY = "move_out_utility"
    TYPE_CHOICES = (
        (TYPE_STANDARD, "Standard"),
        (TYPE_MOVE_OUT_UTILITY, "Move-out utility"),
    )
    STATUS_DRAFT = "draft"
    STATUS_ISSUED = "issued"
    STATUS_VOID = "void"
    STATUS_CHOICES = (
        (STATUS_DRAFT, "Draft"),
        (STATUS_ISSUED, "Issued"),
        (STATUS_VOID, "Void"),
    )

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="invoices")
    tenancy = models.ForeignKey(Tenancy, on_delete=models.PROTECT, related_name="invoices")
    number = models.CharField(max_length=50, unique=True)
    period_start = models.DateField()
    period_end = models.DateField()
    due_date = models.DateField()
    invoice_type = models.CharField(
        max_length=30,
        choices=TYPE_CHOICES,
        default=TYPE_STANDARD,
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ISSUED)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    issued_at = models.DateTimeField(blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-period_start", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenancy", "period_start", "period_end", "invoice_type"],
                name="users_invoice_tenancy_period_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(total__gte=0),
                name="users_invoice_total_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.period_end < self.period_start:
            raise ValidationError({"period_end": "The invoice period cannot end before it starts."})
        if self.tenancy_id and self.branch_id != self.tenancy.unit.property.branch_id:
            raise ValidationError({"branch": "The invoice branch must match the tenancy branch."})

    def save(self, *args, **kwargs):
        if self._state.adding:
            if self.status == self.STATUS_ISSUED and self.issued_at is None:
                self.issued_at = timezone.now()
            return super().save(*args, **kwargs)
        existing_status = type(self).objects.values_list("status", flat=True).get(pk=self.pk)
        if existing_status != self.STATUS_DRAFT:
            raise ValidationError("Issued invoices are immutable; use a credit note workflow.")
        if self.status == self.STATUS_ISSUED and self.issued_at is None:
            self.issued_at = timezone.now()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if not self._state.adding and self.status != self.STATUS_DRAFT:
            raise ValidationError("Issued invoices cannot be deleted.")
        return super().delete(*args, **kwargs)


class InvoiceWaiverRequest(models.Model):
    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = (
        (STATUS_PENDING, "Pending approval"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    )

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.PROTECT,
        related_name="waiver_requests",
        blank=True,
        null=True,
    )
    unit = models.ForeignKey(
        Unit,
        on_delete=models.PROTECT,
        related_name="invoice_waiver_requests",
    )
    period_start = models.DateField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.TextField()
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="requested_invoice_waivers",
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="decided_invoice_waivers",
        blank=True,
        null=True,
    )
    decided_at = models.DateTimeField(blank=True, null=True)
    decision_reason = models.TextField(blank=True)
    director_notified_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="users_invoice_waiver_amount_positive",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status="pending", decided_by__isnull=True, decided_at__isnull=True)
                    | models.Q(status__in=("approved", "rejected"), decided_by__isnull=False, decided_at__isnull=False)
                ),
                name="users_invoice_waiver_decision_consistent",
            ),
        ]
        indexes = [models.Index(fields=["unit", "period_start"], name="users_waiver_unit_period_idx")]

    def clean(self):
        super().clean()
        if not self.reason.strip():
            raise ValidationError({"reason": "A waiver reason is required."})
        if self.invoice_id and self.unit_id and self.invoice.tenancy.unit_id != self.unit_id:
            raise ValidationError({"invoice": "The waiver invoice must belong to the selected unit."})
        if self.invoice_id and self.invoice.period_start != self.period_start:
            raise ValidationError({"invoice": "The waiver invoice must match the selected billing period."})
        if self.invoice_id and self.invoice.status not in {
            Invoice.STATUS_DRAFT,
            Invoice.STATUS_ISSUED,
        }:
            raise ValidationError({"invoice": "Waivers can only be requested for draft or issued invoices."})
        if not self.unit_id:
            raise ValidationError({"unit": "A unit is required for a waiver request."})
        if self.amount <= 0:
            raise ValidationError({"amount": "Waiver amount must be positive."})

    def save(self, *args, **kwargs):
        if self.invoice_id:
            self.unit_id = self.invoice.tenancy.unit_id
            self.period_start = self.invoice.period_start
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = set(update_fields) | {"unit", "period_start"}
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"Unit {self.unit_id} waiver for {self.period_start} ({self.amount}, {self.status})"


class BillingNotification(models.Model):
    TYPE_CARETAKER_READINGS = "caretaker_readings"
    TYPE_AGENT_DRAFTS = "agent_drafts"
    TYPE_INVOICES_PUBLISHED = "invoices_published"
    TYPE_CHOICES = (
        (TYPE_CARETAKER_READINGS, "Caretaker water readings"),
        (TYPE_AGENT_DRAFTS, "Property officer invoice drafts"),
        (TYPE_INVOICES_PUBLISHED, "Published invoices"),
    )

    property = models.ForeignKey(Property, on_delete=models.PROTECT, related_name="billing_notifications")
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="billing_notifications",
    )
    period_start = models.DateField()
    notification_type = models.CharField(max_length=32, choices=TYPE_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["property", "recipient", "period_start", "notification_type"],
                name="users_billingnotification_recipient_unique",
            ),
        ]


class InvoiceLine(models.Model):
    CATEGORY_BASE_RENT = "base_rent"
    CATEGORY_FIXED_UTILITY = "fixed_utility"
    CATEGORY_METERED_WATER = "metered_water"
    CATEGORY_SECURITY_DEPOSIT = "security_deposit"
    CATEGORY_UTILITY_DEPOSIT = "utility_deposit"
    CATEGORY_LETTING_FEE = "letting_fee"
    CATEGORY_LATE_PENALTY = "late_penalty"
    CATEGORY_OTHER = "other"
    CATEGORY_CHOICES = (
        (CATEGORY_BASE_RENT, "Base rent"),
        (CATEGORY_FIXED_UTILITY, "Fixed utility"),
        (CATEGORY_METERED_WATER, "Metered water"),
        (CATEGORY_SECURITY_DEPOSIT, "Security deposit"),
        (CATEGORY_UTILITY_DEPOSIT, "Utility deposit"),
        (CATEGORY_LETTING_FEE, "Letting fee"),
        (CATEGORY_LATE_PENALTY, "Late penalty"),
        (CATEGORY_OTHER, "Other"),
    )

    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="lines")
    charge_type = models.CharField(max_length=20)
    charge_category = models.CharField(
        max_length=30,
        choices=CATEGORY_CHOICES,
        default=CATEGORY_OTHER,
    )
    description = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gte=0),
                name="users_invoice_line_amount_nonnegative",
            ),
        ]


class Payment(models.Model):
    SOURCE_MANUAL = "manual"
    SOURCE_MPESA = "mpesa"
    SOURCE_BANK = "bank"
    SOURCE_CHEQUE = "cheque"
    SOURCE_CASH = "cash"
    SOURCE_CHOICES = (
        (SOURCE_MANUAL, "Manual"),
        (SOURCE_MPESA, "M-Pesa"),
        (SOURCE_BANK, "Bank"),
        (SOURCE_CHEQUE, "Cheque"),
        (SOURCE_CASH, "Cash"),
    )
    INSTRUMENT_NOT_APPLICABLE = "not_applicable"
    INSTRUMENT_PENDING = "pending"
    INSTRUMENT_CLEARED = "cleared"
    INSTRUMENT_BOUNCED = "bounced"
    INSTRUMENT_COLLECTED = "collected"
    INSTRUMENT_STATUS_CHOICES = (
        (INSTRUMENT_NOT_APPLICABLE, "Not applicable"),
        (INSTRUMENT_PENDING, "Pending clearance"),
        (INSTRUMENT_CLEARED, "Cleared"),
        (INSTRUMENT_BOUNCED, "Bounced"),
        (INSTRUMENT_COLLECTED, "Collected"),
    )
    STATUS_UNMATCHED = "unmatched"
    STATUS_PARTIALLY_ALLOCATED = "partially_allocated"
    STATUS_ALLOCATED = "allocated"
    STATUS_CREDIT = "credit"
    STATUS_CHOICES = (
        (STATUS_UNMATCHED, "Unmatched"),
        (STATUS_PARTIALLY_ALLOCATED, "Partially allocated"),
        (STATUS_ALLOCATED, "Allocated"),
        (STATUS_CREDIT, "Credit"),
    )

    tenant = models.ForeignKey(
        "users.Tenant",
        on_delete=models.PROTECT,
        related_name="payments",
        blank=True,
        null=True,
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reference = models.CharField(max_length=100, unique=True)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES)
    account_reference = models.CharField(max_length=100, blank=True)
    payer_phone = models.CharField(max_length=30, blank=True)
    instrument_status = models.CharField(
        max_length=30,
        choices=INSTRUMENT_STATUS_CHOICES,
        default=INSTRUMENT_NOT_APPLICABLE,
    )
    cheque_number = models.CharField(max_length=100, blank=True)
    cheque_bank = models.CharField(max_length=150, blank=True)
    clearing_date = models.DateField(blank=True, null=True)
    collected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="collected_cash_payments",
        blank=True,
        null=True,
    )
    notes = models.TextField(blank=True)
    received_at = models.DateTimeField()
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default=STATUS_UNMATCHED)
    allocated_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    credit_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="users_payment_amount_positive"),
            models.CheckConstraint(
                condition=models.Q(allocated_amount__gte=0),
                name="users_payment_allocated_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(credit_amount__gte=0),
                name="users_payment_credit_nonnegative",
            ),
        ]


class PaymentAllocation(models.Model):
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="allocations")
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="payment_allocations")
    invoice_line = models.ForeignKey(
        InvoiceLine,
        on_delete=models.PROTECT,
        related_name="payment_allocations",
        blank=True,
        null=True,
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["invoice__due_date", "invoice_id", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="users_payment_allocation_amount_positive",
            ),
        ]


class TenantCredit(models.Model):
    tenant = models.ForeignKey("users.Tenant", on_delete=models.PROTECT, related_name="credits")
    payment = models.OneToOneField(Payment, on_delete=models.PROTECT, related_name="credit")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    remaining_amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="users_tenant_credit_amount_positive"),
            models.CheckConstraint(
                condition=models.Q(remaining_amount__gte=0),
                name="users_tenant_credit_remaining_nonnegative",
            ),
        ]


class Receipt(models.Model):
    payment = models.OneToOneField(Payment, on_delete=models.PROTECT, related_name="receipt")
    number = models.CharField(max_length=50, unique=True)
    tenant = models.ForeignKey("users.Tenant", on_delete=models.PROTECT, related_name="receipts")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2)
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-issued_at", "-id"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Receipts are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Receipts cannot be deleted.")


class DepositAccount(models.Model):
    tenancy = models.OneToOneField(Tenancy, on_delete=models.PROTECT, related_name="deposit_account")
    target_amount = models.DecimalField(max_digits=12, decimal_places=2)
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(target_amount__gte=0),
                name="users_deposit_account_target_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(balance__gte=0),
                name="users_deposit_account_balance_nonnegative",
            ),
        ]


class DepositEntry(models.Model):
    TYPE_RECEIPT = "receipt"
    TYPE_TOP_UP = "top_up"
    TYPE_REFUND = "refund"
    TYPE_DEDUCTION = "deduction"
    TYPE_ADJUSTMENT = "adjustment"
    TYPE_CHOICES = (
        (TYPE_RECEIPT, "Receipt"),
        (TYPE_TOP_UP, "Top-up"),
        (TYPE_REFUND, "Refund"),
        (TYPE_DEDUCTION, "Deduction"),
        (TYPE_ADJUSTMENT, "Adjustment"),
    )
    account = models.ForeignKey(DepositAccount, on_delete=models.PROTECT, related_name="entries")
    entry_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reference = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="deposit_entries",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="users_deposit_entry_amount_positive",
            ),
        ]


class MoveOutNotice(models.Model):
    STATUS_SUBMITTED = "submitted"
    STATUS_ACCEPTED = "accepted"
    STATUS_REJECTED = "rejected"
    STATUS_WITHDRAWN = "withdrawn"
    STATUS_CHOICES = (
        (STATUS_SUBMITTED, "Submitted"),
        (STATUS_ACCEPTED, "Accepted"),
        (STATUS_REJECTED, "Rejected"),
        (STATUS_WITHDRAWN, "Withdrawn"),
    )

    tenancy = models.ForeignKey(Tenancy, on_delete=models.PROTECT, related_name="move_out_notices")
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="move_out_notices",
    )
    proposed_move_out_date = models.DateField()
    previous_tenancy_end_date = models.DateField(blank=True, null=True)
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_SUBMITTED)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reviewed_move_out_notices",
        blank=True,
        null=True,
    )
    reviewed_at = models.DateTimeField(blank=True, null=True)
    review_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenancy"],
                condition=models.Q(status__in=["submitted", "accepted"]),
                name="users_moveoutnotice_one_active_per_tenancy",
            ),
        ]

    def clean(self):
        super().clean()
        if self.proposed_move_out_date < self.tenancy.start_date:
            raise ValidationError(
                {"proposed_move_out_date": "The move-out date cannot precede the tenancy start."}
            )
        if self.status in {self.STATUS_ACCEPTED, self.STATUS_REJECTED} and (
            self.reviewed_by_id is None or self.reviewed_at is None
        ):
            raise ValidationError({"reviewed_by": "Reviewed notices require review details."})


class MoveOutSettlement(models.Model):
    STATUS_AWAITING_APPROVAL = "awaiting_approval"
    STATUS_REJECTED = "rejected"
    STATUS_RECALCULATION_REQUIRED = "recalculation_required"
    STATUS_APPROVED = "approved"
    STATUS_PAID = "paid"
    STATUS_CHOICES = (
        (STATUS_AWAITING_APPROVAL, "Awaiting approval"),
        (STATUS_REJECTED, "Rejected"),
        (STATUS_RECALCULATION_REQUIRED, "Recalculation required"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_PAID, "Paid"),
    )

    tenancy = models.OneToOneField(Tenancy, on_delete=models.PROTECT, related_name="move_out_settlement")
    notice = models.ForeignKey(MoveOutNotice, on_delete=models.PROTECT, related_name="settlements")
    exit_inspection = models.ForeignKey(
        PropertyInspection,
        on_delete=models.PROTECT,
        related_name="move_out_settlements",
    )
    actual_move_out_date = models.DateField()
    final_readings = models.JSONField(default=list, blank=True)
    damage_items = models.JSONField(default=list, blank=True)
    maintenance_required = models.BooleanField(default=False)
    deposit_balance = models.DecimalField(max_digits=12, decimal_places=2)
    arrears_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    utility_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    damages_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    deduction_from_deposit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    refund_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    shortfall_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    invoice_balance_snapshot = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default=STATUS_AWAITING_APPROVAL,
    )
    prepared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="prepared_move_out_settlements",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reviewed_move_out_settlements",
        blank=True,
        null=True,
    )
    reviewed_at = models.DateTimeField(blank=True, null=True)
    approval_hash = models.CharField(max_length=64, blank=True)
    rejection_reason = models.TextField(blank=True)
    payout_reference = models.CharField(max_length=100, blank=True, null=True, unique=True)
    payout_date = models.DateField(blank=True, null=True)
    payout_recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_move_out_payouts",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(deposit_balance__gte=0)
                    & models.Q(arrears_amount__gte=0)
                    & models.Q(utility_amount__gte=0)
                    & models.Q(damages_amount__gte=0)
                    & models.Q(deduction_from_deposit__gte=0)
                    & models.Q(refund_amount__gte=0)
                    & models.Q(shortfall_amount__gte=0)
                ),
                name="users_moveoutsettlement_amounts_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.notice_id and (
            self.notice.tenancy_id != self.tenancy_id
            or self.notice.status != MoveOutNotice.STATUS_ACCEPTED
        ):
            raise ValidationError({"notice": "The settlement requires an accepted notice for its tenancy."})
        if self.exit_inspection_id:
            inspection = self.exit_inspection
            if (
                inspection.unit_id != self.tenancy.unit_id
                or inspection.status != PropertyInspection.STATUS_COMPLETED
                or inspection.inspection_type.lower() not in {"move_out", "exit"}
            ):
                raise ValidationError(
                    {"exit_inspection": "A completed move-out inspection for the tenancy unit is required."}
                )
        if self.actual_move_out_date < self.tenancy.start_date:
            raise ValidationError(
                {"actual_move_out_date": "The move-out date cannot precede the tenancy start."}
            )
        if not isinstance(self.final_readings, list) or not isinstance(self.damage_items, list):
            raise ValidationError(
                {"final_readings": "Settlement readings and damage items must be arrays."}
            )
        if self.status in {self.STATUS_APPROVED, self.STATUS_PAID} and (
            self.reviewed_by_id is None or self.reviewed_at is None
        ):
            raise ValidationError({"reviewed_by": "Approved settlements require review details."})
        if self.status in {self.STATUS_APPROVED, self.STATUS_PAID} and not self.approval_hash:
            raise ValidationError({"approval_hash": "Approved settlements require a verified approval hash."})
        if self.status == self.STATUS_PAID and (
            self.payout_date is None
            or self.payout_recorded_by_id is None
            or (self.refund_amount > 0 and not self.payout_reference)
        ):
            raise ValidationError({"payout_reference": "Paid settlements require a payout date and recorder; refunds also require a reference."})


class MoveOutRefundInvoice(models.Model):
    STATUS_ISSUED = "issued"
    STATUS_PAID = "paid"
    STATUS_VOID = "void"
    STATUS_CHOICES = (
            (STATUS_ISSUED, "Issued"),
            (STATUS_PAID, "Paid"),
            (STATUS_VOID, "Void"),
    )

    settlement = models.ForeignKey(
            MoveOutSettlement,
            on_delete=models.PROTECT,
            related_name="refund_invoices",
    )
    number = models.CharField(max_length=50, unique=True)
    revision = models.PositiveSmallIntegerField(default=1)
    refund_amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_ISSUED)
    issued_at = models.DateTimeField()
    issued_by = models.ForeignKey(
            settings.AUTH_USER_MODEL,
            on_delete=models.PROTECT,
            related_name="issued_move_out_refund_invoices",
    )
    payout_reference = models.CharField(max_length=100, blank=True)
    payout_date = models.DateField(blank=True, null=True)
    paid_by = models.ForeignKey(
            settings.AUTH_USER_MODEL,
            on_delete=models.PROTECT,
            related_name="paid_move_out_refund_invoices",
            blank=True,
            null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
            ordering = ["-issued_at", "-id"]
            constraints = [
                models.UniqueConstraint(
                    fields=["settlement", "revision"],
                    name="users_moveoutrefund_settlement_revision_unique",
                ),
                models.CheckConstraint(
                    condition=models.Q(refund_amount__gt=0),
                    name="users_moveoutrefund_amount_positive",
                ),
            ]


class BankStatementImport(models.Model):
    STATUS_IMPORTED = "imported"
    STATUS_REVIEWED = "reviewed"
    STATUS_CHOICES = (
        (STATUS_IMPORTED, "Imported"),
        (STATUS_REVIEWED, "Reviewed"),
    )

    filename = models.CharField(max_length=255)
    file_format = models.CharField(max_length=10)
    imported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="bank_statement_imports",
    )
    imported_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_IMPORTED)
    total_rows = models.PositiveIntegerField(default=0)
    valid_rows = models.PositiveIntegerField(default=0)
    invalid_rows = models.PositiveIntegerField(default=0)


class BankStatementRow(models.Model):
    STATUS_IMPORTED = "imported"
    STATUS_INVALID = "invalid"
    STATUS_MATCHED = "matched"
    STATUS_REVIEW = "review"
    STATUS_CHOICES = (
        (STATUS_IMPORTED, "Imported"),
        (STATUS_INVALID, "Invalid"),
        (STATUS_MATCHED, "Matched"),
        (STATUS_REVIEW, "Review"),
    )

    statement = models.ForeignKey(
        BankStatementImport,
        on_delete=models.PROTECT,
        related_name="rows",
    )
    row_number = models.PositiveIntegerField()
    transaction_date = models.DateField(blank=True, null=True)
    reference = models.CharField(max_length=100, blank=True)
    account_reference = models.CharField(max_length=100, blank=True)
    payer_phone = models.CharField(max_length=30, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    raw_data = models.JSONField(default=dict)
    validation_error = models.TextField(blank=True)
    suggestions = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_IMPORTED)
    payment = models.OneToOneField(
        Payment,
        on_delete=models.PROTECT,
        related_name="bank_statement_row",
        blank=True,
        null=True,
    )

    class Meta:
        ordering = ["row_number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["statement", "row_number"],
                name="users_bank_statement_row_number_unique",
            ),
        ]


class MpesaCallback(models.Model):
    STATUS_RECEIVED = "received"
    STATUS_PROCESSED = "processed"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = (
        (STATUS_RECEIVED, "Received"),
        (STATUS_PROCESSED, "Processed"),
        (STATUS_FAILED, "Failed"),
    )

    transaction_code = models.CharField(max_length=100, unique=True, null=True, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    payer_phone = models.CharField(max_length=30, blank=True)
    account_reference = models.CharField(max_length=100, blank=True)
    transaction_time = models.CharField(max_length=30, blank=True)
    raw_payload = models.JSONField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_RECEIVED)
    failure_reason = models.TextField(blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ["-received_at", "-id"]

    def clean(self):
        super().clean()
        if self.amount is not None and self.amount < 0:
            raise ValidationError({"amount": "Callback amount cannot be negative."})


class ArrearsPolicy(models.Model):
    branch = models.OneToOneField(Branch, on_delete=models.PROTECT, related_name="arrears_policy")
    grace_days = models.PositiveSmallIntegerField(default=0)
    penalty_type = models.CharField(
        max_length=12,
        choices=(("percentage", "Percentage"), ("flat", "Flat fee")),
        default="percentage",
    )
    penalty_rate = models.DecimalField(max_digits=7, decimal_places=4, default=0)
    penalty_flat_fee = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    reminder_after_days = models.PositiveSmallIntegerField(default=7)
    demand_after_days = models.PositiveSmallIntegerField(default=30)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        super().clean()
        if self.penalty_type not in {"percentage", "flat"}:
            raise ValidationError({"penalty_type": "Choose percentage or flat fee."})
        if self.penalty_rate < 0 or self.penalty_rate > 100:
            raise ValidationError({"penalty_rate": "Penalty rate must be between 0 and 100."})
        if self.penalty_flat_fee < 0:
            raise ValidationError({"penalty_flat_fee": "Penalty flat fee cannot be negative."})


class ArrearsWaiver(models.Model):
    tenancy = models.ForeignKey(Tenancy, on_delete=models.PROTECT, related_name="arrears_waivers")
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="arrears_waivers")
    invoice_waiver_request = models.OneToOneField(
        "InvoiceWaiverRequest",
        on_delete=models.PROTECT,
        related_name="ledger_waiver",
        blank=True,
        null=True,
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.TextField()
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_arrears_waivers",
    )
    approved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="users_waiver_amount_positive"),
        ]

    def clean(self):
        super().clean()
        if self.invoice_id and self.tenancy_id != self.invoice.tenancy_id:
            raise ValidationError({"invoice": "The waiver invoice must belong to the tenancy."})
        if not self.reason.strip():
            raise ValidationError({"reason": "A waiver reason is required."})


class ArrearsReminder(models.Model):
    CHANNEL_SMS = "sms"
    CHANNEL_WHATSAPP = "whatsapp"
    CHANNEL_CHOICES = (
        (CHANNEL_SMS, "SMS"),
        (CHANNEL_WHATSAPP, "WhatsApp"),
    )
    STAGE_BEFORE_DUE = "before_due"
    STAGE_DUE_TODAY = "due_today"
    STAGE_OVERDUE_1_30 = "overdue_1_30"
    STAGE_OVERDUE_31_60 = "overdue_31_60"
    STAGE_OVERDUE_61_90 = "overdue_61_90"
    STAGE_OVERDUE_90_PLUS = "overdue_90_plus"
    STAGE_CHOICES = (
        (STAGE_BEFORE_DUE, "Three days before due"),
        (STAGE_DUE_TODAY, "Due today"),
        (STAGE_OVERDUE_1_30, "Overdue 1-30 days"),
        (STAGE_OVERDUE_31_60, "Overdue 31-60 days"),
        (STAGE_OVERDUE_61_90, "Overdue 61-90 days"),
        (STAGE_OVERDUE_90_PLUS, "Overdue 90+ days"),
    )
    STATUS_PLANNED = "planned"
    STATUS_SUPERSEDED = "superseded"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = (
        (STATUS_PLANNED, "Planned; provider not dispatched"),
        (STATUS_SUPERSEDED, "Superseded by a later occurrence"),
        (STATUS_CANCELLED, "Cancelled because balance is no longer due"),
    )

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.PROTECT,
        related_name="reminders",
    )
    tenancy = models.ForeignKey(
        Tenancy,
        on_delete=models.PROTECT,
        related_name="arrears_reminders",
    )
    channel = models.CharField(max_length=16, choices=CHANNEL_CHOICES)
    stage = models.CharField(
        max_length=20,
        choices=STAGE_CHOICES,
        default=STAGE_OVERDUE_1_30,
    )
    scheduled_for = models.DateField()
    amount_due = models.DecimalField(max_digits=12, decimal_places=2)
    message = models.TextField(blank=True)
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default=STATUS_PLANNED,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["scheduled_for", "invoice_id", "channel"]
        constraints = [
            models.UniqueConstraint(
                fields=["invoice", "channel", "scheduled_for"],
                name="users_arrears_reminder_invoice_channel_date_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(amount_due__gte=0),
                name="users_arrears_reminder_amount_nonnegative",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "scheduled_for"]),
            models.Index(fields=["tenancy", "scheduled_for"]),
        ]

    def clean(self):
        super().clean()
        if self.invoice_id and self.tenancy_id != self.invoice.tenancy_id:
            raise ValidationError({"invoice": "The reminder invoice must belong to the tenancy."})


class DemandLetter(models.Model):
    tenancy = models.ForeignKey(Tenancy, on_delete=models.PROTECT, related_name="demand_letters")
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="demand_letters")
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="issued_demand_letters",
    )
    issued_on = models.DateField()
    due_on = models.DateField()
    arrears_amount = models.DecimalField(max_digits=12, decimal_places=2)
    reference = models.CharField(max_length=80, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-issued_on", "-id"]

    def clean(self):
        super().clean()
        if self.due_on < self.issued_on:
            raise ValidationError({"due_on": "The demand due date cannot precede its issue date."})
        if self.invoice_id and self.tenancy_id != self.invoice.tenancy_id:
            raise ValidationError({"invoice": "The demand invoice must belong to the tenancy."})


class ArrearsPaymentPlan(models.Model):
    STATUS_ACTIVE = "active"
    STATUS_COMPLETED = "completed"
    STATUS_DEFAULTED = "defaulted"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = (
        (STATUS_ACTIVE, "Active"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_DEFAULTED, "Defaulted"),
        (STATUS_CANCELLED, "Cancelled"),
    )

    tenancy = models.ForeignKey(Tenancy, on_delete=models.PROTECT, related_name="payment_plans")
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    instalment_amount = models.DecimalField(max_digits=12, decimal_places=2)
    start_date = models.DateField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    reason = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_payment_plans",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        super().clean()
        if self.total_amount <= 0:
            raise ValidationError({"total_amount": "The plan total must be positive."})
        if self.instalment_amount <= 0:
            raise ValidationError({"instalment_amount": "The instalment amount must be positive."})
        if not self.reason.strip():
            raise ValidationError({"reason": "A payment plan reason is required."})


class ArrearsPaymentPlanInstalment(models.Model):
    STATUS_DUE = "due"
    STATUS_PAID = "paid"
    STATUS_MISSED = "missed"
    STATUS_CHOICES = (
        (STATUS_DUE, "Due"),
        (STATUS_PAID, "Paid"),
        (STATUS_MISSED, "Missed"),
    )

    plan = models.ForeignKey(
        ArrearsPaymentPlan,
        on_delete=models.PROTECT,
        related_name="instalments",
    )
    sequence = models.PositiveIntegerField()
    due_date = models.DateField()
    amount_due = models.DecimalField(max_digits=12, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    paid_at = models.DateTimeField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DUE)
    missed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ["sequence"]
        constraints = [
            models.UniqueConstraint(fields=["plan", "sequence"], name="users_plan_instalment_sequence_unique"),
            models.CheckConstraint(condition=models.Q(amount_due__gt=0), name="users_plan_instalment_due_positive"),
            models.CheckConstraint(
                condition=models.Q(amount_paid__gte=0) & models.Q(amount_paid__lte=models.F("amount_due")),
                name="users_plan_instalment_paid_valid",
            ),
        ]

    def clean(self):
        super().clean()
        if self.amount_due <= 0:
            raise ValidationError({"amount_due": "The instalment amount must be positive."})
        if self.amount_paid < 0 or self.amount_paid > self.amount_due:
            raise ValidationError({"amount_paid": "Paid amount must be between zero and the amount due."})


class MoveInPackage(models.Model):
    HANDOVER_STATUS_PENDING = "pending"
    HANDOVER_STATUS_SUBMITTED = "submitted"
    HANDOVER_STATUS_CONFIRMED = "confirmed"
    HANDOVER_STATUS_LEGACY = "legacy"
    HANDOVER_STATUS_CHOICES = (
        (HANDOVER_STATUS_PENDING, "Pending caretaker handover"),
        (HANDOVER_STATUS_SUBMITTED, "Awaiting Property Officer confirmation"),
        (HANDOVER_STATUS_CONFIRMED, "Confirmed"),
        (HANDOVER_STATUS_LEGACY, "Legacy package"),
    )

    tenancy = models.OneToOneField(
        Tenancy,
        on_delete=models.PROTECT,
        related_name="move_in_package",
    )
    assigned_caretaker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="assigned_move_in_handovers",
        blank=True,
        null=True,
    )
    caretaker_notification_queued_at = models.DateTimeField(blank=True, null=True)
    caretaker_notification_error = models.CharField(max_length=500, blank=True)
    agreement_reference = models.CharField(max_length=100, unique=True)
    handover_status = models.CharField(
        max_length=20,
        choices=HANDOVER_STATUS_CHOICES,
        default=HANDOVER_STATUS_PENDING,
    )
    keys_issued = models.PositiveSmallIntegerField(blank=True, null=True)
    handover_inventory = models.JSONField(default=list, blank=True)
    condition_checklist = models.JSONField(default=list, blank=True)
    initial_meter_readings = models.JSONField(default=list, blank=True)
    handover_photos = models.JSONField(default=list, blank=True)
    handover_submitted_at = models.DateTimeField(blank=True, null=True)
    handover_submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_move_in_handovers",
        blank=True,
        null=True,
    )
    handover_confirmed_at = models.DateTimeField(blank=True, null=True)
    handover_confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="confirmed_move_in_handovers",
        blank=True,
        null=True,
    )
    generated_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.agreement_reference


class MoveInCharge(models.Model):
    CHARGE_RENT = "rent"
    CHARGE_DEPOSIT = "deposit"
    CHARGE_RECURRING = "recurring"
    CHARGE_FEE = "fee"
    CHARGE_TYPE_CHOICES = (
        (CHARGE_RENT, "Rent"),
        (CHARGE_DEPOSIT, "Deposit"),
        (CHARGE_RECURRING, "Recurring"),
        (CHARGE_FEE, "Fee"),
    )

    package = models.ForeignKey(
        MoveInPackage,
        on_delete=models.PROTECT,
        related_name="charges",
    )
    charge_type = models.CharField(max_length=20, choices=CHARGE_TYPE_CHOICES)
    description = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    calculation = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["charge_type", "description", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gte=0),
                name="users_moveincharge_amount_nonnegative",
            ),
        ]

    def __str__(self):
        return f"{self.package} - {self.description}"


class MoveInChecklistItem(models.Model):
    STATUS_PENDING = "pending"
    STATUS_COMPLETED = "completed"
    STATUS_WAIVED = "waived"
    CARETAKER_HANDOVER_ITEM_TITLES = (
        "Record opening meter readings",
        "Inspect and document unit condition",
        "Hand over keys and access devices",
    )
    STATUS_CHOICES = (
        (STATUS_PENDING, "Pending"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_WAIVED, "Waived"),
    )

    package = models.ForeignKey(
        MoveInPackage,
        on_delete=models.PROTECT,
        related_name="checklist_items",
    )
    title = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    notes = models.TextField(blank=True)
    completed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.package} - {self.title}"


class TenantActivationChallenge(models.Model):
    tenant = models.ForeignKey(
        "Tenant",
        on_delete=models.PROTECT,
        related_name="activation_challenges",
    )
    existing_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="tenant_account_link_challenges",
        blank=True,
        null=True,
    )
    token_hash = models.CharField(max_length=128, unique=True)
    code_hash = models.CharField(max_length=64, unique=True, blank=True, null=True)
    phone_verification_required = models.BooleanField(default=False)
    unit = models.ForeignKey(
        "Unit",
        on_delete=models.PROTECT,
        related_name="activation_challenges",
        blank=True,
        null=True,
    )
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(blank=True, null=True)
    failed_attempts = models.PositiveSmallIntegerField(default=0)
    email_sent_at = models.DateTimeField(blank=True, null=True)
    email_delivery_error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_usable(self):
        return self.used_at is None and self.expires_at > timezone.now()


class MoveInSettlement(models.Model):
    STATUS_PAYMENT_PENDING = "payment_pending"
    STATUS_PARTIAL = "partial"
    STATUS_BOOKED = "booked"
    STATUS_PAID = "paid"
    STATUS_MOVE_IN_PENDING = "move_in_pending"
    STATUS_ACTIVE = "active"
    STATUS_RESERVED = "reserved"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = (
        (STATUS_PAYMENT_PENDING, "Payment pending"),
        (STATUS_PARTIAL, "Partial"),
        (STATUS_BOOKED, "Booked"),
        (STATUS_PAID, "Paid"),
        (STATUS_MOVE_IN_PENDING, "Move-in pending"),
        (STATUS_ACTIVE, "Active"),
        (STATUS_RESERVED, "Reserved"),
        (STATUS_CANCELLED, "Cancelled"),
    )
    OPEN_STATUSES = (
        STATUS_PAYMENT_PENDING,
        STATUS_PARTIAL,
        STATUS_BOOKED,
        STATUS_PAID,
        STATUS_MOVE_IN_PENDING,
        STATUS_RESERVED,
    )

    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="move_in_settlements")
    tenant = models.ForeignKey(
        "Tenant",
        on_delete=models.PROTECT,
        related_name="move_in_settlements",
        blank=True,
        null=True,
    )
    tenant_name = models.CharField(max_length=255)
    tenant_email = models.EmailField()
    tenant_phone = models.CharField(max_length=12)
    tenant_type = models.CharField(
        max_length=20,
        choices=(("individual", "Individual"), ("company", "Company")),
        default="individual",
    )
    national_id_or_passport = models.CharField(max_length=100, blank=True)
    company_registration_number = models.CharField(max_length=100, blank=True)
    contact_person = models.CharField(max_length=255, blank=True)
    kra_pin = models.CharField(max_length=20, blank=True)
    occupation = models.CharField(max_length=150, blank=True)
    employer = models.CharField(max_length=255, blank=True)
    next_of_kin_name = models.CharField(max_length=255, blank=True)
    next_of_kin_phone = models.CharField(max_length=12, blank=True)
    next_of_kin_relationship = models.CharField(max_length=100, blank=True)
    move_in_letting_fee = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    whatsapp_opt_in = models.BooleanField(default=False)
    tenancy_type = models.CharField(
        max_length=30,
        choices=Tenancy.TENANCY_TYPE_CHOICES,
        default=Tenancy.TYPE_MONTH_TO_MONTH,
    )
    tenancy_end_date = models.DateField(blank=True, null=True)
    tenancy_due_day = models.PositiveSmallIntegerField(blank=True, null=True)
    deposit_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    rent_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    garbage_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    water_deposit_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    utility_deposit_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    utility_deposits = models.JSONField(default=list, blank=True)
    utility_charges = models.JSONField(default=list, blank=True)
    total_required = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_paid = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    deposit_paid_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    outstanding_balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    expected_move_in_date = models.DateField()
    status = models.CharField(
        max_length=24,
        choices=STATUS_CHOICES,
        default=STATUS_PAYMENT_PENDING,
    )
    activation_override = models.BooleanField(default=False)
    cancellation_reason = models.TextField(blank=True)
    cancelled_at = models.DateTimeField(blank=True, null=True)
    booked_at = models.DateTimeField(blank=True, null=True)
    activated_at = models.DateTimeField(blank=True, null=True)
    activation_email_sent_at = models.DateTimeField(blank=True, null=True)
    activation_email_error = models.TextField(blank=True)
    activation_sms_queued_at = models.DateTimeField(blank=True, null=True)
    activation_sms_error = models.TextField(blank=True)
    tenant_link_sms_queued_at = models.DateTimeField(blank=True, null=True)
    tenant_link_sms_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["unit", "status"])]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(deposit_amount__gte=0)
                    & models.Q(rent_amount__gte=0)
                    & models.Q(garbage_amount__gte=0)
                    & models.Q(water_deposit_amount__gte=0)
                    & models.Q(utility_deposit_amount__gte=0)
                    & models.Q(total_required__gte=0)
                    & models.Q(total_paid__gte=0)
                    & models.Q(deposit_paid_amount__gte=0)
                    & models.Q(outstanding_balance__gte=0)
                ),
                name="users_moveinsettlement_amounts_nonnegative",
            ),
            models.UniqueConstraint(
                fields=["unit"],
                condition=models.Q(
                    status__in=(
                        "payment_pending",
                        "partial",
                        "booked",
                        "paid",
                        "move_in_pending",
                        "reserved",
                    )
                ),
                name="users_moveinsettlement_one_open_per_unit",
            ),
        ]

    def clean(self):
        super().clean()
        if self.tenant_type not in dict(Tenant.TENANT_TYPE_CHOICES):
            raise ValidationError({"tenant_type": "This tenant type is not supported."})
        if self.tenancy_type not in dict(Tenancy.TENANCY_TYPE_CHOICES):
            raise ValidationError({"tenancy_type": "This tenancy type is not supported."})
        if self.tenancy_type == Tenancy.TYPE_FIXED_TERM and self.tenancy_end_date is None:
            raise ValidationError({"tenancy_end_date": "Fixed-term tenancies require an end date."})
        if self.tenancy_end_date and self.tenancy_end_date < self.expected_move_in_date:
            raise ValidationError({"tenancy_end_date": "The tenancy end date cannot be before its start date."})
        if self.tenancy_due_day is not None and not 1 <= self.tenancy_due_day <= 31:
            raise ValidationError({"tenancy_due_day": "The rent due day must be between 1 and 31."})
        if not isinstance(self.utility_deposits, list) or any(
            not isinstance(deposit, dict)
            or not isinstance(deposit.get("name"), str)
            or not deposit["name"].strip()
            or not isinstance(deposit.get("amount"), (int, float, str))
            for deposit in self.utility_deposits
        ):
            raise ValidationError({"utility_deposits": "Utility deposits must be a list of named amounts."})
        if not isinstance(self.utility_charges, list) or any(
            not isinstance(charge, dict)
            or not isinstance(charge.get("name"), str)
            or not charge["name"].strip()
            or not isinstance(charge.get("amount"), (int, float, str))
            for charge in self.utility_charges
        ):
            raise ValidationError({"utility_charges": "Utility charges must be a list of named amounts."})
        if self.unit_id and self.tenant_id and self.unit.property.branch_id != self.tenant.branch_id:
            raise ValidationError({"tenant": "The tenant and unit must belong to the same branch."})
        if self.total_paid > self.total_required:
            raise ValidationError({"total_paid": "Payments cannot exceed the move-in total."})
        if self.deposit_paid_amount > self.deposit_total:
            raise ValidationError({"deposit_paid_amount": "Deposit payments cannot exceed the configured deposits."})

    @property
    def deposit_total(self):
        return self.deposit_amount + self.water_deposit_amount + self.utility_deposit_amount


class MoveInPayment(models.Model):
    METHOD_MANUAL = "manual"
    METHOD_STK_PUSH = "stk_push"
    METHOD_OFFICER_CONFIRMATION = "officer_confirmation"
    METHOD_CHOICES = (
        (METHOD_MANUAL, "Manual"),
        (METHOD_STK_PUSH, "STK push"),
        (METHOD_OFFICER_CONFIRMATION, "Property officer payment confirmation"),
    )
    CHANNEL_MPESA = "mpesa"
    CHANNEL_BANK_TRANSFER = "bank_transfer"
    CHANNEL_CASH = "cash"
    CHANNEL_CHOICES = (
        (CHANNEL_MPESA, "M-Pesa"),
        (CHANNEL_BANK_TRANSFER, "Bank transfer"),
        (CHANNEL_CASH, "Cash"),
    )
    STATUS_PENDING = "pending"
    STATUS_SUCCESS = "success"
    STATUS_FAILED = "failed"
    STATUS_NEEDS_REVIEW = "needs_review"
    STATUS_CHOICES = (
        (STATUS_PENDING, "Pending"),
        (STATUS_SUCCESS, "Success"),
        (STATUS_FAILED, "Failed"),
        (STATUS_NEEDS_REVIEW, "Needs review"),
    )

    settlement = models.ForeignKey(
        MoveInSettlement,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=20, choices=METHOD_CHOICES)
    payment_channel = models.CharField(max_length=20, choices=CHANNEL_CHOICES, blank=True)
    transaction_reference = models.CharField(max_length=100, blank=True)
    payment_date = models.DateField(blank=True, null=True)
    mpesa_reference = models.CharField(max_length=100, blank=True)
    checkout_request_id = models.CharField(max_length=100, blank=True, null=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="move_in_payments_recorded",
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_SUCCESS)
    result_description = models.TextField(blank=True)
    processed_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["settlement", "created_at"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="users_moveinpayment_amount_positive",
            ),
            models.UniqueConstraint(
                fields=["checkout_request_id"],
                condition=models.Q(checkout_request_id__isnull=False),
                name="users_moveinpayment_checkout_unique",
            ),
        ]


class MoveInPaymentAllocation(models.Model):
    payment = models.ForeignKey(
        MoveInPayment,
        on_delete=models.PROTECT,
        related_name="charge_allocations",
    )
    charge_category = models.CharField(max_length=30, choices=InvoiceLine.CATEGORY_CHOICES)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    description = models.CharField(max_length=255, blank=True)
    etims_invoice_reference = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="users_movein_payment_allocation_positive",
            ),
            models.UniqueConstraint(
                fields=["payment", "charge_category", "description"],
                name="users_movein_payment_category_description_unique",
            ),
        ]


class Tenant(models.Model):
    INDIVIDUAL = "individual"
    COMPANY = "company"
    TENANT_TYPE_CHOICES = (
        (INDIVIDUAL, "Individual"),
        (COMPANY, "Company"),
    )

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="tenants")
    tenant_type = models.CharField(max_length=20, choices=TENANT_TYPE_CHOICES)
    name = models.CharField(max_length=255)
    company_registration_number = models.CharField(max_length=100, blank=True)
    contact_person = models.CharField(max_length=255, blank=True)
    national_id_or_passport = models.CharField(max_length=100, blank=True)
    is_provisional = models.BooleanField(default=False)
    kra_pin = models.CharField(max_length=20, blank=True)
    occupation = models.CharField(max_length=150, blank=True)
    employer = models.CharField(max_length=255, blank=True)
    next_of_kin_name = models.CharField(max_length=255, blank=True)
    next_of_kin_phone = models.CharField(max_length=12, blank=True)
    next_of_kin_relationship = models.CharField(max_length=100, blank=True)
    phone = models.CharField(
        max_length=12,
        validators=[
            RegexValidator(
                r"^254[17]\d{8}$",
                "Use international format 2547XXXXXXXX or 2541XXXXXXXX.",
            )
        ],
    )
    phone_verified_at = models.DateTimeField(blank=True, null=True)
    whatsapp_opted_in_at = models.DateTimeField(blank=True, null=True)
    email = models.EmailField(blank=True)
    is_blacklisted = models.BooleanField(default=False)
    blacklist_reason = models.TextField(blank=True)
    portal_user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="tenant_record",
        blank=True,
        null=True,
    )
    portal_access_ended_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "tenant_type", "national_id_or_passport"],
                condition=~models.Q(national_id_or_passport=""),
                name="users_tenant_branch_identity_unique",
            ),
            models.UniqueConstraint(
                fields=["branch", "company_registration_number"],
                condition=~models.Q(company_registration_number=""),
                name="users_tenant_branch_company_registration_unique",
            ),
        ]

    def clean(self):
        super().clean()
        if self.tenant_type == self.COMPANY:
            if not self.company_registration_number:
                raise ValidationError(
                    {"company_registration_number": "Company tenants require a registration number."}
                )
            if not self.contact_person:
                raise ValidationError(
                    {"contact_person": "Company tenants require a contact person."}
                )
        elif (
            self.tenant_type == self.INDIVIDUAL
            and not self.national_id_or_passport
            and not self.is_provisional
        ):
            raise ValidationError(
                {"national_id_or_passport": "Individual tenants require an ID or passport number."}
            )
        if self.is_blacklisted and not self.blacklist_reason:
            raise ValidationError(
                {"blacklist_reason": "A reason is required when a tenant is blacklisted."}
            )

    def __str__(self):
        return self.name


class TenantBlacklistReview(models.Model):
    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = (
        (STATUS_PENDING, "Pending review"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    )

    tenant = models.ForeignKey(
        Tenant,
        on_delete=models.PROTECT,
        related_name="blacklist_reviews",
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="tenant_blacklist_reviews_requested",
    )
    reason = models.TextField()
    evidence_summary = models.TextField()
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="tenant_blacklist_reviews_decided",
        blank=True,
        null=True,
    )
    reviewed_at = models.DateTimeField(blank=True, null=True)
    decision_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant"],
                condition=models.Q(status="pending"),
                name="users_tenant_blacklist_one_pending",
            )
        ]

    def clean(self):
        super().clean()
        if not self.reason.strip():
            raise ValidationError({"reason": "A reason is required."})
        if not self.evidence_summary.strip():
            raise ValidationError({"evidence_summary": "An evidence summary is required."})
        if self.status == self.STATUS_PENDING:
            if self.reviewed_by_id or self.reviewed_at:
                raise ValidationError(
                    {"reviewed_by": "Pending reviews cannot contain decision details."}
                )
        elif not self.reviewed_by_id or not self.reviewed_at:
            raise ValidationError(
                {"reviewed_by": "Decided reviews require reviewer and timestamp details."}
            )
        if self.reviewed_by_id == self.requested_by_id:
            raise ValidationError(
                {"reviewed_by": "The requester cannot review their own blacklist request."}
            )
        if self.status == self.STATUS_REJECTED and not self.decision_reason.strip():
            raise ValidationError(
                {"decision_reason": "A reason is required when rejecting a request."}
            )

    def __str__(self):
        return f"Blacklist review for {self.tenant}"


class TenantDocument(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, related_name="documents")
    document_type = models.CharField(max_length=100)
    name = models.CharField(max_length=255)
    storage_key = models.CharField(max_length=500)
    metadata = models.JSONField(default=dict, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_tenant_documents",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.name


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    name = models.CharField(max_length=255)
    phone = models.CharField(
        max_length=12,
        blank=True,
        validators=[
            RegexValidator(
                r"^254[17]\d{8}$",
                "Use international format 2547XXXXXXXX or 2541XXXXXXXX.",
            )
        ],
    )
    id_or_registration_number = models.CharField(max_length=100, blank=True)
    kra_pin = models.CharField(max_length=20, blank=True)
    branches = models.ManyToManyField(Branch, related_name="user_profiles", blank=True)
    active_caretaker_property = models.ForeignKey(
        Property,
        on_delete=models.SET_NULL,
        related_name="active_caretaker_profiles",
        blank=True,
        null=True,
    )
    active_property = models.ForeignKey(
        Property,
        on_delete=models.SET_NULL,
        related_name="active_user_profiles",
        blank=True,
        null=True,
    )
    totp_secret_encrypted = models.BinaryField(blank=True, null=True)
    totp_enabled = models.BooleanField(default=False)
    totp_last_used_counter = models.BigIntegerField(blank=True, null=True)
    totp_recovery_codes = models.JSONField(default=list, blank=True)
    failed_login_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(blank=True, null=True)
    onboarding_completed = models.BooleanField(default=False)
    tutorial_completed = models.BooleanField(default=False)

    class Meta:
        ordering = ["name", "user__email"]
        permissions = [
            ("manage_branch_assignments", "Can manage user branch assignments"),
        ]
        constraints = [
            models.UniqueConstraint(
                Lower("phone"),
                condition=~Q(phone=""),
                name="users_profile_phone_ci_unique",
            )
        ]

    def __str__(self):
        return self.name

    def accessible_branches(self, role_names=None):
        if self.user.is_superuser:
            return Branch.objects.filter(agency__is_active=True)
        memberships = self.agency_memberships.filter(
            agency__is_active=True,
            is_active=True,
        )
        director_agencies = memberships.filter(
            roles__name=SUPER_ADMIN_ROLE
        ).values("agency_id")
        role_memberships = memberships
        if role_names is not None:
            role_memberships = role_memberships.filter(roles__name__in=role_names)
        member_branches = role_memberships.filter(
            branches__agency_id=F("agency_id")
        ).values("branches__pk")
        return Branch.objects.filter(
            Q(agency_id__in=director_agencies)
            | Q(pk__in=member_branches)
        ).distinct()


class AgencyMembership(models.Model):
    profile = models.ForeignKey(
        UserProfile,
        on_delete=models.CASCADE,
        related_name="agency_memberships",
    )
    agency = models.ForeignKey(
        Agency,
        on_delete=models.PROTECT,
        related_name="memberships",
    )
    roles = models.ManyToManyField(
        "auth.Group",
        related_name="agency_memberships",
        blank=True,
    )
    branches = models.ManyToManyField(
        Branch,
        related_name="agency_memberships",
        blank=True,
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["agency__name", "profile__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "agency"],
                name="users_agencymembership_profile_agency_unique",
            )
        ]

    def clean(self):
        super().clean()
        if self.pk and self.branches.exclude(agency_id=self.agency_id).exists():
            raise ValidationError(
                {"branches": "Assigned branches must belong to this membership's agency."}
            )

    def __str__(self):
        return f"{self.profile} at {self.agency}"


class DirectorActivationChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="director_activation_challenges",
    )
    code_hash = models.CharField(max_length=256)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        indexes = [models.Index(fields=["user", "expires_at"])]

    def is_expired(self):
        return timezone.now() >= self.expires_at


class StaffActivationChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    membership = models.ForeignKey(
        AgencyMembership,
        on_delete=models.CASCADE,
        related_name="activation_challenges",
    )
    existing_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="staff_account_link_challenges",
        blank=True,
        null=True,
    )
    pending_roles = models.JSONField(default=list, blank=True)
    pending_branch_ids = models.JSONField(default=list, blank=True)
    code_hash = models.CharField(max_length=256)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        indexes = [models.Index(fields=["membership", "expires_at"])]

    def is_expired(self):
        return timezone.now() >= self.expires_at


class LandlordActivationChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    landlord = models.ForeignKey(
        Landlord,
        on_delete=models.CASCADE,
        related_name="activation_challenges",
    )
    existing_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="landlord_account_link_challenges",
        blank=True,
        null=True,
    )
    code_hash = models.CharField(max_length=256)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        indexes = [models.Index(fields=["landlord", "expires_at"])]

    def is_expired(self):
        return timezone.now() >= self.expires_at


class TOTPLoginChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="totp_login_challenges",
    )
    setup_secret_encrypted = models.BinaryField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        indexes = [models.Index(fields=["user", "expires_at"])]

    def is_expired(self):
        return timezone.now() >= self.expires_at


class SMSLoginChallenge(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sms_login_challenges",
    )
    code_hash = models.CharField(max_length=256)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        indexes = [models.Index(fields=["user", "expires_at"])]

    def is_expired(self):
        return timezone.now() >= self.expires_at


class PhoneOTPChallenge(models.Model):
    PURPOSE_LOGIN = "login"
    PURPOSE_TENANT_ACTIVATION = "tenant_activation"
    PURPOSE_LANDLORD_ACTIVATION = "landlord_activation"
    PURPOSE_WHATSAPP_VERIFICATION = "whatsapp_verification"
    PURPOSE_CHOICES = (
        (PURPOSE_LOGIN, "Portal login"),
        (PURPOSE_TENANT_ACTIVATION, "Tenant activation"),
        (PURPOSE_LANDLORD_ACTIVATION, "Landlord activation"),
        (PURPOSE_WHATSAPP_VERIFICATION, "WhatsApp verification"),
    )

    phone = models.CharField(max_length=12)
    purpose = models.CharField(max_length=32, choices=PURPOSE_CHOICES)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="phone_otp_challenges",
        blank=True,
        null=True,
    )
    tenant = models.ForeignKey(
        "users.Tenant",
        on_delete=models.CASCADE,
        related_name="phone_otp_challenges",
        blank=True,
        null=True,
    )
    landlord = models.ForeignKey(
        "users.Landlord",
        on_delete=models.CASCADE,
        related_name="phone_otp_challenges",
        blank=True,
        null=True,
    )
    code_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["phone", "purpose", "created_at"],
                name="users_phoneotp_phone_purpose",
            ),
            models.Index(
                fields=["user", "purpose", "expires_at"],
                name="users_phoneotp_user_purpose",
            ),
        ]

    @property
    def is_usable(self):
        return self.consumed_at is None and self.expires_at > timezone.now()


class SMSDelivery(models.Model):
    STATUS_QUEUED = "queued"
    STATUS_SENDING = "sending"
    STATUS_SENT = "sent"
    STATUS_FAILED = "failed"
    STATUS_EXPIRED = "expired"
    STATUS_CHOICES = (
        (STATUS_QUEUED, "Queued"),
        (STATUS_SENDING, "Sending"),
        (STATUS_SENT, "Sent"),
        (STATUS_FAILED, "Failed"),
        (STATUS_EXPIRED, "Expired"),
    )

    template_name = models.CharField(max_length=100)
    idempotency_key = models.CharField(max_length=64, unique=True, blank=True, null=True)
    recipient_encrypted = models.BinaryField()
    message_encrypted = models.BinaryField()
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_QUEUED,
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(blank=True, null=True)
    locked_at = models.DateTimeField(blank=True, null=True)
    sent_at = models.DateTimeField(blank=True, null=True)
    provider_message_id = models.CharField(max_length=255, blank=True)
    error_code = models.CharField(max_length=100, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="queued_sms_deliveries",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["status", "available_at"]),
            models.Index(fields=["created_by", "created_at"]),
        ]

    def __str__(self):
        return f"{self.template_name} SMS ({self.status})"


class WhatsAppContact(models.Model):
    """A WhatsApp number linked to platform identities after ID verification.

    Created by the Phase 2 conversational onboarding flow; Phase 1 only reads
    it to decide whether a recipient has opted into the WhatsApp channel.
    """

    wa_id = models.CharField(max_length=20, unique=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="whatsapp_contacts",
        blank=True,
        null=True,
    )
    tenant = models.ForeignKey(
        "users.Tenant",
        on_delete=models.CASCADE,
        related_name="whatsapp_contacts",
        blank=True,
        null=True,
    )
    id_number_hash = models.CharField(max_length=64, blank=True)
    verified_at = models.DateTimeField(blank=True, null=True)
    failed_verifications = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"WhatsApp contact {self.wa_id}"


class ConversationState(models.Model):
    """Where a verified WhatsApp contact is in a conversational flow."""

    contact = models.OneToOneField(
        WhatsAppContact,
        on_delete=models.CASCADE,
        related_name="conversation_state",
    )
    active_role = models.CharField(max_length=20, blank=True)
    active_property = models.ForeignKey(
        Property,
        on_delete=models.SET_NULL,
        related_name="active_whatsapp_conversations",
        blank=True,
        null=True,
    )
    state = models.JSONField(default=dict, blank=True)
    last_message_id = models.CharField(max_length=255, blank=True)
    expires_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"Conversation state for {self.contact.wa_id}"


class RentStkRequest(models.Model):
    """A tenant STK push against a specific invoice."""

    STATUS_PENDING = "pending"
    STATUS_SUCCEEDED = "succeeded"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = (
        (STATUS_PENDING, "Pending"),
        (STATUS_SUCCEEDED, "Succeeded"),
        (STATUS_FAILED, "Failed"),
    )

    invoice = models.ForeignKey(
        "users.Invoice",
        on_delete=models.PROTECT,
        related_name="rent_stk_requests",
    )
    tenant = models.ForeignKey(
        "users.Tenant",
        on_delete=models.PROTECT,
        related_name="rent_stk_requests",
    )
    contact = models.ForeignKey(
        WhatsAppContact,
        on_delete=models.SET_NULL,
        related_name="rent_stk_requests",
        blank=True,
        null=True,
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    phone = models.CharField(max_length=30)
    checkout_request_id = models.CharField(max_length=100, unique=True)
    merchant_request_id = models.CharField(max_length=100, blank=True)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    result_code = models.CharField(max_length=20, blank=True)
    result_description = models.CharField(max_length=500, blank=True)
    payment = models.ForeignKey(
        "users.Payment",
        on_delete=models.SET_NULL,
        related_name="rent_stk_requests",
        blank=True,
        null=True,
    )
    processed_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self):
        return f"Rent STK {self.checkout_request_id} ({self.status})"


class WhatsAppDelivery(models.Model):
    STATUS_QUEUED = "queued"
    STATUS_SENDING = "sending"
    STATUS_SENT = "sent"
    STATUS_FAILED = "failed"
    STATUS_EXPIRED = "expired"
    STATUS_CHOICES = (
        (STATUS_QUEUED, "Queued"),
        (STATUS_SENDING, "Sending"),
        (STATUS_SENT, "Sent"),
        (STATUS_FAILED, "Failed"),
        (STATUS_EXPIRED, "Expired"),
    )

    template_name = models.CharField(max_length=100)
    recipient_encrypted = models.BinaryField()
    payload_encrypted = models.BinaryField()
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_QUEUED,
    )
    # Meta's post-send lifecycle reported by webhook status events
    # (sent/delivered/read/failed); distinct from the outbox status above.
    channel_status = models.CharField(max_length=20, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(blank=True, null=True)
    locked_at = models.DateTimeField(blank=True, null=True)
    sent_at = models.DateTimeField(blank=True, null=True)
    provider_message_id = models.CharField(max_length=255, blank=True)
    error_code = models.CharField(max_length=100, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="queued_whatsapp_deliveries",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["status", "available_at"]),
            models.Index(fields=["provider_message_id"]),
            models.Index(fields=["created_by", "created_at"]),
        ]

    def __str__(self):
        return f"{self.template_name} WhatsApp ({self.status})"


class AuditLogQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Audit log entries are immutable.")

    def delete(self):
        raise ValidationError("Audit log entries are immutable.")

    def bulk_create(self, objs, **kwargs):
        raise ValidationError("Create audit log entries individually.")

    def bulk_update(self, objs, fields, **kwargs):
        raise ValidationError("Audit log entries are immutable.")


class AuditLog(models.Model):
    agency = models.ForeignKey(
        Agency,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
        blank=True,
        null=True,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="audit_events",
        blank=True,
        null=True,
    )
    action = models.CharField(max_length=100)
    entity = models.CharField(max_length=100)
    old_values = models.JSONField(blank=True, null=True)
    new_values = models.JSONField(blank=True, null=True)
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    objects = AuditLogQuerySet.as_manager()

    class Meta:
        ordering = ["-timestamp", "-id"]
        indexes = [models.Index(fields=["agency", "timestamp"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Audit log entries are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Audit log entries are immutable.")

    def __str__(self):
        return f"{self.action} {self.entity} at {self.timestamp}"
