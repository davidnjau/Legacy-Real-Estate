from datetime import date, datetime
from datetime import timezone as datetime_timezone
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from users.financial_ledger import (
    ensure_default_chart_of_accounts,
    finalize_bank_reconciliation,
    lock_accounting_period,
    post_journal_entry,
    record_pot_transfer,
    reverse_journal_entry,
)
from users.models import (
    Agency,
    BankReconciliation,
    ChartOfAccount,
    LedgerPot,
    SubLedgerType,
)
from users.move_in_accounting import _move_in_charge_targets, first_month_rent_amount
from users.tasks import _monthly_invoice_draft_day


class FinancialLedgerTests(TestCase):
    def setUp(self):
        self.agency = Agency.objects.create(name="Ledger Test", slug="ledger-test")
        self.user = get_user_model().objects.create_user(
            username="ledger-user",
            password="test-password",
        )
        self.trust_bank = self._account(
            "1000",
            "Trust bank",
            "asset",
            LedgerPot.LANDLORD_TRUST,
            True,
        )
        self.operating_bank = self._account(
            "1010",
            "Operating bank",
            "asset",
            LedgerPot.AGENCY_INCOME,
            True,
        )
        self.landlord_payable = self._account(
            "2000",
            "Landlord payable",
            "liability",
            LedgerPot.LANDLORD_TRUST,
        )

    def _account(self, code, name, account_type, pot, is_bank=False):
        return ChartOfAccount.objects.create(
            agency=self.agency,
            code=code,
            name=name,
            account_type=account_type,
            pot=pot,
            is_bank_account=is_bank,
        )

    def _effective_at(self, day=5):
        return datetime(2026, 1, day, 12, 0, tzinfo=datetime_timezone.utc)

    def test_posts_only_balanced_entries_and_makes_posted_entry_immutable(self):
        entry = post_journal_entry(
            agency=self.agency,
            reference="PAY-1",
            event_type="tenant_payment",
            description="Tenant rent receipt",
            effective_at=self._effective_at(),
            created_by=self.user,
            lines=[
                {"account": self.trust_bank, "debit": Decimal("100.00")},
                {"account": self.landlord_payable, "credit": Decimal("100.00")},
            ],
        )

        self.assertIsNotNone(entry.posted_at)
        self.assertEqual(entry.lines.count(), 2)
        self.assertEqual(
            set(entry.lines.values_list("sub_ledger_type", flat=True)),
            {SubLedgerType.MONTHLY},
        )
        with self.assertRaises(ValidationError):
            entry.description = "Changed after posting"
            entry.save()

    def test_rejects_unbalanced_or_cross_agency_entries(self):
        with self.assertRaises(ValidationError):
            post_journal_entry(
                agency=self.agency,
                reference="UNBALANCED",
                event_type="tenant_payment",
                description="Unbalanced",
                effective_at=self._effective_at(),
                lines=[
                    {"account": self.trust_bank, "debit": Decimal("100.00")},
                    {"account": self.landlord_payable, "credit": Decimal("99.00")},
                ],
            )

        other_agency = Agency.objects.create(name="Other Agency", slug="other-agency")
        foreign_account = ChartOfAccount.objects.create(
            agency=other_agency,
            code="2000",
            name="Foreign payable",
            account_type="liability",
            pot=LedgerPot.LANDLORD_TRUST,
        )
        with self.assertRaises(ValidationError):
            post_journal_entry(
                agency=self.agency,
                reference="CROSS-AGENCY",
                event_type="tenant_payment",
                description="Cross-agency",
                effective_at=self._effective_at(),
                lines=[
                    {"account": self.trust_bank, "debit": Decimal("100.00")},
                    {"account": foreign_account, "credit": Decimal("100.00")},
                ],
            )

    def test_reversal_posts_opposite_lines_in_an_open_period(self):
        original = post_journal_entry(
            agency=self.agency,
            reference="PAY-2",
            event_type="tenant_payment",
            description="Tenant rent receipt",
            effective_at=self._effective_at(),
            created_by=self.user,
            lines=[
                {"account": self.trust_bank, "debit": Decimal("80.00")},
                {"account": self.landlord_payable, "credit": Decimal("80.00")},
            ],
        )

        reversal = reverse_journal_entry(
            entry=original,
            reference="REV-PAY-2",
            effective_at=self._effective_at(6),
            reason="Duplicate receipt",
            created_by=self.user,
        )

        self.assertEqual(reversal.reversal_of_id, original.pk)
        self.assertEqual(
            set(reversal.lines.values_list("sub_ledger_type", flat=True)),
            {SubLedgerType.MONTHLY},
        )
        self.assertEqual(
            list(reversal.lines.values_list("debit", "credit")),
            [(Decimal("0.00"), Decimal("80.00")), (Decimal("80.00"), Decimal("0.00"))],
        )
        with self.assertRaises(ValidationError):
            reverse_journal_entry(
                entry=original,
                reference="REV-PAY-2-AGAIN",
                effective_at=self._effective_at(7),
                reason="Duplicate receipt",
                created_by=self.user,
            )

    def test_pot_transfer_reconciled_close_gate_and_locked_period(self):
        transfer = record_pot_transfer(
            from_account=self.trust_bank,
            to_account=self.operating_bank,
            amount="25.00",
            reference="MOVE-1",
            transferred_at=self._effective_at(),
            transferred_by=self.user,
        )
        self.assertEqual(transfer.journal_entry.lines.count(), 2)
        self.assertEqual(
            record_pot_transfer(
                from_account=self.trust_bank,
                to_account=self.operating_bank,
                amount="25.00",
                reference="MOVE-1",
                transferred_at=self._effective_at(),
                transferred_by=self.user,
            ).pk,
            transfer.pk,
        )

        reconciliation = BankReconciliation.objects.create(
            account=self.trust_bank,
            period_start=date(2026, 1, 1),
            period_end=date(2026, 1, 31),
            opening_balance=Decimal("100.00"),
            statement_closing_balance=Decimal("125.00"),
            ledger_closing_balance=Decimal("125.00"),
        )
        finalize_bank_reconciliation(reconciliation=reconciliation, reconciled_by=self.user)
        operating_reconciliation = BankReconciliation.objects.create(
            account=self.operating_bank,
            period_start=date(2026, 1, 1),
            period_end=date(2026, 1, 31),
            opening_balance=Decimal("0.00"),
            statement_closing_balance=Decimal("25.00"),
            ledger_closing_balance=Decimal("25.00"),
        )
        finalize_bank_reconciliation(
            reconciliation=operating_reconciliation,
            reconciled_by=self.user,
        )
        period_lock = lock_accounting_period(
            agency=self.agency,
            period_start=date(2026, 1, 1),
            period_end=date(2026, 1, 31),
        )
        self.assertTrue(period_lock.is_locked)
        with self.assertRaises(ValidationError):
            post_journal_entry(
                agency=self.agency,
                reference="LOCKED-PERIOD",
                event_type="tenant_payment",
                description="Attempt to post into a closed month",
                effective_at=self._effective_at(),
                lines=[
                    {"account": self.trust_bank, "debit": Decimal("10.00")},
                    {"account": self.landlord_payable, "credit": Decimal("10.00")},
                ],
            )

    def test_default_accounts_use_three_pots_and_separate_deposit_cash(self):
        accounts = ensure_default_chart_of_accounts(self.agency)

        self.assertEqual(
            {
                code: accounts[code].pot
                for code in ("1000", "1050", "1100", "2000", "2100", "2210")
            },
            {
                "1000": LedgerPot.LANDLORD_TRUST,
                "1050": LedgerPot.DEPOSIT_TRUST,
                "1100": LedgerPot.AGENCY_INCOME,
                "2000": LedgerPot.LANDLORD_TRUST,
                "2100": LedgerPot.DEPOSIT_TRUST,
                "2210": LedgerPot.DEPOSIT_TRUST,
            },
        )
        self.assertEqual(
            set(ChartOfAccount.objects.filter(agency=self.agency).values_list("pot", flat=True)),
            set(LedgerPot.values),
        )

    def test_move_in_and_move_out_events_use_their_subledgers(self):
        for event_type, expected in (
            ("move_in_payment", SubLedgerType.MOVE_IN),
            ("move_out_payout", SubLedgerType.MOVE_OUT),
        ):
            entry = post_journal_entry(
                agency=self.agency,
                reference=f"SUBLEDGER-{event_type}",
                event_type=event_type,
                description=f"Test {event_type}",
                effective_at=self._effective_at(),
                lines=[
                    {"account": self.trust_bank, "debit": Decimal("12.00")},
                    {"account": self.landlord_payable, "credit": Decimal("12.00")},
                ],
            )
            self.assertEqual(
                set(entry.lines.values_list("sub_ledger_type", flat=True)),
                {expected},
            )

    def test_billing_cutoff_matches_month_end_rules(self):
        self.assertEqual(_monthly_invoice_draft_day(2026, 1), 30)
        self.assertEqual(_monthly_invoice_draft_day(2026, 4), 30)
        self.assertEqual(_monthly_invoice_draft_day(2028, 2), 28)
        self.assertEqual(_monthly_invoice_draft_day(2027, 2), 27)

    def test_monthly_remittance_is_scheduled_for_0005_eat_on_the_tenth(self):
        schedule = settings.CELERY_BEAT_SCHEDULE["generate-monthly-remittances"]["schedule"]

        self.assertEqual(settings.CELERY_TIMEZONE, "Africa/Nairobi")
        self.assertEqual(schedule.minute, {5})
        self.assertEqual(schedule.hour, {0})
        self.assertEqual(schedule.day_of_month, {10})
    def test_move_in_payment_waterfall_orders_deposits_utilities_rent_then_fee(self):
        settlement = type(
            "Settlement",
            (),
            {
                "deposit_amount": Decimal("500.00"),
                "water_deposit_amount": Decimal("0.00"),
                "utility_deposit_amount": Decimal("1000.00"),
                "utility_deposits": [
                    {"name": "Water deposit", "amount": "500.00"},
                    {"name": "Garbage deposit", "amount": "500.00"},
                ],
                "garbage_amount": Decimal("100.00"),
                "utility_charges": [],
                "rent_amount": Decimal("3000.00"),
                "expected_move_in_date": date(2026, 3, 16),
                "total_required": Decimal("3198.39"),
                "move_in_letting_fee": Decimal("50.00"),
            },
        )()

        targets = _move_in_charge_targets(settlement)

        self.assertEqual(
            [target[0] for target in targets],
            [
                "security_deposit",
                "utility_deposit",
                "utility_deposit",
                "fixed_utility",
                "base_rent",
                "letting_fee",
            ],
        )
        self.assertEqual(targets[-2][2], first_month_rent_amount(3000, date(2026, 3, 16)))
        self.assertEqual(sum((target[2] for target in targets), Decimal("0.00")), Decimal("3198.39"))

