import os
from datetime import date, datetime
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections
from django.db.models import F
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from users.demo_accounts import SEEDED_PORTAL_USERNAMES
from users.management.commands.seed_whatsapp_demo import (
    LANDLORD_NAIROBI_PHONE_ENV,
    PHONE_ENV,
    RESET_CONFIRMATION,
)
from users.models import (
    AccountingPeriodLock,
    Agency,
    BillingNotification,
    DepositAccount,
    Invoice,
    Landlord,
    LandlordRemittance,
    MaintenanceTicket,
    MeterReading,
    Payment,
    PaymentAllocation,
    Property,
    PropertyCaretakerAssignment,
    PropertyExpense,
    RemittanceBatch,
    RemittancePropertyLine,
    TaxFiling,
    Tenant,
    Tenancy,
    Unit,
    UtilityConfiguration,
    UserProfile,
    WhatsAppContact,
)
from users.payment_allocations import invoice_outstanding_amount
from users.tasks import _invoice_reviewers, run_monthly_billing_cycle


class WhatsAppDemoSeedTests(TestCase):
    phones = {
        "caretaker_1": "254700000901",
        "caretaker_2": "254700000902",
        "tenant_1": "254700000903",
        "tenant_2": "254700000904",
    }
    landlord_nairobi_phone = "254700000905"

    def _runtime_environment(self):
        return {
            **{
                PHONE_ENV[slot]: phone
                for slot, phone in self.phones.items()
            },
            LANDLORD_NAIROBI_PHONE_ENV: self.landlord_nairobi_phone,
        }

    @override_settings(
        DEBUG=True,
        AUTH_SMS_BACKEND="users.sms.ConsoleSMSBackend",
    )
    def test_seed_builds_connected_november_data_and_december_drafts_idempotently(self):
        output = StringIO()
        today = date(2026, 11, 30)
        period_start = date(2026, 11, 1)
        next_period_start = date(2026, 12, 1)
        now = timezone.make_aware(datetime(2026, 11, 30, 12, 0))
        demo_password = "local-demo-test'-$with-specials"
        with (
            patch.dict(
                os.environ,
                {
                    **self._runtime_environment(),
                    "LOCAL_DEMO_PASSWORD": demo_password,
                },
            ),
            patch("django.utils.timezone.localdate", return_value=today),
            patch("django.utils.timezone.now", return_value=now),
        ):
            with patch("sys.stdin", StringIO(demo_password)):
                call_command(
                    "seed_whatsapp_demo",
                    portal_password_stdin=True,
                    as_of="2026-11-30",
                    stdout=output,
                )
            director = get_user_model().objects.get(
                username="demo-director@legacyhomes.live"
            )
            self.assertEqual(
                set(
                    get_user_model()
                    .objects.filter(username__in=SEEDED_PORTAL_USERNAMES)
                    .values_list("username", flat=True)
                ),
                set(SEEDED_PORTAL_USERNAMES),
            )
            self.assertTrue(director.has_usable_password())
            self.assertTrue(director.check_password(demo_password))
            agency = Agency.objects.get(slug="legacy-real-estate")
            properties = Property.objects.filter(
                branch__agency=agency,
                name__in=("Legacy Court", "Legacy Villas", "Legacy Flats"),
            )
            court = properties.get(name="Legacy Court")
            villas = properties.get(name="Legacy Villas")
            flats = properties.get(name="Legacy Flats")
            nairobi_landlord = Landlord.objects.get(
                branch__agency=agency,
                email="demo-landlord-nairobi@legacyhomes.live",
            )

            self.assertEqual(properties.count(), 3)
            self.assertEqual(nairobi_landlord.phone, self.landlord_nairobi_phone)
            self.assertEqual(
                nairobi_landlord.portal_user.profile.phone,
                self.landlord_nairobi_phone,
            )
            self.assertEqual(Unit.objects.filter(property__in=properties).count(), 15)
            self.assertEqual(
                Tenancy.objects.filter(
                    unit__property__in=properties,
                    status=Tenancy.STATUS_ACTIVE,
                ).count(),
                12,
            )
            self.assertEqual(
                DepositAccount.objects.filter(
                    tenancy__unit__property__in=properties,
                ).count(),
                12,
            )
            self.assertFalse(
                DepositAccount.objects.filter(
                    tenancy__unit__property__in=properties,
                ).exclude(balance=F("target_amount")).exists()
            )

            november_invoices = Invoice.objects.filter(
                tenancy__unit__property__in=properties,
                period_start=period_start,
            )
            december_invoices = Invoice.objects.filter(
                tenancy__unit__property__in=properties,
                period_start=next_period_start,
            )
            self.assertEqual(november_invoices.count(), 12)
            self.assertTrue(
                all(invoice.status == Invoice.STATUS_ISSUED for invoice in november_invoices)
            )
            self.assertEqual(december_invoices.count(), 12)
            self.assertTrue(
                all(invoice.status == Invoice.STATUS_DRAFT for invoice in december_invoices)
            )
            for invoice in november_invoices:
                self.assertEqual(invoice_outstanding_amount(invoice), Decimal("0.00"))
                self.assertEqual(
                    sum(
                        invoice.payment_allocations.values_list("amount", flat=True),
                        Decimal("0.00"),
                    ),
                    invoice.total,
                )

            for property_obj in (court, flats):
                invoices = list(
                    december_invoices.filter(tenancy__unit__property=property_obj)
                )
                self.assertGreater(len({invoice.total for invoice in invoices}), 1)
                for invoice in invoices:
                    water_line = invoice.lines.get(description="Water")
                    reading = MeterReading.objects.get(
                        pk=water_line.metadata["meter_reading_id"]
                    )
                    utility = UtilityConfiguration.objects.get(
                        pk=water_line.metadata["utility_id"]
                    )
                    usage = reading.current_value - reading.previous_value
                    self.assertEqual(
                        water_line.amount,
                        (usage * utility.rate_per_unit).quantize(Decimal("0.01")),
                    )
                    previous_reading = MeterReading.objects.get(
                        unit=reading.unit,
                        meter=reading.meter,
                        period=period_start,
                    )
                    self.assertEqual(reading.previous_value, previous_reading.current_value)

            villas_amounts = set(
                december_invoices.filter(
                    tenancy__unit__property=villas
                ).values_list("total", flat=True)
            )
            self.assertEqual(villas_amounts, {Decimal("63250.00")})
            self.assertEqual(
                MeterReading.objects.filter(period=period_start).count(),
                8,
            )
            self.assertEqual(
                MeterReading.objects.filter(period=next_period_start).count(),
                8,
            )
            self.assertFalse(
                UtilityConfiguration.objects.filter(
                    unit__property=villas,
                    utility_type=UtilityConfiguration.UTILITY_WATER,
                    effective_to__isnull=True,
                ).exists()
            )

            self.assertEqual(
                court.caretakers.get().username,
                "demo-caretaker@legacyhomes.live",
            )
            self.assertEqual(
                flats.caretakers.get().username,
                "demo-caretaker@legacyhomes.live",
            )
            self.assertEqual(
                villas.caretakers.get().username,
                "demo-caretaker-nakuru@legacyhomes.live",
            )
            self.assertTrue(any(profile.phone for profile in _invoice_reviewers(court)))
            self.assertEqual(
                PropertyCaretakerAssignment.objects.filter(
                    property__branch__agency=agency,
                    ended_at__isnull=True,
                ).count(),
                3,
            )

            self.assertEqual(
                MaintenanceTicket.objects.filter(
                    property__branch__agency=agency,
                    status=MaintenanceTicket.STATUS_CLOSED,
                ).count(),
                3,
            )
            self.assertEqual(
                PropertyExpense.objects.filter(
                    property__branch__agency=agency,
                    status=PropertyExpense.STATUS_PAID,
                ).count(),
                6,
            )
            self.assertEqual(
                PropertyExpense.objects.filter(
                    property__branch__agency=agency,
                    effective_from__lt=period_start,
                    expense_period=period_start,
                ).count(),
                3,
            )
            self.assertEqual(
                PropertyExpense.objects.filter(
                    property__branch__agency=agency,
                    expense_period=period_start,
                ).count(),
                6,
            )

            batch = RemittanceBatch.objects.get(
                agency=agency,
                period_start=period_start,
            )
            self.assertEqual(batch.status, RemittanceBatch.STATUS_COMPLETE)
            self.assertTrue(
                AccountingPeriodLock.objects.get(
                    agency=agency,
                    period_start=period_start,
                ).is_locked
            )
            filings = TaxFiling.objects.filter(
                agency=agency,
                period_start=period_start,
            )
            self.assertEqual(
                set(filings.values_list("tax_type", flat=True)),
                {TaxFiling.TAX_VAT, TaxFiling.TAX_MRI_WITHHELD},
            )
            self.assertTrue(
                all(filing.status == TaxFiling.STATUS_READY for filing in filings)
            )
            self.assertEqual(
                sum(
                    RemittancePropertyLine.objects.filter(
                        remittance__landlord__branch__agency=agency,
                        remittance__period_start=period_start,
                    ).values_list("base_rent_collected", flat=True),
                    start=Decimal("0.00"),
                ),
                Decimal("603000.00"),
            )

            for slot, phone in self.phones.items():
                profile = UserProfile.objects.get(phone=phone)
                self.assertEqual(
                    profile.user.username,
                    {
                        "caretaker_1": "demo-caretaker@legacyhomes.live",
                        "caretaker_2": "demo-caretaker-nakuru@legacyhomes.live",
                        "tenant_1": "demo-tenant@legacyhomes.live",
                        "tenant_2": "demo-whatsapp-tenant-02@legacyhomes.live",
                    }[slot],
                )
            for phone in self.phones.values():
                self.assertNotIn(phone, output.getvalue())
                self.assertFalse(WhatsAppContact.objects.filter(wa_id=phone).exists())

            initial_counts = (
                Property.objects.filter(branch__agency=agency).count(),
                Unit.objects.filter(property__branch__agency=agency).count(),
                Tenant.objects.filter(branch__agency=agency).count(),
                Tenancy.objects.filter(unit__property__branch__agency=agency).count(),
                Invoice.objects.filter(branch__agency=agency).count(),
                TaxFiling.objects.filter(agency=agency).count(),
                LandlordRemittance.objects.filter(
                    landlord__branch__agency=agency,
                ).count(),
                Payment.objects.filter(tenant__branch__agency=agency).count(),
                PaymentAllocation.objects.filter(
                    invoice__tenancy__unit__property__branch__agency=agency,
                ).count(),
                MeterReading.objects.filter(
                    unit__property__branch__agency=agency,
                ).count(),
            )
            call_command(
                "seed_whatsapp_demo",
                as_of="2026-11-30",
                stdout=StringIO(),
            )
            repeated_counts = (
                Property.objects.filter(branch__agency=agency).count(),
                Unit.objects.filter(property__branch__agency=agency).count(),
                Tenant.objects.filter(branch__agency=agency).count(),
                Tenancy.objects.filter(unit__property__branch__agency=agency).count(),
                Invoice.objects.filter(branch__agency=agency).count(),
                TaxFiling.objects.filter(agency=agency).count(),
                LandlordRemittance.objects.filter(
                    landlord__branch__agency=agency,
                ).count(),
                Payment.objects.filter(tenant__branch__agency=agency).count(),
                PaymentAllocation.objects.filter(
                    invoice__tenancy__unit__property__branch__agency=agency,
                ).count(),
                MeterReading.objects.filter(
                    unit__property__branch__agency=agency,
                ).count(),
            )
            self.assertEqual(repeated_counts, initial_counts)

        with (
            patch(
                "users.tasks.timezone.localdate",
                return_value=next_period_start,
            ),
            patch(
                "users.tasks.timezone.localtime",
                return_value=timezone.make_aware(datetime(2026, 12, 1, 10, 0)),
            ),
        ):
            summary = run_monthly_billing_cycle()
        self.assertEqual(summary["drafts_published"], 12)
        self.assertFalse(summary["held"])
        self.assertEqual(
            Invoice.objects.filter(
                tenancy__unit__property__branch__agency__slug="legacy-real-estate",
                period_start=next_period_start,
                status=Invoice.STATUS_ISSUED,
            ).count(),
            12,
        )
        self.assertGreaterEqual(summary["tenant_publication_notices"], 12)
        self.assertGreater(summary["staff_publication_notices"], 0)
        self.assertGreater(
            BillingNotification.objects.filter(
                property__branch__agency__slug="legacy-real-estate",
                period_start=next_period_start,
                notification_type=BillingNotification.TYPE_INVOICES_PUBLISHED,
            ).count(),
            0,
        )

    def test_seed_requires_all_private_whatsapp_phone_settings_before_writing(self):
        env = self._runtime_environment()
        env[PHONE_ENV["tenant_2"]] = ""
        before = Property.objects.count()

        with patch.dict(os.environ, env):
            with self.assertRaises(CommandError):
                call_command("seed_whatsapp_demo", stdout=StringIO())

        self.assertEqual(Property.objects.count(), before)

    def test_seed_rejects_empty_portal_password_from_stdin_before_writing(self):
        before = Property.objects.count()

        with patch("sys.stdin", StringIO("")):
            with self.assertRaisesRegex(CommandError, "cannot be empty"):
                call_command("seed_whatsapp_demo", portal_password_stdin=True)

        self.assertEqual(Property.objects.count(), before)

    def test_seed_requires_distinct_nairobi_landlord_phone_before_writing(self):
        env = self._runtime_environment()
        env[LANDLORD_NAIROBI_PHONE_ENV] = self.phones["tenant_1"]
        before = Property.objects.count()

        with patch.dict(os.environ, env):
            with self.assertRaises(CommandError):
                call_command("seed_whatsapp_demo", stdout=StringIO())

        self.assertEqual(Property.objects.count(), before)

    def test_reset_requires_runtime_opt_in_and_confirmation_before_deleting(self):
        agency = Agency.objects.create(name="Existing data", slug="existing-data")
        command_options = {
            "reset_database": True,
            "confirm_reset": RESET_CONFIRMATION,
            "confirm_database": str(connections["default"].settings_dict["NAME"]),
            "as_of": "2026-11-30",
        }

        with patch.dict(os.environ, {"DEMO_DATABASE_RESET_ENABLED": "0"}):
            with self.assertRaisesRegex(CommandError, "Database reset is disabled"):
                call_command("seed_whatsapp_demo", **command_options)
        self.assertTrue(Agency.objects.filter(pk=agency.pk).exists())

        with patch.dict(os.environ, {"DEMO_DATABASE_RESET_ENABLED": "1"}):
            with self.assertRaisesRegex(CommandError, "requires --confirm-reset"):
                call_command(
                    "seed_whatsapp_demo",
                    **{**command_options, "confirm_reset": "wrong"},
                )
        self.assertTrue(Agency.objects.filter(pk=agency.pk).exists())

        with patch.dict(os.environ, {"DEMO_DATABASE_RESET_ENABLED": "1"}):
            with self.assertRaisesRegex(CommandError, "connected database name"):
                call_command(
                    "seed_whatsapp_demo",
                    **{**command_options, "confirm_database": "wrong-database"},
                )
        self.assertTrue(Agency.objects.filter(pk=agency.pk).exists())

    def test_reset_rejects_non_iso_date_before_deleting(self):
        agency = Agency.objects.create(name="Existing data", slug="existing-data")
        with (
            patch.dict(os.environ, {"DEMO_DATABASE_RESET_ENABLED": "1"}),
            self.assertRaisesRegex(CommandError, "--as-of must be a valid YYYY-MM-DD"),
        ):
            call_command(
                "seed_whatsapp_demo",
                reset_database=True,
                confirm_reset=RESET_CONFIRMATION,
                as_of="not-a-date",
            )
        self.assertTrue(Agency.objects.filter(pk=agency.pk).exists())


class WhatsAppDemoSeedResetTests(TransactionTestCase):
    phones = WhatsAppDemoSeedTests.phones
    landlord_nairobi_phone = WhatsAppDemoSeedTests.landlord_nairobi_phone

    @override_settings(
        DEBUG=True,
        AUTH_SMS_BACKEND="users.sms.ConsoleSMSBackend",
    )
    def test_confirmed_reset_replaces_database_with_fixed_date_demo_seed(self):
        Agency.objects.create(name="Old staging data", slug="old-staging-data")
        environment = {
            **{
                PHONE_ENV[slot]: phone
                for slot, phone in self.phones.items()
            },
            LANDLORD_NAIROBI_PHONE_ENV: self.landlord_nairobi_phone,
            "DEMO_DATABASE_RESET_ENABLED": "1",
        }

        with patch.dict(os.environ, environment):
            call_command(
                "seed_whatsapp_demo",
                reset_database=True,
                confirm_reset=RESET_CONFIRMATION,
                confirm_database=str(connections["default"].settings_dict["NAME"]),
                as_of="2026-11-30",
                portal_password="test-password",
                stdout=StringIO(),
            )

        self.assertFalse(Agency.objects.filter(slug="old-staging-data").exists())
        agency = Agency.objects.get(slug="legacy-real-estate")
        self.assertEqual(
            Property.objects.filter(branch__agency=agency).count(),
            3,
        )
        self.assertEqual(
            Invoice.objects.filter(
                branch__agency=agency,
                period_start=date(2026, 11, 1),
                status=Invoice.STATUS_ISSUED,
            ).count(),
            12,
        )
        self.assertEqual(
            Invoice.objects.filter(
                branch__agency=agency,
                period_start=date(2026, 12, 1),
                status=Invoice.STATUS_DRAFT,
            ).count(),
            12,
        )


class DemoPortalPasswordResetTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        for username in SEEDED_PORTAL_USERNAMES:
            user_model.objects.create_user(username=username, password="old-password")
        self.unrelated_user = user_model.objects.create_user(
            username="unrelated@legacyhomes.live",
            password="unchanged-password",
        )

    def test_reset_updates_all_and_only_seeded_demo_accounts(self):
        new_password = "new-shared-demo-password"
        with patch("sys.stdin", StringIO(new_password)):
            call_command(
                "reset_demo_portal_password",
                password_stdin=True,
                stdout=StringIO(),
            )

        user_model = get_user_model()
        for username in SEEDED_PORTAL_USERNAMES:
            self.assertTrue(
                user_model.objects.get(username=username).check_password(new_password)
            )
        self.unrelated_user.refresh_from_db()
        self.assertTrue(self.unrelated_user.check_password("unchanged-password"))

    def test_reset_rejects_missing_seed_account_without_partial_changes(self):
        missing_username = SEEDED_PORTAL_USERNAMES[-1]
        get_user_model().objects.filter(username=missing_username).delete()

        with (
            patch("sys.stdin", StringIO("new-shared-demo-password")),
            self.assertRaisesRegex(
                CommandError, "expected seeded accounts are missing"
            ),
        ):
            call_command("reset_demo_portal_password", password_stdin=True)

        first_user = get_user_model().objects.get(username=SEEDED_PORTAL_USERNAMES[0])
        self.assertTrue(first_user.check_password("old-password"))

    def test_reset_requires_non_empty_password_stdin(self):
        with self.assertRaisesRegex(CommandError, "Use --password-stdin"):
            call_command("reset_demo_portal_password")

        with (
            patch("sys.stdin", StringIO("")),
            self.assertRaisesRegex(CommandError, "cannot be empty"),
        ):
            call_command("reset_demo_portal_password", password_stdin=True)
