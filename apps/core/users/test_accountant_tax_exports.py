import json
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import Sum
from django.test import TestCase
from django.urls import reverse

from users.financial_remittances import record_remittance_tax_liabilities
from users.models import (
    Agency,
    AgencyMembership,
    AuditLog,
    Branch,
    InvoiceLine,
    JournalEntry,
    Landlord,
    LandlordRemittance,
    MoveInPayment,
    MoveInPaymentAllocation,
    MoveInSettlement,
    Property,
    RemittancePropertyLine,
    TaxFiling,
    TaxConfiguration,
    Unit,
    UserProfile,
)


class AccountantTaxExportTests(TestCase):
    def setUp(self):
        self.agency = Agency.objects.create(name="Tax Export Agency", slug="tax-export-agency")
        self.branch = Branch.objects.create(agency=self.agency, name="Nakuru", town="Nakuru")
        self.landlord = Landlord.objects.create(
            branch=self.branch,
            name="Tax Export Landlord",
            id_or_registration_number="TAX-1",
            kra_pin="A123456789B",
            phone="254712345678",
        )
        self.property = Property.objects.create(
            branch=self.branch,
            landlord=self.landlord,
            name="Tax Export Property",
            property_type="Apartment",
            location="Nakuru",
        )
        self.accountant = get_user_model().objects.create_user(
            username="tax-export-accountant",
            password="test-password",
        )
        profile = UserProfile.objects.create(user=self.accountant, name="Tax Accountant")
        membership = AgencyMembership.objects.create(profile=profile, agency=self.agency)
        accountant_role, _ = Group.objects.get_or_create(name="Accountant")
        membership.roles.add(accountant_role)
        self.client.force_login(self.accountant)
        self.period_start = date(2026, 10, 1)
        self.period_end = date(2026, 10, 31)
        self.remittance = LandlordRemittance.objects.create(
            landlord=self.landlord,
            period_start=self.period_start,
            period_end=self.period_end,
            revision=1,
            statement_snapshot={"period_start": "2026-10-01"},
            collected_amount=Decimal("10000.00"),
            commission_amount=Decimal("1000.00"),
            expenses_amount=Decimal("0.00"),
            tax_amount=Decimal("750.00"),
            net_payout=Decimal("8250.00"),
            status=LandlordRemittance.STATUS_APPROVED,
        )
        self.line = RemittancePropertyLine.objects.create(
            remittance=self.remittance,
            property=self.property,
            base_rent_collected=Decimal("10000.00"),
            commission_amount=Decimal("1000.00"),
            tax_amount=Decimal("750.00"),
            vat_amount=Decimal("160.00"),
            snapshot={"mri_mode": "agency_withholds"},
        )
        self.mri_filing = TaxFiling.objects.create(
            agency=self.agency,
            tax_type=TaxFiling.TAX_MRI_WITHHELD,
            period_start=self.period_start,
            period_end=self.period_end,
            due_date=date(2026, 11, 17),
            taxable_amount=Decimal("10000.00"),
            tax_amount=Decimal("750.00"),
            status=TaxFiling.STATUS_READY,
        )
        self.vat_filing = TaxFiling.objects.create(
            agency=self.agency,
            tax_type=TaxFiling.TAX_VAT,
            period_start=self.period_start,
            period_end=self.period_end,
            due_date=date(2026, 11, 20),
            taxable_amount=Decimal("1000.00"),
            tax_amount=Decimal("160.00"),
            status=TaxFiling.STATUS_READY,
        )
        self.tax_configuration = TaxConfiguration.objects.create(
            agency=self.agency,
            effective_from=self.period_start,
            vat_registered=True,
            vat_rate=Decimal("16.00"),
            vat_on_commission_mode="exclusive",
            verification_notice="Verify rates with a CPA-K or tax advisor.",
            configured_by=self.accountant,
            approved_by=self.accountant,
            status=TaxConfiguration.STATUS_APPROVED,
        )

    def test_schedule_is_based_on_approved_remittance_lines_and_exports_are_validated(self):
        response = self.client.get(
            reverse("accountant-tax-exports"),
            {"period": "2026-10"},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload["mri_schedule"]), 1)
        self.assertEqual(payload["mri_schedule"][0]["kra_pin"], "A123456789B")
        self.assertEqual(payload["mri_schedule"][0]["mri_tax_deducted"], "750.00")
        self.assertEqual(payload["vat_schedule"][0]["output_vat"], "160.00")
        self.assertEqual(payload["missing_etims_reference_count"], 1)

        mri_csv = self.client.get(
            reverse("accountant-tax-exports"),
            {"period": "2026-10", "format": "mri_csv"},
        )
        self.assertEqual(mri_csv.status_code, 200)
        self.assertIn(b"A123456789B", mri_csv.content)

        incomplete_vat_csv = self.client.get(
            reverse("accountant-tax-exports"),
            {"period": "2026-10", "format": "vat_csv"},
        )
        self.assertEqual(incomplete_vat_csv.status_code, 409)

    def test_etims_reference_must_be_saved_before_vat_csv_export(self):
        response = self.client.post(
            reverse("accountant-tax-etims-reference", args=[self.line.pk]),
            data=json.dumps({"reference": "ETIMS-INV-2026-001"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.line.refresh_from_db()
        self.assertEqual(self.line.etims_invoice_reference, "ETIMS-INV-2026-001")
        self.assertTrue(
            AuditLog.objects.filter(action="tax_filing.etims_reference_updated").exists()
        )

        vat_csv = self.client.get(
            reverse("accountant-tax-exports"),
            {"period": "2026-10", "format": "vat_csv"},
        )
        self.assertEqual(vat_csv.status_code, 200)
        self.assertIn(b"ETIMS-INV-2026-001", vat_csv.content)

    def test_vat_schedule_includes_move_in_letting_fees_collected_in_period(self):
        unit = Unit.objects.create(
            property=self.property,
            code="TAX-01",
            unit_type="One bedroom",
            status=Unit.STATUS_BOOKED,
        )
        settlement = MoveInSettlement.objects.create(
            unit=unit,
            tenant_name="Move-in Tenant",
            tenant_email="move-in@example.test",
            tenant_phone="254712345679",
            expected_move_in_date=self.period_start,
            move_in_letting_fee=Decimal("1000.00"),
            total_required=Decimal("1000.00"),
        )
        payment = MoveInPayment.objects.create(
            settlement=settlement,
            amount=Decimal("1000.00"),
            method=MoveInPayment.METHOD_MANUAL,
            payment_date=self.period_start,
            recorded_by=self.accountant,
            status=MoveInPayment.STATUS_SUCCESS,
        )
        allocation = MoveInPaymentAllocation.objects.create(
            payment=payment,
            charge_category=InvoiceLine.CATEGORY_LETTING_FEE,
            amount=Decimal("1000.00"),
            description="Letting fee",
        )

        response = self.client.get(
            reverse("accountant-tax-exports"),
            {"period": "2026-10"},
        )

        self.assertEqual(response.status_code, 200)
        letting_fee = next(
            row for row in response.json()["vat_schedule"]
            if row["source_type"] == "move_in_allocation"
        )
        self.assertEqual(letting_fee["source_id"], allocation.pk)
        self.assertEqual(letting_fee["net_fee"], "1000.00")
        self.assertEqual(letting_fee["output_vat"], "160.00")
        self.assertFalse(response.json()["vat_totals_match"])
        self.vat_filing.taxable_amount = Decimal("2000.00")
        self.vat_filing.tax_amount = Decimal("320.00")
        self.vat_filing.save(update_fields=["taxable_amount", "tax_amount"])

        reference_response = self.client.post(
            reverse("accountant-tax-move-in-etims-reference", args=[allocation.pk]),
            data=json.dumps({"reference": "ETIMS-LETTING-001"}),
            content_type="application/json",
        )
        self.assertEqual(reference_response.status_code, 200)
        allocation.refresh_from_db()
        self.assertEqual(allocation.etims_invoice_reference, "ETIMS-LETTING-001")
        self.assertTrue(
            AuditLog.objects.filter(action="tax_filing.etims_reference_updated").exists()
        )
        self.line.etims_invoice_reference = "ETIMS-COMMISSION-001"
        self.line.save(update_fields=["etims_invoice_reference"])

        vat_csv = self.client.get(
            reverse("accountant-tax-exports"),
            {"period": "2026-10", "format": "vat_csv"},
        )
        self.assertEqual(vat_csv.status_code, 200)
        self.assertIn(b"ETIMS-LETTING-001", vat_csv.content)

    @patch("users.accountant_tax_exports.timezone.localdate", return_value=date(2026, 11, 30))
    @patch("users.accountant_tax_exports.upload_private_object")
    def test_vat_payment_records_evidence_and_balanced_journals_for_move_in_vat(
        self,
        upload_private_object,
        _today,
    ):
        unit = Unit.objects.create(
            property=self.property,
            code="TAX-PAYMENT-01",
            unit_type="One bedroom",
            status=Unit.STATUS_BOOKED,
        )
        settlement = MoveInSettlement.objects.create(
            unit=unit,
            tenant_name="VAT Payment Tenant",
            tenant_email="vat-payment@example.test",
            tenant_phone="254712345680",
            expected_move_in_date=self.period_start,
            move_in_letting_fee=Decimal("1000.00"),
            total_required=Decimal("1000.00"),
        )
        payment = MoveInPayment.objects.create(
            settlement=settlement,
            amount=Decimal("1000.00"),
            method=MoveInPayment.METHOD_MANUAL,
            payment_date=self.period_start,
            recorded_by=self.accountant,
            status=MoveInPayment.STATUS_SUCCESS,
        )
        allocation = MoveInPaymentAllocation.objects.create(
            payment=payment,
            charge_category=InvoiceLine.CATEGORY_LETTING_FEE,
            amount=Decimal("1000.00"),
            description="Letting fee",
            etims_invoice_reference="ETIMS-LETTING-PAYMENT-1",
        )
        self.line.etims_invoice_reference = "ETIMS-COMMISSION-PAYMENT-1"
        self.line.save(update_fields=["etims_invoice_reference"])
        self.vat_filing.taxable_amount = Decimal("2000.00")
        self.vat_filing.tax_amount = Decimal("320.00")
        self.vat_filing.save(update_fields=["taxable_amount", "tax_amount"])

        filing_response = self.client.post(
            reverse("accountant-tax-filing-evidence", args=[self.vat_filing.pk]),
            {
                "receipt_reference": "KRA-RETURN-320",
                "evidence": SimpleUploadedFile(
                    "return.pdf",
                    b"%PDF-1.4 return",
                    content_type="application/pdf",
                ),
            },
        )
        self.assertEqual(filing_response.status_code, 200)
        invalid_payment_response = self.client.post(
            reverse("accountant-tax-filing-payment", args=[self.vat_filing.pk]),
            {
                "payment_prn": "KRA-PRN-INVALID",
                "payment_amount": "not-a-number",
                "payment_date": "2026-11-15",
            },
        )
        self.assertEqual(invalid_payment_response.status_code, 400)
        record_remittance_tax_liabilities(
            remittance=self.remittance,
            recorded_by=self.accountant,
        )

        payment_response = self.client.post(
            reverse("accountant-tax-filing-payment", args=[self.vat_filing.pk]),
            {
                "payment_prn": "KRA-PRN-320",
                "payment_amount": "320.00",
                "payment_date": "2026-11-15",
                "payment_evidence": SimpleUploadedFile(
                    "payment.pdf",
                    b"%PDF-1.4 payment receipt",
                    content_type="application/pdf",
                ),
            },
        )

        self.assertEqual(payment_response.status_code, 200, payment_response.content)
        self.vat_filing.refresh_from_db()
        self.assertEqual(self.vat_filing.payment_status, TaxFiling.PAYMENT_STATUS_PAID)
        self.assertEqual(self.vat_filing.payment_prn, "KRA-PRN-320")
        self.assertEqual(self.vat_filing.payment_amount, Decimal("320.00"))
        self.assertEqual(self.vat_filing.payment_source_account.code, "1200")
        self.assertTrue(self.vat_filing.payment_evidence_storage_key)
        self.assertEqual(self.vat_filing.payment_journal.lines.aggregate(
            debit=Sum("debit"),
            credit=Sum("credit"),
        )["debit"], Decimal("320.00"))
        self.assertEqual(
            self.vat_filing.payment_journal.lines.aggregate(
                debit=Sum("debit"),
                credit=Sum("credit"),
            )["credit"],
            Decimal("320.00"),
        )
        self.assertTrue(
            JournalEntry.objects.filter(
                agency=self.agency,
                reference=f"TAX-FILING-{self.vat_filing.pk}-VAT-ACCRUAL",
                lines__account__code="2320",
                lines__credit=Decimal("160.00"),
            ).exists()
        )
        self.assertEqual(allocation.etims_invoice_reference, "ETIMS-LETTING-PAYMENT-1")
        self.assertTrue(AuditLog.objects.filter(action="tax_filing.payment_recorded").exists())
        self.assertEqual(upload_private_object.call_count, 2)

    @patch("users.accountant_tax_exports.upload_private_object")
    def test_filing_requires_schedule_and_evidence_and_is_audited(self, upload_private_object):
        response = self.client.post(
            reverse("accountant-tax-filing-evidence", args=[self.vat_filing.pk]),
            {
                "receipt_reference": "KRA-RECEIPT-1",
                "evidence": SimpleUploadedFile(
                    "receipt.pdf",
                    b"%PDF-1.4 tax receipt",
                    content_type="application/pdf",
                ),
            },
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(upload_private_object.call_count, 0)

        self.line.etims_invoice_reference = "ETIMS-INV-2026-001"
        self.line.save(update_fields=["etims_invoice_reference"])
        response = self.client.post(
            reverse("accountant-tax-filing-evidence", args=[self.vat_filing.pk]),
            {
                "receipt_reference": "KRA-RECEIPT-1",
                "evidence": SimpleUploadedFile(
                    "receipt.pdf",
                    b"%PDF-1.4 tax receipt",
                    content_type="application/pdf",
                ),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.vat_filing.refresh_from_db()
        self.assertEqual(self.vat_filing.status, TaxFiling.STATUS_FILED)
        self.assertEqual(self.vat_filing.receipt_reference, "KRA-RECEIPT-1")
        self.assertTrue(self.vat_filing.evidence_storage_key)
        self.assertEqual(self.vat_filing.filed_by, self.accountant)
        self.assertTrue(AuditLog.objects.filter(action="tax_filing.recorded").exists())
        upload_private_object.assert_called_once()

    def test_tax_exports_are_restricted_to_finance_authorized_staff(self):
        outsider = get_user_model().objects.create_user(
            username="tax-export-outsider",
            password="test-password",
        )
        self.client.force_login(outsider)

        response = self.client.get(
            reverse("accountant-tax-exports"),
            {"period": "2026-10"},
        )

        self.assertEqual(response.status_code, 403)

    def test_mri_csv_export_rejects_missing_landlord_pin(self):
        self.landlord.kra_pin = ""
        self.landlord.save(update_fields=["kra_pin"])

        response = self.client.get(
            reverse("accountant-tax-exports"),
            {"period": "2026-10", "format": "mri_csv"},
        )

        self.assertEqual(response.status_code, 409)
