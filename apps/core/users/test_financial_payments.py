from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from users.financial_payments import post_tenant_payment_accounting
from users.models import (
    Agency,
    Branch,
    Invoice,
    InvoiceLine,
    JournalEntry,
    JournalLine,
    Landlord,
    Payment,
    PaymentAllocation,
    Property,
    Tenancy,
    Tenant,
    Unit,
)


class TenantPaymentAccountingTests(TestCase):
    def setUp(self):
        agency = Agency.objects.create(name="Payment Ledger Test", slug="payment-ledger-test")
        branch = Branch.objects.create(agency=agency, name="Nakuru", town="Nakuru")
        landlord = Landlord.objects.create(
            branch=branch,
            name="Payment Ledger Landlord",
            id_or_registration_number="PL-1",
            phone="254712345678",
        )
        property_obj = Property.objects.create(
            branch=branch,
            landlord=landlord,
            name="Payment Ledger Property",
            property_type="Apartment",
            location="Nakuru",
        )
        unit = Unit.objects.create(property=property_obj, code="PL-01", unit_type="One bedroom")
        tenant = Tenant.objects.create(
            branch=branch,
            tenant_type=Tenant.INDIVIDUAL,
            name="Payment Ledger Tenant",
            phone="254712345679",
            email="payment-ledger@example.test",
        )
        tenancy = Tenancy.objects.create(
            unit=unit,
            tenant=tenant,
            tenancy_type=Tenancy.TYPE_MONTH_TO_MONTH,
            start_date=date(2026, 10, 1),
            due_day=1,
        )
        self.invoice = Invoice.objects.create(
            branch=branch,
            tenancy=tenancy,
            number="PL-INV-1",
            period_start=date(2026, 11, 1),
            period_end=date(2026, 11, 30),
            due_date=date(2026, 11, 1),
            status=Invoice.STATUS_ISSUED,
            total=Decimal("1000.00"),
        )
        InvoiceLine.objects.create(
            invoice=self.invoice,
            charge_type="rent",
            charge_category=InvoiceLine.CATEGORY_BASE_RENT,
            description="Monthly rent",
            amount=Decimal("800.00"),
        )
        InvoiceLine.objects.create(
            invoice=self.invoice,
            charge_type="recurring",
            charge_category=InvoiceLine.CATEGORY_FIXED_UTILITY,
            description="Garbage",
            amount=Decimal("200.00"),
        )
        self.tenant = tenant

    def test_receipt_is_posted_to_suspense_then_reclassified_idempotently(self):
        payment = Payment.objects.create(
            tenant=self.tenant,
            amount=Decimal("900.00"),
            reference="PL-PAY-001",
            source=Payment.SOURCE_MPESA,
            received_at=timezone.now(),
            status=Payment.STATUS_PARTIALLY_ALLOCATED,
            allocated_amount=Decimal("900.00"),
            credit_amount=Decimal("0.00"),
        )
        PaymentAllocation.objects.create(
            payment=payment,
            invoice=self.invoice,
            amount=Decimal("900.00"),
        )

        post_tenant_payment_accounting(payment)
        receipt_entry = JournalEntry.objects.get(
            origin_type="tenant_payment",
            origin_id=str(payment.pk),
        )
        self.assertEqual(receipt_entry.event_type, "tenant_payment")
        self.assertEqual(
            receipt_entry.lines.get(account__code="1000").debit,
            Decimal("900.00"),
        )
        self.assertEqual(
            receipt_entry.lines.get(account__code="2130").credit,
            Decimal("900.00"),
        )

        allocation_entry = JournalEntry.objects.get(
            origin_type="tenant_payment_allocation",
            origin_id=str(payment.pk),
        )
        self.assertEqual(
            allocation_entry.lines.get(account__code="2130").debit,
            Decimal("900.00"),
        )
        reclassified = list(
            allocation_entry.lines.filter(credit__gt=0).values_list(
                "charge_category",
                "credit",
            )
        )
        self.assertEqual(
            reclassified,
            [
                (InvoiceLine.CATEGORY_BASE_RENT, Decimal("800.00")),
                (InvoiceLine.CATEGORY_FIXED_UTILITY, Decimal("100.00")),
            ],
        )
        self.assertEqual(
            JournalLine.objects.filter(
                entry__origin_type="tenant_payment_allocation",
                entry__origin_id=str(payment.pk),
            ).count(),
            3,
        )

        post_tenant_payment_accounting(payment)
        self.assertEqual(
            JournalEntry.objects.filter(
                origin_type="tenant_payment_allocation",
                origin_id=str(payment.pk),
            ).count(),
            1,
        )

    def test_pending_cheque_is_not_journaled_until_cleared(self):
        payment = Payment.objects.create(
            tenant=self.tenant,
            amount=Decimal("500.00"),
            reference="PL-CHEQUE-001",
            source=Payment.SOURCE_CHEQUE,
            instrument_status=Payment.INSTRUMENT_PENDING,
            received_at=timezone.now(),
            status=Payment.STATUS_PARTIALLY_ALLOCATED,
            allocated_amount=Decimal("500.00"),
        )
        PaymentAllocation.objects.create(
            payment=payment,
            invoice=self.invoice,
            amount=Decimal("500.00"),
        )

        self.assertIsNone(post_tenant_payment_accounting(payment))
        self.assertFalse(
            JournalEntry.objects.filter(origin_id=str(payment.pk)).exists()
        )

        payment.instrument_status = Payment.INSTRUMENT_CLEARED
        payment.clearing_date = timezone.localdate()
        payment.save(update_fields=["instrument_status", "clearing_date"])
        post_tenant_payment_accounting(payment)
        receipt_entry = JournalEntry.objects.get(
            origin_type="tenant_payment",
            origin_id=str(payment.pk),
        )
        self.assertEqual(
            timezone.localtime(receipt_entry.effective_at).date(),
            payment.clearing_date,
        )

    def test_deposit_allocation_moves_cash_from_landlord_to_deposit_trust(self):
        deposit_invoice = Invoice.objects.create(
            branch=self.invoice.branch,
            tenancy=self.invoice.tenancy,
            number="PL-INV-DEPOSIT",
            period_start=date(2026, 12, 1),
            period_end=date(2026, 12, 31),
            due_date=date(2026, 12, 1),
            status=Invoice.STATUS_ISSUED,
            total=Decimal("500.00"),
        )
        deposit_line = InvoiceLine.objects.create(
            invoice=deposit_invoice,
            charge_type="deposit",
            charge_category=InvoiceLine.CATEGORY_SECURITY_DEPOSIT,
            description="Security deposit",
            amount=Decimal("500.00"),
        )
        payment = Payment.objects.create(
            tenant=self.tenant,
            amount=Decimal("500.00"),
            reference="PL-PAY-DEPOSIT-001",
            source=Payment.SOURCE_MPESA,
            received_at=timezone.now(),
            status=Payment.STATUS_ALLOCATED,
            allocated_amount=Decimal("500.00"),
        )
        PaymentAllocation.objects.create(
            payment=payment,
            invoice=deposit_invoice,
            invoice_line=deposit_line,
            amount=Decimal("500.00"),
        )

        post_tenant_payment_accounting(payment)

        allocation_entry = JournalEntry.objects.get(
            origin_type="tenant_payment_allocation",
            origin_id=str(payment.pk),
        )
        self.assertEqual(
            allocation_entry.lines.get(account__code="1050").debit,
            Decimal("500.00"),
        )
        self.assertEqual(
            allocation_entry.lines.get(account__code="1000").credit,
            Decimal("500.00"),
        )
