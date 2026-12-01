from datetime import date, datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from users.financial_remittances import (
    generate_monthly_remittances,
    property_period_collections,
    record_landlord_remittance_payout,
)
from users.financial_policies import (
    approve_agreement_terms,
    agreement_terms_for,
    next_month_start,
    propose_agreement_terms,
)
from users.move_in_accounting import post_move_in_payment
from users.models import (
    AccountingPeriodLock,
    AgreementTermVersion,
    Agency,
    Branch,
    Invoice,
    InvoiceLine,
    JournalEntry,
    Landlord,
    ManagementAgreement,
    MoveInPayment,
    MoveInPaymentAllocation,
    MoveInSettlement,
    Payment,
    PaymentAllocation,
    Property,
    TaxConfiguration,
    TaxFiling,
    Tenancy,
    Tenant,
    Unit,
)


class FinancialRemittanceTests(TestCase):
    def setUp(self):
        self.agency = Agency.objects.create(name="Remittance Test", slug="remittance-test")
        self.branch = Branch.objects.create(agency=self.agency, name="Nakuru", town="Nakuru")
        self.landlord = Landlord.objects.create(
            branch=self.branch,
            name="Remittance Landlord",
            id_or_registration_number="REM-1",
            phone="254712345678",
        )
        self.property = Property.objects.create(
            branch=self.branch,
            landlord=self.landlord,
            name="Remittance Property",
            property_type="Apartment",
            location="Nakuru",
        )
        self.unit = Unit.objects.create(
            property=self.property,
            code="R-01",
            unit_type="One bedroom",
            status=Unit.STATUS_OCCUPIED,
        )
        self.tenant = Tenant.objects.create(
            branch=self.branch,
            tenant_type=Tenant.INDIVIDUAL,
            name="Remittance Tenant",
            phone="254712345679",
            email="tenant@example.test",
        )
        self.tenancy = Tenancy.objects.create(
            unit=self.unit,
            tenant=self.tenant,
            tenancy_type=Tenancy.TYPE_MONTH_TO_MONTH,
            start_date=date(2026, 10, 1),
            due_day=1,
        )
        self.invoice = Invoice.objects.create(
            branch=self.branch,
            tenancy=self.tenancy,
            number="REM-INV-1",
            period_start=date(2026, 11, 1),
            period_end=date(2026, 11, 30),
            due_date=date(2026, 11, 1),
            status=Invoice.STATUS_ISSUED,
            total=Decimal("1000.00"),
        )
        self.rent_line = InvoiceLine.objects.create(
            invoice=self.invoice,
            charge_type="rent",
            charge_category=InvoiceLine.CATEGORY_BASE_RENT,
            description="Rent",
            amount=Decimal("800.00"),
        )
        self.utility_line = InvoiceLine.objects.create(
            invoice=self.invoice,
            charge_type="recurring",
            charge_category=InvoiceLine.CATEGORY_FIXED_UTILITY,
            description="Garbage",
            amount=Decimal("200.00"),
        )
        self.preparer = get_user_model().objects.create_user(
            username="remittance-preparer",
            password="test-password",
        )
        ManagementAgreement.objects.create(
            landlord=self.landlord,
            effective_from=date(2020, 1, 1),
            commission_model="percentage",
            commission_rate=Decimal("10.00"),
            terms={"commissionable_fixed_utilities": False},
        )
        self.tax_configuration = TaxConfiguration.objects.create(
            agency=self.agency,
            effective_from=date(2026, 11, 1),
            vat_registered=False,
            vat_rate=Decimal("0.00"),
            mri_rate=Decimal("0.00"),
            mri_annual_threshold=Decimal("0.00"),
            mri_deadline_day=20,
            mri_withheld_deadline_day=20,
            mri_filing_mode="self_filed",
            verification_notice="Verify rates with a CPA-K or tax advisor.",
            configured_by=self.preparer,
            approved_by=get_user_model().objects.create_user(
                username="remittance-checker",
                password="test-password",
            ),
            approved_at=timezone.now(),
            status=TaxConfiguration.STATUS_APPROVED,
        )

    def _payment(self, reference, amount, received_at):
        payment = Payment.objects.create(
            tenant=self.tenant,
            amount=Decimal(amount),
            reference=reference,
            source=Payment.SOURCE_MANUAL,
            received_at=received_at,
            status=Payment.STATUS_ALLOCATED,
        )
        PaymentAllocation.objects.create(
            payment=payment,
            invoice=self.invoice,
            amount=Decimal(amount),
        )
        return payment

    def test_collection_is_attributed_to_cash_receipt_month_and_not_bill_amount(self):
        local_tz = timezone.get_current_timezone()
        self._payment(
            "PREVIOUS-CASH",
            "500.00",
            timezone.make_aware(datetime(2026, 10, 31, 23, 30), local_tz),
        )
        self._payment(
            "CURRENT-RENT",
            "300.00",
            timezone.make_aware(datetime(2026, 11, 15, 10, 0), local_tz),
        )
        self._payment(
            "CURRENT-UTILITY",
            "200.00",
            timezone.make_aware(datetime(2026, 11, 16, 10, 0), local_tz),
        )

        collected = property_period_collections(self.property, date(2026, 11, 1))

        self.assertEqual(collected["base_rent"], Decimal("300.00"))
        self.assertEqual(collected["fixed_utilities"], Decimal("200.00"))
        self.assertEqual(collected["fixed_utility_by_name"]["Garbage"], Decimal("200.00"))

    def test_cleared_cheque_is_attributed_to_its_clearing_month(self):
        payment = Payment.objects.create(
            tenant=self.tenant,
            amount=Decimal("300.00"),
            reference="CHEQUE-CLEARED-NOVEMBER",
            source=Payment.SOURCE_CHEQUE,
            instrument_status=Payment.INSTRUMENT_CLEARED,
            received_at=timezone.make_aware(datetime(2026, 10, 30, 12, 0)),
            clearing_date=date(2026, 11, 12),
            status=Payment.STATUS_ALLOCATED,
            allocated_amount=Decimal("300.00"),
        )
        PaymentAllocation.objects.create(
            payment=payment,
            invoice=self.invoice,
            amount=Decimal("300.00"),
        )

        october = property_period_collections(self.property, date(2026, 10, 1))
        november = property_period_collections(self.property, date(2026, 11, 1))
        self.assertEqual(october["base_rent"], Decimal("0.00"))
        self.assertEqual(november["base_rent"], Decimal("300.00"))

    def test_remittance_uses_cash_basis_and_excludes_fixed_utilities_from_default_commission(self):
        self._payment(
            "RENT-CASH",
            "800.00",
            timezone.make_aware(datetime(2026, 11, 15, 10, 0), timezone.get_current_timezone()),
        )
        self._payment(
            "UTILITY-CASH",
            "200.00",
            timezone.make_aware(datetime(2026, 11, 16, 10, 0), timezone.get_current_timezone()),
        )
        AccountingPeriodLock.objects.create(
            agency=self.agency,
            period_start=date(2026, 11, 1),
            period_end=date(2026, 11, 30),
            locked_at=timezone.now(),
            is_locked=True,
        )

        batch = generate_monthly_remittances(
            agency=self.agency,
            period_start=date(2026, 11, 1),
        )

        remittance = self.landlord.remittances.get(period_start=date(2026, 11, 1))
        line = remittance.property_lines.get(property=self.property)
        self.assertEqual(batch.status, "complete")
        self.assertEqual(remittance.collected_amount, Decimal("1000.00"))
        self.assertEqual(remittance.commission_amount, Decimal("80.00"))
        self.assertEqual(remittance.net_payout, Decimal("920.00"))
        self.assertEqual(line.commissionable_collected, Decimal("800.00"))
        self.assertEqual(line.fixed_utilities_collected, Decimal("200.00"))

        reviewer = get_user_model().objects.create_user(
            username="remittance-payout-reviewer",
            password="test-password",
        )
        remittance.status = remittance.STATUS_APPROVED
        remittance.reviewed_by = reviewer
        remittance.reviewed_at = timezone.now()
        remittance.save(update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"])
        record_landlord_remittance_payout(
            remittance=remittance,
            paid_by=self.preparer,
            payment_reference="MANUAL-REMITTANCE-TEST",
            payout_date=date(2026, 12, 1),
        )
        payout_entry = JournalEntry.objects.get(
            origin_type="landlord_remittance",
            origin_id=str(remittance.pk),
        )
        property_payable = payout_entry.lines.get(account__code="2000", debit__gt=0)
        self.assertEqual(property_payable.property_id, self.property.pk)
        self.assertEqual(property_payable.debit, Decimal("920.00"))

    def test_vat_inclusive_commission_is_extracted_without_charging_vat_twice(self):
        self._payment(
            "VAT-INCLUSIVE-RENT",
            "800.00",
            timezone.make_aware(datetime(2026, 11, 15, 10, 0), timezone.get_current_timezone()),
        )
        self._payment(
            "VAT-INCLUSIVE-UTILITY",
            "200.00",
            timezone.make_aware(datetime(2026, 11, 16, 10, 0), timezone.get_current_timezone()),
        )
        TaxConfiguration.objects.filter(pk=self.tax_configuration.pk).update(
            vat_registered=True,
            vat_rate=Decimal("16.00"),
            vat_on_commission_mode="inclusive",
        )
        AccountingPeriodLock.objects.create(
            agency=self.agency,
            period_start=date(2026, 11, 1),
            period_end=date(2026, 11, 30),
            locked_at=timezone.now(),
            is_locked=True,
        )

        generate_monthly_remittances(
            agency=self.agency,
            period_start=date(2026, 11, 1),
        )

        remittance = self.landlord.remittances.get(period_start=date(2026, 11, 1))
        line = remittance.property_lines.get(property=self.property)
        self.assertEqual(line.commission_amount, Decimal("68.97"))
        self.assertEqual(line.vat_amount, Decimal("11.03"))
        self.assertEqual(remittance.net_payout, Decimal("920.00"))

    def test_move_in_letting_fee_vat_is_included_in_filing_period(self):
        self._payment(
            "LETTING-VAT-RENT",
            "800.00",
            timezone.make_aware(datetime(2026, 11, 15, 10, 0), timezone.get_current_timezone()),
        )
        self._payment(
            "LETTING-VAT-UTILITY",
            "200.00",
            timezone.make_aware(datetime(2026, 11, 16, 10, 0), timezone.get_current_timezone()),
        )
        TaxConfiguration.objects.filter(pk=self.tax_configuration.pk).update(
            vat_registered=True,
            vat_rate=Decimal("16.00"),
            vat_on_commission_mode="inclusive",
        )
        settlement = MoveInSettlement.objects.create(
            unit=self.unit,
            tenant_name="Letting Fee Tenant",
            tenant_email="letting-fee@example.test",
            tenant_phone="254712345679",
            expected_move_in_date=date(2026, 11, 15),
            move_in_letting_fee=Decimal("116.00"),
            total_required=Decimal("116.00"),
        )
        move_in_payment = MoveInPayment.objects.create(
            settlement=settlement,
            amount=Decimal("116.00"),
            method=MoveInPayment.METHOD_MANUAL,
            payment_date=date(2026, 11, 15),
            recorded_by=self.preparer,
            status=MoveInPayment.STATUS_SUCCESS,
        )
        MoveInPaymentAllocation.objects.create(
            payment=move_in_payment,
            charge_category=InvoiceLine.CATEGORY_LETTING_FEE,
            amount=Decimal("116.00"),
            description="Letting fee",
        )
        AccountingPeriodLock.objects.create(
            agency=self.agency,
            period_start=date(2026, 11, 1),
            period_end=date(2026, 11, 30),
            locked_at=timezone.now(),
            is_locked=True,
        )

        generate_monthly_remittances(
            agency=self.agency,
            period_start=date(2026, 11, 1),
        )

        filing = TaxFiling.objects.get(
            agency=self.agency,
            tax_type=TaxFiling.TAX_VAT,
            period_start=date(2026, 11, 1),
        )
        self.assertEqual(filing.taxable_amount, Decimal("168.97"))
        self.assertEqual(filing.tax_amount, Decimal("27.03"))

    def test_move_in_receipts_split_deposits_into_deposit_trust_cash(self):
        settlement = MoveInSettlement.objects.create(
            unit=self.unit,
            tenant_name="Deposit Trust Tenant",
            tenant_email="deposit-trust@example.test",
            tenant_phone="254712345679",
            expected_move_in_date=date(2026, 11, 15),
            deposit_amount=Decimal("500.00"),
            rent_amount=Decimal("1000.00"),
            total_required=Decimal("1500.00"),
        )
        payment = MoveInPayment.objects.create(
            settlement=settlement,
            amount=Decimal("1500.00"),
            method=MoveInPayment.METHOD_MANUAL,
            payment_date=date(2026, 11, 15),
            recorded_by=self.preparer,
            status=MoveInPayment.STATUS_SUCCESS,
        )
        MoveInPaymentAllocation.objects.create(
            payment=payment,
            charge_category=InvoiceLine.CATEGORY_SECURITY_DEPOSIT,
            amount=Decimal("500.00"),
            description="Security deposit",
        )
        MoveInPaymentAllocation.objects.create(
            payment=payment,
            charge_category=InvoiceLine.CATEGORY_BASE_RENT,
            amount=Decimal("1000.00"),
            description="Rent",
        )

        entry = post_move_in_payment(payment)

        self.assertEqual(
            entry.lines.get(account__code="1050").debit,
            Decimal("500.00"),
        )
        self.assertEqual(
            entry.lines.get(account__code="1000").debit,
            Decimal("1000.00"),
        )
        self.assertEqual(
            sum(entry.lines.values_list("debit", flat=True)),
            sum(entry.lines.values_list("credit", flat=True)),
        )

    def test_agreement_mri_mode_overrides_legacy_agency_filing_mode(self):
        self._payment(
            "MRI-AGREEMENT-RENT",
            "800.00",
            timezone.make_aware(datetime(2026, 11, 15, 10, 0), timezone.get_current_timezone()),
        )
        self._payment(
            "MRI-AGREEMENT-UTILITY",
            "200.00",
            timezone.make_aware(datetime(2026, 11, 16, 10, 0), timezone.get_current_timezone()),
        )
        reviewer = get_user_model().objects.create_user(
            username="mri-agreement-reviewer",
            password="test-password",
        )
        AgreementTermVersion.objects.create(
            management_agreement=self.landlord.management_agreements.first(),
            version=1,
            effective_from=date(2026, 11, 1),
            terms={
                "commission_model": "percentage",
                "commission_rate": "10",
                "fixed_fee": "0",
                "mri_mode": "agency_withholds",
            },
            status="approved",
            requested_by=self.preparer,
            approved_by=reviewer,
            approved_at=timezone.now(),
        )
        TaxConfiguration.objects.filter(pk=self.tax_configuration.pk).update(
            mri_rate=Decimal("7.50"),
            mri_annual_min_kes=Decimal("0.00"),
            mri_annual_max_kes=Decimal("15000000.00"),
            mri_filing_mode="self_filed",
        )
        AccountingPeriodLock.objects.create(
            agency=self.agency,
            period_start=date(2026, 11, 1),
            period_end=date(2026, 11, 30),
            locked_at=timezone.now(),
            is_locked=True,
        )

        generate_monthly_remittances(
            agency=self.agency,
            period_start=date(2026, 11, 1),
        )

        remittance = self.landlord.remittances.get(period_start=date(2026, 11, 1))
        line = remittance.property_lines.get(property=self.property)
        filing = TaxFiling.objects.get(
            agency=self.agency,
            tax_type=TaxFiling.TAX_MRI_WITHHELD,
            period_start=date(2026, 11, 1),
        )
        self.assertEqual(line.tax_amount, Decimal("60.00"))
        self.assertEqual(line.snapshot["mri_mode"], "agency_withholds")
        self.assertEqual(filing.tax_amount, Decimal("60.00"))
        self.assertEqual(filing.due_date, date(2026, 12, 17))

    def test_commercial_classification_prevents_mri_withholding(self):
        self._payment(
            "MRI-COMMERCIAL-RENT",
            "800.00",
            timezone.make_aware(datetime(2026, 11, 15, 10, 0), timezone.get_current_timezone()),
        )
        self._payment(
            "MRI-COMMERCIAL-UTILITY",
            "200.00",
            timezone.make_aware(datetime(2026, 11, 16, 10, 0), timezone.get_current_timezone()),
        )
        self.property.tax_classification = Property.TAX_CLASSIFICATION_COMMERCIAL
        self.property.save(update_fields=["tax_classification", "updated_at"])
        reviewer = get_user_model().objects.create_user(
            username="commercial-mri-reviewer",
            password="test-password",
        )
        AgreementTermVersion.objects.create(
            management_agreement=self.landlord.management_agreements.first(),
            version=1,
            effective_from=date(2026, 11, 1),
            terms={
                "commission_model": "percentage",
                "commission_rate": "10",
                "fixed_fee": "0",
                "mri_mode": "agency_withholds",
            },
            status="approved",
            requested_by=self.preparer,
            approved_by=reviewer,
            approved_at=timezone.now(),
        )
        TaxConfiguration.objects.filter(pk=self.tax_configuration.pk).update(
            mri_rate=Decimal("7.50"),
            mri_annual_min_kes=Decimal("0.00"),
            mri_annual_max_kes=Decimal("15000000.00"),
            mri_filing_mode="withheld",
        )
        AccountingPeriodLock.objects.create(
            agency=self.agency,
            period_start=date(2026, 11, 1),
            period_end=date(2026, 11, 30),
            locked_at=timezone.now(),
            is_locked=True,
        )

        generate_monthly_remittances(
            agency=self.agency,
            period_start=date(2026, 11, 1),
        )

        remittance = self.landlord.remittances.get(
            period_start=date(2026, 11, 1),
        )
        line = remittance.property_lines.get(property=self.property)
        self.assertEqual(line.tax_amount, Decimal("0.00"))
        self.assertEqual(line.snapshot["mri_mode"], "exempt_commercial")
        self.assertEqual(
            remittance.statement_snapshot["properties"][0]["property_classification"],
            "commercial",
        )

    def test_property_classification_proposal_requires_compatible_mri_mode(self):
        agreement = ManagementAgreement.objects.create(
            landlord=self.landlord,
            property=self.property,
            effective_from=date(2020, 1, 1),
            commission_model="percentage",
            commission_rate=Decimal("10.00"),
        )
        with self.assertRaises(ValidationError):
            propose_agreement_terms(
                agreement=agreement,
                effective_from=next_month_start(),
                requested_by=self.preparer,
                terms={
                    "property_classification": "commercial",
                    "mri_mode": "agency_withholds",
                },
            )

    def test_approved_property_agreement_proposal_updates_classification(self):
        agreement = ManagementAgreement.objects.create(
            landlord=self.landlord,
            property=self.property,
            effective_from=date(2020, 1, 1),
            commission_model="percentage",
            commission_rate=Decimal("10.00"),
        )
        effective_from = next_month_start()
        proposal = propose_agreement_terms(
            agreement=agreement,
            effective_from=effective_from,
            requested_by=self.preparer,
            terms={
                "property_classification": "commercial",
                "mri_mode": "exempt_commercial",
            },
        )
        reviewer = get_user_model().objects.create_user(
            username="property-tax-reviewer",
            password="test-password",
        )

        approve_agreement_terms(version=proposal, approved_by=reviewer)

        _, terms = agreement_terms_for(
            landlord=self.landlord,
            property_obj=self.property,
            period_start=effective_from,
        )
        self.assertEqual(terms["property_classification"], "commercial")
        self.property.refresh_from_db()
        self.assertEqual(self.property.tax_classification, Property.TAX_CLASSIFICATION_UNCLASSIFIED)
