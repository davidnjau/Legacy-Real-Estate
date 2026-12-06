"""Seed a repeatable, one-month-old staging agency and WhatsApp demo accounts."""

import hashlib
import os
import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, connections, transaction
from django.db.models import Q
from django.utils import timezone

from users.billing import generate_monthly_invoice
from users.financial_ledger import ensure_default_chart_of_accounts
from users.financial_payments import post_tenant_payment_accounting
from users.financial_remittances import (
    generate_monthly_remittances,
    record_property_expense_payment,
)
from users.payment_allocations import invoice_outstanding_amount
from users.models import (
    AccountingPeriodLock,
    Agency,
    AgencyMembership,
    AgencySettings,
    Branch,
    ConversationState,
    DepositAccount,
    DepositEntry,
    Invoice,
    Landlord,
    ManagementAgreement,
    MaintenanceTicket,
    MeterReading,
    MoveInSettlement,
    MoveOutNotice,
    Payment,
    PaymentAllocation,
    Property,
    PropertyCaretakerAssignment,
    PropertyExpense,
    PropertyRecurringCharge,
    PropertyUnitType,
    PropertyUnitTypeUtility,
    Receipt,
    RemittanceBatch,
    TaxConfiguration,
    Tenant,
    Tenancy,
    Unit,
    UnitCharge,
    UtilityConfiguration,
    UserProfile,
    WhatsAppContact,
)
from users.roles import (
    BRANCH_MANAGER_ROLE,
    CARETAKER_ROLE,
    LANDLORD_PORTAL_ROLE,
    SUPER_ADMIN_ROLE,
    TENANT_PORTAL_ROLE,
)

AGENCY_NAME = "Legacy Real Estate"
AGENCY_SLUG = "legacy-real-estate"
VERIFICATION_NOTICE = (
    "STAGING DEMO ONLY: illustrative rates; verify tax treatment with a "
    "qualified tax advisor before relying on any report."
)
PHONE_ENV = {
    "caretaker_1": "WHATSAPP_DEMO_CARETAKER_PHONE_1",
    "caretaker_2": "WHATSAPP_DEMO_CARETAKER_PHONE_2",
    "tenant_1": "WHATSAPP_DEMO_TENANT_PHONE_1",
    "tenant_2": "WHATSAPP_DEMO_TENANT_PHONE_2",
}
LANDLORD_NAIROBI_PHONE_ENV = "DEMO_LANDLORD_NAIROBI_PHONE"
RESET_CONFIRMATION = "RESET-LEGACY-REAL-ESTATE-DEMO"
PHONE_ACCOUNT = {
    "caretaker_1": "demo-caretaker@legacyhomes.live",
    "caretaker_2": "demo-caretaker-nakuru@legacyhomes.live",
    "tenant_1": "demo-tenant@legacyhomes.live",
    "tenant_2": "demo-whatsapp-tenant-02@legacyhomes.live",
    "landlord_nairobi": "demo-landlord-nairobi@legacyhomes.live",
}
LEGACY_DEMO_USERNAMES = {
    "demo-director@legacyhomes.live",
    "demo-manager@legacyhomes.live",
    "demo-accountant@legacyhomes.live",
    "demo-officer@legacyhomes.live",
    "demo-caretaker@legacyhomes.live",
    "demo-caretaker-nakuru@legacyhomes.live",
    "demo-landlord@legacyhomes.live",
    "demo-landlord-nairobi@legacyhomes.live",
    "demo-tenant@legacyhomes.live",
    "demo-whatsapp-tenant-02@legacyhomes.live",
    "kimani.demo@legacyhomes.live",
    "brian.demo@legacyhomes.live",
    "pekim.demo@legacyhomes.live",
}

BRANCHES = {
    "nairobi": ("Nairobi", "Nairobi"),
    "nakuru": ("Nakuru", "Nakuru"),
}
PROPERTIES = {
    "court": {
        "name": "Legacy Court",
        "branch": "nairobi",
        "landlord": "nairobi",
        "property_type": "Apartment",
        "location": "Kilimani, Nairobi",
        "address": "Kilimani Road, Nairobi (staging demo)",
        "tax_classification": Property.TAX_CLASSIFICATION_RESIDENTIAL,
        "billing_mode": Property.BILLING_MODE_METERED_WATER,
        "rent_due_day": 5,
        "default_unit_type": "2 Bedroom",
        "default_rent": Decimal("55000.00"),
        "security_deposit": Decimal("55000.00"),
        "water_deposit": Decimal("2000.00"),
        "default_garbage_charge": Decimal("1500.00"),
        "default_water_rate": Decimal("125.00"),
        "service_charge": Decimal("150.00"),
        "water_rate": Decimal("125.00"),
        "expected_unit_count": 5,
        "amenities": ["Secure parking", "Lift", "Water storage"],
        "house_rules": {"quiet_hours": "10pm-6am", "pets": "By approval"},
        "handover_items": ["Keys", "Water meter reading"],
    },
    "villas": {
        "name": "Legacy Villas",
        "branch": "nairobi",
        "landlord": "nairobi",
        "property_type": "Townhouse",
        "location": "Lang'ata, Nairobi",
        "address": "Lang'ata Road, Nairobi (staging demo)",
        "tax_classification": Property.TAX_CLASSIFICATION_RESIDENTIAL,
        "billing_mode": Property.BILLING_MODE_FIXED_UTILITIES,
        "rent_due_day": 10,
        "default_unit_type": "2 Bedroom",
        "default_rent": Decimal("62000.00"),
        "security_deposit": Decimal("62000.00"),
        "water_deposit": Decimal("0.00"),
        "default_garbage_charge": Decimal("1000.00"),
        "default_water_rate": Decimal("0.00"),
        "service_charge": Decimal("250.00"),
        "water_rate": Decimal("0.00"),
        "expected_unit_count": 5,
        "amenities": ["Shared garden", "Secure parking"],
        "house_rules": {"quiet_hours": "10pm-6am", "pets": "By approval"},
        "handover_items": ["Keys", "Electricity meter reading"],
    },
    "flats": {
        "name": "Legacy Flats",
        "branch": "nakuru",
        "landlord": "nakuru",
        "property_type": "Apartment",
        "location": "Section 58, Nakuru",
        "address": "Section 58, Nakuru (staging demo)",
        "tax_classification": Property.TAX_CLASSIFICATION_RESIDENTIAL,
        "billing_mode": Property.BILLING_MODE_METERED_WATER,
        "rent_due_day": 5,
        "default_unit_type": "2 Bedroom",
        "default_rent": Decimal("42000.00"),
        "security_deposit": Decimal("42000.00"),
        "water_deposit": Decimal("1500.00"),
        "default_garbage_charge": Decimal("800.00"),
        "default_water_rate": Decimal("95.00"),
        "service_charge": Decimal("150.00"),
        "water_rate": Decimal("95.00"),
        "expected_unit_count": 5,
        "amenities": ["Secure parking", "Water storage"],
        "house_rules": {"quiet_hours": "10pm-6am", "pets": "By approval"},
        "handover_items": ["Keys", "Water meter reading"],
    },
}

TENANTS = {
    "01": {
        "name": "Jane Demo",
        "email": "demo-tenant@legacyhomes.live",
        "identity": "DEMO-TENANT-01",
        "phone_slot": "tenant_1",
        "occupation": "Accountant",
        "employer": "Demo Services",
    },
    "02": {
        "name": "Brian Demo",
        "email": "demo-tenant-02@legacyhomes.live",
        "identity": "DEMO-TENANT-02",
        "occupation": "Teacher",
        "employer": "Nakuru Academy",
    },
    "03": {
        "name": "Amina Demo",
        "email": "demo-tenant-03@legacyhomes.live",
        "identity": "DEMO-TENANT-03",
        "occupation": "Designer",
        "employer": "Independent",
    },
    "04": {
        "name": "Peter Demo",
        "email": "demo-tenant-04@legacyhomes.live",
        "identity": "DEMO-TENANT-04",
        "occupation": "Engineer",
        "employer": "Demo Works",
    },
    "05": {
        "name": "Grace Demo",
        "email": "demo-tenant-05@legacyhomes.live",
        "identity": "DEMO-TENANT-05",
        "occupation": "Nurse",
        "employer": "Demo Clinic",
    },
    "06": {
        "name": "Noah Demo",
        "email": "demo-tenant-06@legacyhomes.live",
        "identity": "DEMO-TENANT-06",
        "occupation": "Analyst",
        "employer": "Demo Analytics",
    },
    "07": {
        "name": "Lydia Demo",
        "email": "demo-tenant-07@legacyhomes.live",
        "identity": "DEMO-TENANT-07",
        "occupation": "Consultant",
        "employer": "Independent",
    },
    "08": {
        "name": "Daniel Demo",
        "email": "demo-whatsapp-tenant-02@legacyhomes.live",
        "identity": "DEMO-TENANT-08",
        "phone_slot": "tenant_2",
        "occupation": "Accountant",
        "employer": "Demo Holdings",
    },
    "09": {
        "name": "Faith Demo",
        "email": "demo-tenant-09@legacyhomes.live",
        "identity": "DEMO-TENANT-09",
        "occupation": "Administrator",
        "employer": "Demo College",
    },
    "10": {
        "name": "Nakuru Demo Ltd",
        "email": "demo-company-tenant@legacyhomes.live",
        "identity": "DEMO-COMPANY-10",
        "tenant_type": Tenant.COMPANY,
        "company_registration_number": "DEMO-REG-10",
        "contact_person": "Mary Demo",
        "occupation": "Property Manager",
        "employer": "Nakuru Demo Ltd",
    },
    "11": {
        "name": "Samuel Demo",
        "email": "demo-tenant-11@legacyhomes.live",
        "identity": "DEMO-TENANT-11",
        "occupation": "Technician",
        "employer": "Nakuru Demo Services",
    },
    "12": {
        "name": "Esther Demo",
        "email": "demo-tenant-12@legacyhomes.live",
        "identity": "DEMO-TENANT-12",
        "occupation": "Administrator",
        "employer": "Legacy Demo Group",
    },
}

UNITS = (
    ("court", "C101", "2 Bedroom", 2, "55000.00", Unit.STATUS_OCCUPIED, "01", 120, "month_to_month", None, Payment.SOURCE_MPESA),
    ("court", "C102", "2 Bedroom", 2, "55000.00", Unit.STATUS_OCCUPIED, "02", 100, "fixed_term", None, Payment.SOURCE_BANK),
    ("court", "C103", "1 Bedroom 42k", 1, "42000.00", Unit.STATUS_OCCUPIED, "03", 90, "month_to_month", None, Payment.SOURCE_CASH),
    ("court", "C104", "1 Bedroom 38k", 1, "38000.00", Unit.STATUS_OCCUPIED, "04", 80, "month_to_month", None, Payment.SOURCE_MPESA),
    ("court", "C105", "2 Bedroom", 2, "55000.00", Unit.STATUS_VACANT, None, 0, None, None, None),
    ("villas", "V1", "2 Bedroom 62k", 2, "62000.00", Unit.STATUS_VACANT, None, 0, None, None, None),
    ("villas", "V101", "2 Bedroom 62k", 2, "62000.00", Unit.STATUS_OCCUPIED, "05", 120, "month_to_month", None, Payment.SOURCE_MPESA),
    ("villas", "V102", "2 Bedroom 62k", 2, "62000.00", Unit.STATUS_OCCUPIED, "06", 110, "fixed_term", None, Payment.SOURCE_BANK),
    ("villas", "V103", "2 Bedroom 62k", 2, "62000.00", Unit.STATUS_OCCUPIED, "07", 100, "month_to_month", None, Payment.SOURCE_CASH),
    ("villas", "V104", "2 Bedroom 62k", 2, "62000.00", Unit.STATUS_OCCUPIED, "11", 90, "month_to_month", None, Payment.SOURCE_MPESA),
    ("flats", "F101", "2 Bedroom 40k", 2, "40000.00", Unit.STATUS_OCCUPIED, "08", 120, "month_to_month", None, Payment.SOURCE_MPESA),
    ("flats", "F102", "2 Bedroom 42k", 2, "42000.00", Unit.STATUS_OCCUPIED, "09", 110, "month_to_month", None, Payment.SOURCE_BANK),
    ("flats", "F103", "3 Bedroom 48k", 3, "48000.00", Unit.STATUS_OCCUPIED, "10", 100, "fixed_term", None, Payment.SOURCE_CASH),
    ("flats", "F104", "1 Bedroom 35k", 1, "35000.00", Unit.STATUS_OCCUPIED, "12", 90, "month_to_month", None, Payment.SOURCE_MPESA),
    ("flats", "F105", "2 Bedroom 45k", 2, "45000.00", Unit.STATUS_BOOKED, None, 0, None, None, None),
)


def _current_month_period(today):
    next_month = (
        today.replace(year=today.year + 1, month=1, day=1)
        if today.month == 12
        else today.replace(month=today.month + 1, day=1)
    )
    period_end = next_month - timedelta(days=1)
    return today.replace(day=1), period_end


def _aware_at(value, hour=12):
    return timezone.make_aware(
        datetime.combine(value, time(hour=hour)),
        timezone.get_current_timezone(),
    )


class Command(BaseCommand):
    help = "Create a full staging dataset and link four WhatsApp demo accounts."

    def add_arguments(self, parser):
        parser.add_argument(
            "--as-of",
            help="Build the demo period as of YYYY-MM-DD (defaults to today).",
        )
        parser.add_argument(
            "--reset-database",
            action="store_true",
            help="Delete every row in the connected database before seeding.",
        )
        parser.add_argument(
            "--confirm-reset",
            default="",
            help=f"Required with --reset-database; must exactly equal {RESET_CONFIRMATION}.",
        )
        parser.add_argument(
            "--confirm-database",
            default="",
            help="Required with --reset-database; must match the connected database name.",
        )
        parser.add_argument(
            "--portal-password",
            default=os.environ.get("LOCAL_DEMO_PASSWORD", ""),
            help="Set a shared password for demo portal users; otherwise new users "
            "have unusable passwords and residents use phone OTP.",
        )
        parser.add_argument(
            "--portal-password-stdin",
            action="store_true",
            help="Read the shared demo portal password from standard input.",
        )

    def handle(self, *args, **options):
        if options["as_of"]:
            try:
                as_of = date.fromisoformat(options["as_of"])
            except ValueError as exc:
                raise CommandError("--as-of must be a valid YYYY-MM-DD date.") from exc
            if as_of.isoformat() != options["as_of"]:
                raise CommandError("--as-of must use the YYYY-MM-DD format.")
        else:
            as_of = timezone.localdate()

        if options["reset_database"]:
            if os.environ.get("DEMO_DATABASE_RESET_ENABLED") != "1":
                raise CommandError(
                    "Database reset is disabled. Set DEMO_DATABASE_RESET_ENABLED=1 "
                    "for this command invocation only after verifying the target database."
                )
            if options["confirm_reset"] != RESET_CONFIRMATION:
                raise CommandError(
                    f"Database reset requires --confirm-reset {RESET_CONFIRMATION}."
                )
            if options["confirm_database"] != str(
                connections["default"].settings_dict["NAME"]
            ):
                raise CommandError(
                    "--confirm-database must exactly match the connected database name."
                )
        elif options["confirm_reset"] or options["confirm_database"]:
            raise CommandError(
                "--confirm-reset and --confirm-database can only be used with --reset-database."
            )

        if options["portal_password_stdin"]:
            options["portal_password"] = sys.stdin.read()
            if not options["portal_password"]:
                raise CommandError("The portal password input cannot be empty.")

        phones = self._configured_phones()
        landlord_nairobi_phone = self._configured_landlord_nairobi_phone(phones)
        configured_phones = {
            **phones,
            "landlord_nairobi": landlord_nairobi_phone,
        }
        period_start, period_end = _current_month_period(as_of)
        next_period_start = period_end + timedelta(days=1)
        try:
            with transaction.atomic():
                if options["reset_database"]:
                    self.stdout.write(
                        self.style.WARNING(
                            "Resetting every table in the connected database before seeding."
                        )
                    )
                    call_command(
                        "flush",
                        database="default",
                        interactive=False,
                        stdout=self.stdout,
                        stderr=self.stderr,
                    )
                self._release_legacy_phone_conflicts(configured_phones)
                agency = self._agency()
                branches = {
                    key: self._branch(agency, name, town)
                    for key, (name, town) in BRANCHES.items()
                }
                actors = self._staff(branches, phones, options["portal_password"])
                landlords = self._landlords(
                    branches,
                    actors,
                    phones,
                    options["portal_password"],
                    landlord_nairobi_phone,
                )
                properties = self._properties(branches, landlords)
                caretakers = {
                    "court": actors["caretaker_1"],
                    "villas": actors["caretaker_2"],
                    "flats": actors["caretaker_1"],
                }
                self._assign_caretakers(properties, caretakers, actors["director"])
                unit_types = self._unit_types(properties)
                units = self._units(properties, unit_types, period_start)
                tenants, tenancies = self._tenants_and_tenancies(
                    branches,
                    units,
                    actors,
                    phones,
                    options["portal_password"],
                    period_start,
                    period_end,
                )
                self._meter_readings(
                    units,
                    actors,
                    period_start,
                    next_period_start,
                )
                self._create_financial_source_records(
                    tenants,
                    tenancies,
                    unit_types,
                    period_start,
                    period_end,
                    actors["accountant"],
                )
                self._moveout_notice(tenancies.get("04"), actors["agent"], period_end)
                self._booked_unit(
                    units["F105"],
                    unit_types[("flats", "2 Bedroom 45k")],
                    set(phones.values()),
                    as_of,
                )
                self._maintenance_tickets(
                    properties,
                    units,
                    tenancies,
                    actors,
                    period_start,
                )
                self._tax_and_remittances(
                    agency,
                    properties,
                    landlords,
                    actors,
                    period_start,
                    period_end,
                )
                self._draft_next_period_invoices(
                    properties,
                    tenancies,
                    next_period_start,
                )
                self._reconcile_whatsapp_contacts(phones, actors, tenants)
        except IntegrityError as exc:
            raise CommandError(
                "The staging seed was rolled back because existing records conflict. "
                "No phone values are included in this error."
            ) from exc

        property_count = len(properties)
        unit_count = len(units)
        tenancy_count = sum(1 for item in tenancies.values() if item is not None)
        self.stdout.write(
            self.style.SUCCESS(
                f"Staging demo ready for {period_start:%Y-%m}: {property_count} "
                f"properties, {unit_count} baseline units, {tenancy_count} "
                "active tenancies, settled invoices/deposits, closed maintenance, "
                f"and {next_period_start:%Y-%m} draft invoices. No messages were sent."
            )
        )

    def _configured_phones(self):
        from users.views import _normalize_ke_phone

        missing = [env_name for env_name in PHONE_ENV.values() if not os.environ.get(env_name, "").strip()]
        if missing:
            raise CommandError(
                "Configure all four WhatsApp demo phone environment variables "
                "on the staging host before running this seed."
            )
        phones = {}
        try:
            for slot, env_name in PHONE_ENV.items():
                phones[slot] = _normalize_ke_phone(os.environ[env_name].strip())
        except ValueError as exc:
            raise CommandError(
                "A WhatsApp demo phone setting is invalid; verify its Kenyan "
                "international format in the staging host environment."
            ) from exc
        if len(set(phones.values())) != len(PHONE_ENV):
            raise CommandError(
                "Each WhatsApp demo account must have a distinct phone number."
            )
        return phones

    def _configured_landlord_nairobi_phone(self, phones):
        from users.views import _normalize_ke_phone

        raw_phone = os.environ.get(LANDLORD_NAIROBI_PHONE_ENV, "").strip()
        if not raw_phone:
            raise CommandError(
                f"Configure {LANDLORD_NAIROBI_PHONE_ENV} in the private "
                "runtime environment before running this seed."
            )
        try:
            phone = _normalize_ke_phone(raw_phone)
        except ValueError as exc:
            raise CommandError(
                "The Nairobi landlord phone setting is invalid; verify its "
                "Kenyan international format in the private runtime environment."
            ) from exc
        if phone in phones.values():
            raise CommandError(
                "The Nairobi landlord phone must be distinct from all "
                "WhatsApp demo account phones."
            )
        return phone

    def _synthetic_phone(
        self,
        label,
        reserved_phones,
        *,
        exclude_user_id=None,
        exclude_tenant_id=None,
        exclude_landlord_id=None,
        exclude_settlement_id=None,
    ):
        base = int(hashlib.sha256(label.encode("utf-8")).hexdigest()[:12], 16)
        for offset in range(1000):
            suffix = (base + offset) % 100_000_000
            phone = f"2547{suffix:08d}"
            if phone in reserved_phones:
                continue
            if UserProfile.objects.filter(phone=phone).exclude(user_id=exclude_user_id).exists():
                continue
            if Tenant.objects.filter(phone=phone).exclude(pk=exclude_tenant_id).exists():
                continue
            if Landlord.objects.filter(phone=phone).exclude(pk=exclude_landlord_id).exists():
                continue
            if MoveInSettlement.objects.filter(tenant_phone=phone).exclude(
                pk=exclude_settlement_id
            ).exists():
                continue
            return phone
        raise CommandError("Could not allocate a unique synthetic demo phone.")

    def _release_legacy_phone_conflicts(self, phones):
        target_users = {
            phone: PHONE_ACCOUNT[slot]
            for slot, phone in phones.items()
        }
        managed_names = LEGACY_DEMO_USERNAMES
        reserved = set(phones.values())

        for profile in UserProfile.objects.filter(phone__in=reserved).select_related("user"):
            expected_username = target_users[profile.phone]
            if profile.user.username == expected_username:
                continue
            if profile.user.username not in managed_names:
                raise CommandError(
                    "A configured WhatsApp phone is already attached to a non-demo "
                    "staff profile. Resolve the ownership conflict before seeding."
                )
            profile.phone = ""
            profile.save(update_fields=["phone"])

        for tenant in Tenant.objects.filter(phone__in=reserved).select_related("portal_user"):
            expected_username = target_users[tenant.phone]
            if tenant.portal_user_id and tenant.portal_user.username == expected_username:
                continue
            if (
                tenant.portal_user_id is None
                or tenant.portal_user.username not in managed_names
            ):
                raise CommandError(
                    "A configured WhatsApp phone is already attached to a non-demo "
                    "tenant. Resolve the ownership conflict before seeding."
                )
            tenant.phone = self._synthetic_phone(
                f"legacy-tenant:{tenant.pk}",
                reserved,
                exclude_tenant_id=tenant.pk,
            )
            tenant.save(update_fields=["phone", "updated_at"])

        for landlord in Landlord.objects.filter(phone__in=reserved).select_related("portal_user"):
            if (
                landlord.portal_user_id is None
                or landlord.portal_user.username not in managed_names
            ):
                raise CommandError(
                    "A configured WhatsApp phone is already attached to a non-demo "
                    "landlord. Resolve the ownership conflict before seeding."
                )
            landlord.phone = self._synthetic_phone(
                f"legacy-landlord:{landlord.pk}",
                reserved,
                exclude_landlord_id=landlord.pk,
            )
            landlord.save(update_fields=["phone", "updated_at"])

        for settlement in MoveInSettlement.objects.filter(
            tenant_phone__in=reserved
        ).select_related("tenant__portal_user"):
            expected_username = target_users[settlement.tenant_phone]
            if (
                settlement.tenant_id
                and settlement.tenant.portal_user_id
                and settlement.tenant.portal_user.username == expected_username
            ):
                continue
            if settlement.tenant_id and settlement.tenant.portal_user_id:
                if settlement.tenant.portal_user.username not in managed_names:
                    raise CommandError(
                        "A configured WhatsApp phone is already attached to a non-demo "
                        "move-in settlement. Resolve the ownership conflict before seeding."
                    )
            elif not settlement.tenant_email.endswith("@legacyhomes.live"):
                raise CommandError(
                    "A configured WhatsApp phone is already attached to a non-demo "
                    "move-in settlement. Resolve the ownership conflict before seeding."
                )
            settlement.tenant_phone = self._synthetic_phone(
                f"legacy-settlement:{settlement.pk}",
                reserved,
                exclude_settlement_id=settlement.pk,
            )
            settlement.save(update_fields=["tenant_phone", "updated_at"])

    def _agency(self):
        matches = list(Agency.objects.filter(name=AGENCY_NAME).order_by("pk"))
        if len(matches) > 1:
            raise CommandError("Multiple agencies use the staging demo agency name.")
        if matches:
            agency = matches[0]
            if not agency.slug:
                agency.slug = AGENCY_SLUG
                agency.save(update_fields=["slug", "updated_at"])
            return agency
        agency, _ = Agency.objects.get_or_create(
            slug=AGENCY_SLUG,
            defaults={"name": AGENCY_NAME},
        )
        return agency

    def _branch(self, agency, name, town):
        branch, created = Branch.objects.get_or_create(
            agency=agency,
            name=name,
            defaults={"town": town},
        )
        if not created and not branch.town:
            branch.town = town
            branch.save(update_fields=["town"])
        elif branch.town != town:
            raise CommandError(
                f"The {name} branch has an unexpected town value; refusing to overwrite it."
            )
        return branch

    def _user(self, email, name, role_name, branches, password="", phone=None):
        user_model = get_user_model()
        user, created = user_model.objects.get_or_create(
            username=email,
            defaults={"email": email, "is_active": True},
        )
        if user.email != email or not user.is_active:
            user.email = email
            user.is_active = True
            user.save(update_fields=["email", "is_active"])
        if password:
            user.set_password(password)
            user.save(update_fields=["password"])
        elif created:
            user.set_unusable_password()
            user.save(update_fields=["password"])

        group, _ = Group.objects.get_or_create(name=role_name)
        user.groups.add(group)
        profile, _ = UserProfile.objects.get_or_create(
            user=user,
            defaults={"name": name, "phone": phone or ""},
        )
        changed = []
        if profile.name != name:
            profile.name = name
            changed.append("name")
        if phone is not None and profile.phone != phone:
            profile.phone = phone
            changed.append("phone")
        if changed:
            profile.save(update_fields=changed)
        profile.branches.set(branches)

        membership, _ = AgencyMembership.objects.get_or_create(
            profile=profile,
            agency=branches[0].agency,
        )
        membership.roles.set([group])
        membership.branches.set(branches)
        return user, profile

    def _staff(self, branches, phones, password):
        all_branches = list(branches.values())
        local_console = (
            settings.DEBUG
            and settings.AUTH_SMS_BACKEND == "users.sms.ConsoleSMSBackend"
        )
        reserved_phones = set(phones.values())
        specs = {
            "director": (
                "demo-director@legacyhomes.live",
                "Demo Director",
                SUPER_ADMIN_ROLE,
                all_branches,
                self._local_staff_phone("director", reserved_phones) if local_console else "",
            ),
            "manager": (
                "demo-manager@legacyhomes.live",
                "Demo Branch Manager",
                BRANCH_MANAGER_ROLE,
                all_branches,
                self._local_staff_phone("manager", reserved_phones) if local_console else "",
            ),
            "accountant": (
                "demo-accountant@legacyhomes.live",
                "Demo Accountant",
                "Accountant",
                all_branches,
                self._local_staff_phone("accountant", reserved_phones) if local_console else "",
            ),
            "agent": (
                "demo-officer@legacyhomes.live",
                "Demo Property Officer",
                "Property Officer / Agent",
                all_branches,
                self._local_staff_phone("agent", reserved_phones) if local_console else "",
            ),
            "caretaker_1": (
                PHONE_ACCOUNT["caretaker_1"],
                "Demo Caretaker Nairobi",
                CARETAKER_ROLE,
                all_branches,
                phones["caretaker_1"],
            ),
            "caretaker_2": (
                PHONE_ACCOUNT["caretaker_2"],
                "Demo Caretaker Nakuru",
                CARETAKER_ROLE,
                all_branches,
                phones["caretaker_2"],
            ),
        }
        actors = {}
        for key, (email, name, role, access, phone) in specs.items():
            actors[key], _ = self._user(
                email,
                name,
                role,
                access,
                password=password,
                phone=phone,
            )
        return actors

    def _local_staff_phone(self, staff_key, reserved_phones):
        email = {
            "director": "demo-director@legacyhomes.live",
            "manager": "demo-manager@legacyhomes.live",
            "accountant": "demo-accountant@legacyhomes.live",
            "agent": "demo-officer@legacyhomes.live",
        }[staff_key]
        user_id = (
            get_user_model().objects.filter(username=email)
            .values_list("pk", flat=True)
            .first()
        )
        return self._synthetic_phone(
            f"staff:{staff_key}",
            reserved_phones,
            exclude_user_id=user_id,
        )

    def _landlords(self, branches, actors, phones, password, landlord_nairobi_phone):
        specs = {
            "nairobi": {
                "branch": branches["nairobi"],
                "name": "Demo Nairobi Holdings",
                "identity": "DEMO-LANDLORD-NAIROBI",
                "email": "demo-landlord-nairobi@legacyhomes.live",
                "phone_label": "landlord:nairobi",
            },
            "nakuru": {
                "branch": branches["nakuru"],
                "name": "Demo Nakuru Holdings",
                "identity": "DEMO-LANDLORD-NAKURU",
                "email": "demo-landlord-nakuru@legacyhomes.live",
                "phone_label": "landlord:nakuru",
            },
        }
        landlords = {}
        reserved_phones = set(phones.values()) | {landlord_nairobi_phone}
        for key, spec in specs.items():
            user, _ = self._user(
                spec["email"],
                spec["name"],
                LANDLORD_PORTAL_ROLE,
                [spec["branch"]],
                password=password,
            )
            landlord = Landlord.objects.filter(
                branch=spec["branch"],
                id_or_registration_number=spec["identity"],
            ).first()
            phone = (
                landlord_nairobi_phone
                if key == "nairobi"
                else self._synthetic_phone(
                    spec["phone_label"],
                    reserved_phones,
                    exclude_user_id=user.pk,
                    exclude_landlord_id=landlord.pk if landlord else None,
                )
            )
            if landlord is None:
                landlord = Landlord(
                    branch=spec["branch"],
                    id_or_registration_number=spec["identity"],
                )
            landlord.name = spec["name"]
            landlord.email = spec["email"]
            landlord.phone = phone
            landlord.portal_user = user
            landlord.kra_pin = "P000000000A" if key == "nairobi" else "P000000001A"
            landlord.full_clean()
            landlord.save()
            profile = user.profile
            if profile.phone != phone:
                profile.phone = phone
                profile.save(update_fields=["phone"])
            landlords[key] = landlord
        return landlords

    def _properties(self, branches, landlords):
        properties = {}
        for key, spec in PROPERTIES.items():
            branch = branches[spec["branch"]]
            landlord = landlords[spec["landlord"]]
            property_obj = Property.objects.filter(
                branch=branch,
                name=spec["name"],
            ).first()
            if (
                property_obj is None
                and key == "villas"
                and not Property.objects.filter(branch=branch, name=spec["name"]).exists()
            ):
                legacy_property = Property.objects.filter(
                    branch__agency=branch.agency,
                    name=spec["name"],
                ).exclude(branch=branch).first()
                if legacy_property and not Tenancy.objects.filter(
                    unit__property=legacy_property,
                    status=Tenancy.STATUS_ACTIVE,
                ).exists():
                    legacy_property.branch = branch
                    property_obj = legacy_property

            defaults = {
                "landlord": landlord,
                "property_type": spec["property_type"],
                "tax_classification": spec["tax_classification"],
                "location": spec["location"],
                "address": spec["address"],
                "billing_mode": spec["billing_mode"],
                "rent_due_day": spec["rent_due_day"],
                "default_unit_type": spec["default_unit_type"],
                "default_rent": spec["default_rent"],
                "security_deposit": spec["security_deposit"],
                "water_deposit": spec["water_deposit"],
                "default_garbage_charge": spec["default_garbage_charge"],
                "default_water_rate": spec["default_water_rate"],
                "amenities": spec["amenities"],
                "house_rules": spec["house_rules"],
                "default_handover_items": spec["handover_items"],
            }
            if property_obj is None:
                property_obj, _ = Property.objects.get_or_create(
                    branch=branch,
                    name=spec["name"],
                    defaults=defaults,
                )
            else:
                for field, value in defaults.items():
                    setattr(property_obj, field, value)
                property_obj.save()
            properties[key] = property_obj

            charge_specs = (
                ("Garbage", spec["default_garbage_charge"]),
                ("Service charge", spec["service_charge"]),
            )
            for name, amount in charge_specs:
                PropertyRecurringCharge.objects.update_or_create(
                    property=property_obj,
                    name=name,
                    defaults={"amount": amount, "is_active": True},
                )

        AgencySettings.objects.get_or_create(agency=branches["nairobi"].agency)
        return properties

    def _assign_caretakers(self, properties, caretaker_by_property, assigned_by):
        for property_key, caretaker in caretaker_by_property.items():
            property_obj = properties[property_key]
            property_obj.caretakers.set([caretaker])
            assignment, created = PropertyCaretakerAssignment.objects.get_or_create(
                property=property_obj,
                caretaker=caretaker,
                defaults={"assigned_by": assigned_by},
            )
            if not created and assignment.ended_at is not None:
                assignment.ended_at = None
                assignment.ended_by = None
                assignment.assigned_by = assigned_by
                assignment.save(
                    update_fields=["ended_at", "ended_by", "assigned_by"]
                )

    def _unit_types(self, properties):
        unit_counts = {}
        for property_key, _, type_name, *_ in UNITS:
            key = (property_key, type_name)
            unit_counts[key] = unit_counts.get(key, 0) + 1

        unit_types = {}
        for (property_key, type_name), count in unit_counts.items():
            monthly_rent = max(
                Decimal(spec[4])
                for spec in UNITS
                if spec[0] == property_key and spec[2] == type_name
            )
            property_spec = PROPERTIES[property_key]
            unit_type, _ = PropertyUnitType.objects.update_or_create(
                property=properties[property_key],
                name=type_name,
                defaults={
                    "unit_count": count,
                    "monthly_rent": monthly_rent,
                    "security_deposit": monthly_rent,
                },
            )
            utility_specs = []
            if property_spec["billing_mode"] == Property.BILLING_MODE_METERED_WATER:
                utility_specs.append(
                    {
                        "utility_type": PropertyUnitTypeUtility.UTILITY_WATER,
                        "name": "Water",
                        "billing_method": PropertyUnitTypeUtility.METHOD_METERED,
                        "fixed_amount": None,
                        "rate_per_unit": property_spec["water_rate"],
                        "deposit_amount": property_spec["water_deposit"],
                    }
                )
            else:
                PropertyUnitTypeUtility.objects.filter(
                    unit_type=unit_type,
                    name="Water",
                ).delete()
            utility_specs.append(
                {
                    "utility_type": PropertyUnitTypeUtility.UTILITY_ELECTRICITY,
                    "name": "Electricity",
                    "billing_method": PropertyUnitTypeUtility.METHOD_FIXED,
                    "fixed_amount": Decimal("0.00"),
                    "rate_per_unit": None,
                    "deposit_amount": Decimal("2000.00"),
                }
            )
            for utility in utility_specs:
                name = utility.pop("name")
                PropertyUnitTypeUtility.objects.update_or_create(
                    unit_type=unit_type,
                    name=name,
                    defaults=utility,
                )
            unit_types[(property_key, type_name)] = unit_type
        return unit_types

    def _units(self, properties, unit_types, period_start):
        units = {}
        for (
            property_key,
            code,
            type_name,
            bedrooms,
            rent_value,
            status,
            _tenant_key,
            _start_days,
            _tenancy_type,
            _paid_amount,
            _source,
        ) in UNITS:
            property_obj = properties[property_key]
            unit_type = unit_types[(property_key, type_name)]
            unit, created = Unit.objects.get_or_create(
                property=property_obj,
                code=code,
                defaults={
                    "unit_type": f"{bedrooms} Bedroom",
                    "unit_type_definition": unit_type,
                    "bedrooms": bedrooms,
                    "status": status,
                    "listing_enabled": status == Unit.STATUS_VACANT,
                },
            )
            if not created:
                unit.unit_type = f"{bedrooms} Bedroom"
                unit.unit_type_definition = unit_type
                unit.bedrooms = bedrooms
                if unit.status != status:
                    unit.transition_to(status)
                unit.listing_enabled = status == Unit.STATUS_VACANT
                unit.save(
                    update_fields=[
                        "unit_type",
                        "unit_type_definition",
                        "bedrooms",
                        "status",
                        "listing_enabled",
                        "updated_at",
                    ]
                )
            self._ensure_rent_charge(unit, Decimal(rent_value), period_start)
            property_spec = PROPERTIES[property_key]
            self._ensure_recurring_charges(unit, property_spec, period_start)
            if property_spec["billing_mode"] == Property.BILLING_MODE_METERED_WATER:
                self._ensure_water_utility(unit, property_spec, period_start)
            else:
                self._disable_seed_water_utility(unit, period_start)
            units[code] = unit

        for key, property_obj in properties.items():
            property_obj.expected_unit_count = property_obj.units.count()
            property_obj.save(update_fields=["expected_unit_count", "updated_at"])
        return units

    def _ensure_rent_charge(self, unit, amount, period_start):
        current = UnitCharge.objects.filter(
            unit=unit,
            charge_type=UnitCharge.CHARGE_RENT,
            charge_code="base_rent",
            effective_from__lte=period_start,
        ).filter(
            Q(effective_to__isnull=True) | Q(effective_to__gte=period_start)
        ).order_by("-effective_from", "-pk").first()
        if current:
            if current.amount == amount:
                return
            if not current.metadata.get("seed_whatsapp_demo"):
                raise CommandError(
                    "A demo unit has a conflicting active rent charge; refusing to overwrite it."
                )
            current.effective_to = period_start - timedelta(days=1)
            current.save(update_fields=["effective_to"])

        charge, created = UnitCharge.objects.get_or_create(
            unit=unit,
            charge_type=UnitCharge.CHARGE_RENT,
            charge_code="base_rent",
            effective_from=period_start,
            defaults={
                "name": "Monthly rent",
                "amount": amount,
                "metadata": {"seed_whatsapp_demo": True},
            },
        )
        if not created and charge.amount != amount:
            raise CommandError(
                "A demo unit has a conflicting rent charge for the seeded period."
            )

    def _ensure_recurring_charges(self, unit, property_spec, period_start):
        charges = (
            ("service_charge", "Service charge", property_spec["service_charge"]),
            ("garbage", "Garbage", property_spec["default_garbage_charge"]),
        )
        for code, name, amount in charges:
            current = UnitCharge.objects.filter(
                unit=unit,
                charge_type=UnitCharge.CHARGE_RECURRING,
                charge_code=code,
                effective_from__lte=period_start,
            ).filter(
                Q(effective_to__isnull=True) | Q(effective_to__gte=period_start)
            ).order_by("-effective_from", "-pk").first()
            if current:
                if current.amount == amount and current.metadata.get("seed_whatsapp_demo"):
                    continue
                if not current.metadata.get("seed_whatsapp_demo"):
                    raise CommandError(
                        "A demo unit has a conflicting recurring charge; refusing to overwrite it."
                    )
                current.effective_to = period_start - timedelta(days=1)
                current.save(update_fields=["effective_to"])

            charge, created = UnitCharge.objects.get_or_create(
                unit=unit,
                charge_type=UnitCharge.CHARGE_RECURRING,
                charge_code=code,
                effective_from=period_start,
                defaults={
                    "name": name,
                    "amount": amount,
                    "metadata": {"seed_whatsapp_demo": True},
                },
            )
            if not created and (
                charge.amount != amount
                or not charge.metadata.get("seed_whatsapp_demo")
            ):
                raise CommandError(
                    "A demo unit has a conflicting recurring charge for the seeded period."
                )

    def _ensure_water_utility(self, unit, property_spec, period_start):
        meter = f"{unit.code}-W"
        unit.meters = {**unit.meters, "water": meter}
        unit.save(update_fields=["meters", "updated_at"])
        current = UtilityConfiguration.objects.filter(
            unit=unit,
            utility_type=UtilityConfiguration.UTILITY_WATER,
            effective_from__lte=period_start,
        ).filter(
            Q(effective_to__isnull=True) | Q(effective_to__gte=period_start)
        ).order_by("-effective_from", "-pk").first()
        if current:
            if not current.metadata.get("seed_whatsapp_demo"):
                raise CommandError(
                    "A demo unit has a non-seed water configuration; refusing to overwrite it."
                )
            if current.effective_from == period_start:
                current.name = "Water"
                current.billing_method = UtilityConfiguration.METHOD_METERED
                current.fixed_amount = None
                current.rate_per_unit = property_spec["water_rate"]
                current.minimum_charge = Decimal("0.00")
                current.metadata = {
                    "meter": meter,
                    "seed_whatsapp_demo": True,
                }
                current.effective_to = None
                current.full_clean()
                current.save()
                return
            current.effective_to = period_start - timedelta(days=1)
            current.save(update_fields=["effective_to"])

        configuration, created = UtilityConfiguration.objects.get_or_create(
            unit=unit,
            utility_type=UtilityConfiguration.UTILITY_WATER,
            effective_from=period_start,
            defaults={
                "name": "Water",
                "billing_method": UtilityConfiguration.METHOD_METERED,
                "rate_per_unit": property_spec["water_rate"],
                "minimum_charge": Decimal("0.00"),
                "metadata": {"meter": meter, "seed_whatsapp_demo": True},
            },
        )
        if not created and (
            configuration.billing_method != UtilityConfiguration.METHOD_METERED
            or configuration.rate_per_unit != property_spec["water_rate"]
            or configuration.metadata.get("meter") != meter
            or not configuration.metadata.get("seed_whatsapp_demo")
        ):
            raise CommandError(
                "A demo unit has a conflicting water configuration for the seeded period."
            )

    def _disable_seed_water_utility(self, unit, period_start):
        unit.meters = {key: value for key, value in unit.meters.items() if key != "water"}
        unit.save(update_fields=["meters", "updated_at"])
        configurations = UtilityConfiguration.objects.filter(
            unit=unit,
            utility_type=UtilityConfiguration.UTILITY_WATER,
            effective_from__lte=period_start,
        ).filter(
            Q(effective_to__isnull=True) | Q(effective_to__gte=period_start)
        )
        if configurations.exclude(metadata__seed_whatsapp_demo=True).exists():
            raise CommandError(
                "A fixed-utility demo unit has a non-seed water configuration."
            )
        for configuration in configurations:
            if configuration.effective_from >= period_start:
                configuration.delete()
            else:
                configuration.effective_to = period_start - timedelta(days=1)
                configuration.save(update_fields=["effective_to"])

    def _meter_readings(self, units, actors, period_start, next_period_start):
        caretaker_for_property = {
            "court": actors["caretaker_1"],
            "villas": actors["caretaker_2"],
            "flats": actors["caretaker_1"],
        }
        november_usage = {
            "C101": 5, "C102": 8, "C103": 3, "C104": 6,
            "F101": 4, "F102": 7, "F103": 2, "F104": 5,
        }
        december_usage = {
            "C101": 6, "C102": 5, "C103": 7, "C104": 4,
            "F101": 6, "F102": 3, "F103": 8, "F104": 4,
        }
        for index, unit_spec in enumerate(UNITS):
            property_key, code, _, _, _, _, tenant_key, *_ = unit_spec
            if tenant_key is None or property_key == "villas":
                continue
            unit = units[code]
            meter = unit.meters.get("water")
            previous_value = Decimal(100 + index * 10)
            current_value = previous_value + Decimal(november_usage[code])
            december_value = current_value + Decimal(december_usage[code])
            readings = (
                (period_start, previous_value, current_value),
                (next_period_start, current_value, december_value),
            )
            for period, previous, current in readings:
                reading, created = MeterReading.objects.get_or_create(
                    unit=unit,
                    meter=meter,
                    period=period,
                    defaults={
                        "previous_value": previous,
                        "current_value": current,
                        "submitted_by": caretaker_for_property[property_key],
                    },
                )
                if not created and (
                    reading.previous_value != previous
                    or reading.current_value != current
                    or reading.submitted_by_id
                    != caretaker_for_property[property_key].pk
                ):
                    raise CommandError(
                        "A demo meter reading conflicts with the expected monthly reading."
                    )

    def _tenants_and_tenancies(
        self,
        branches,
        units,
        actors,
        phones,
        password,
        period_start,
        period_end,
    ):
        tenant_rows = {}
        tenancy_rows = {}
        reserved = set(phones.values())
        for unit_spec in UNITS:
            (
                property_key,
                code,
                _type_name,
                _bedrooms,
                _rent,
                _status,
                tenant_key,
                start_days,
                tenancy_type,
                _paid_amount,
                _source,
            ) = unit_spec
            if tenant_key is None:
                continue
            tenant_spec = TENANTS[tenant_key]
            branch = branches[PROPERTIES[property_key]["branch"]]
            email = tenant_spec["email"]
            phone_slot = tenant_spec.get("phone_slot")
            phone = (
                phones[phone_slot]
                if phone_slot
                else self._synthetic_phone(
                    f"tenant:{tenant_key}",
                    reserved,
                    exclude_user_id=(
                        get_user_model().objects.filter(username=email)
                        .values_list("pk", flat=True)
                        .first()
                    ),
                    exclude_tenant_id=(
                        Tenant.objects.filter(
                            branch=branch,
                            national_id_or_passport=tenant_spec["identity"],
                        )
                        .values_list("pk", flat=True)
                        .first()
                    ),
                )
            )
            user, _ = self._user(
                email,
                tenant_spec["name"],
                TENANT_PORTAL_ROLE,
                [branch],
                password=password,
                phone=phone,
            )
            tenant_type = tenant_spec.get("tenant_type", Tenant.INDIVIDUAL)
            tenant = Tenant.objects.filter(
                branch=branch,
                tenant_type=tenant_type,
                national_id_or_passport=tenant_spec["identity"],
            ).first()
            if tenant is None:
                tenant = Tenant.objects.filter(portal_user=user).first()
            if tenant is not None and tenant.portal_user_id not in (None, user.pk):
                raise CommandError(
                    "A demo tenant identity is linked to a different portal account."
                )
            if tenant is None:
                tenant = Tenant(
                    branch=branch,
                    tenant_type=tenant_type,
                    national_id_or_passport=tenant_spec["identity"],
                )
            tenant.branch = branch
            tenant.tenant_type = tenant_type
            tenant.name = tenant_spec["name"]
            tenant.national_id_or_passport = tenant_spec["identity"]
            tenant.company_registration_number = tenant_spec.get(
                "company_registration_number",
                "",
            )
            tenant.contact_person = tenant_spec.get("contact_person", "")
            tenant.occupation = tenant_spec.get("occupation", "")
            tenant.employer = tenant_spec.get("employer", "")
            tenant.phone = phone
            tenant.email = email
            tenant.is_provisional = False
            tenant.portal_user = user
            tenant.full_clean()
            tenant.save()
            tenant_rows[tenant_key] = tenant

            start_date = period_start - timedelta(days=start_days)
            tenancy_defaults = {
                "tenancy_type": (
                    Tenancy.TYPE_FIXED_TERM
                    if tenancy_type == "fixed_term"
                    else Tenancy.TYPE_MONTH_TO_MONTH
                ),
                "start_date": start_date,
                "end_date": (
                    start_date + timedelta(days=365)
                    if tenancy_type == "fixed_term"
                    else None
                ),
                "due_day": PROPERTIES[property_key]["rent_due_day"],
                "grace_period_days": 5,
                "notice_period_days": 30,
                "status": Tenancy.STATUS_ACTIVE,
            }
            tenancy = Tenancy.objects.filter(unit=units[code], tenant=tenant).first()
            if tenancy is None:
                active_other = Tenancy.objects.filter(
                    unit=units[code],
                    status=Tenancy.STATUS_ACTIVE,
                ).exists()
                if active_other:
                    raise CommandError(
                        "A demo unit already has an unrelated active tenancy."
                    )
                tenancy = Tenancy(unit=units[code], tenant=tenant, **tenancy_defaults)
            else:
                for field, value in tenancy_defaults.items():
                    setattr(tenancy, field, value)
            tenancy.full_clean()
            tenancy.save()
            tenancy_rows[tenant_key] = tenancy

        return tenant_rows, tenancy_rows

    def _create_financial_source_records(
        self,
        tenants,
        tenancies,
        unit_types,
        period_start,
        period_end,
        accountant,
    ):
        self._settle_previous_invoices(tenancies, tenants, period_start)
        for unit_spec in UNITS:
            (
                property_key,
                code,
                type_name,
                _bedrooms,
                _rent,
                _status,
                tenant_key,
                _start_days,
                _tenancy_type,
                _paid_amount,
                source,
            ) = unit_spec
            if tenant_key is None:
                continue
            tenancy = tenancies[tenant_key]
            invoice, _ = generate_monthly_invoice(
                tenancy,
                period_start,
                status=Invoice.STATUS_ISSUED,
            )
            if invoice.status != Invoice.STATUS_ISSUED:
                raise CommandError(
                    "A November demo invoice is not issued; refusing to record payment."
                )
            expected_total = sum(
                invoice.lines.values_list("amount", flat=True),
                Decimal("0.00"),
            )
            if expected_total != invoice.total:
                raise CommandError("A demo invoice does not balance to its source lines.")
            if invoice.period_end != period_end:
                raise CommandError("A demo invoice has an unexpected billing period.")

            payment_date = min(
                period_end,
                period_start + timedelta(days=max(0, tenancy.due_day - 2)),
            )
            payment_reference = f"DEMO-{period_start:%Y%m}-{code}"
            payment = self._record_invoice_payment(
                tenant=tenants[tenant_key],
                invoice=invoice,
                reference=payment_reference,
                amount=invoice.total,
                source=source,
                received_at=_aware_at(payment_date),
                notes="Synthetic demo payment; no external transfer occurred.",
            )
            receipt_number = f"R-{payment_reference}"
            receipt, created = Receipt.objects.get_or_create(
                payment=payment,
                defaults={
                    "number": receipt_number,
                    "tenant": tenants[tenant_key],
                    "amount": payment.amount,
                    "balance_after": Decimal("0.00"),
                },
            )
            if not created and (
                receipt.amount != payment.amount
                or receipt.tenant_id != tenants[tenant_key].pk
                or receipt.balance_after != Decimal("0.00")
            ):
                raise CommandError(
                    "An existing demo receipt conflicts with the expected payment."
                )

            self._deposit_account(
                tenancy,
                unit_types[(property_key, type_name)],
                tenant_key,
                accountant,
            )

    def _settle_previous_invoices(self, tenancies, tenants, period_start):
        for tenant_key, tenancy in tenancies.items():
            outstanding_invoices = []
            total_outstanding = Decimal("0.00")
            for invoice in Invoice.objects.filter(
                tenancy=tenancy,
                status=Invoice.STATUS_ISSUED,
                period_end__lt=period_start,
            ).order_by("period_end", "pk"):
                outstanding = invoice_outstanding_amount(invoice)
                if outstanding > 0:
                    outstanding_invoices.append((invoice, outstanding))
                    total_outstanding += outstanding
            if total_outstanding <= 0:
                continue

            reference = f"DEMO-CATCHUP-{period_start:%Y%m}-{tenancy.unit.code}"
            payment, created = Payment.objects.get_or_create(
                reference=reference,
                defaults={
                    "tenant": tenants[tenant_key],
                    "amount": total_outstanding,
                    "source": Payment.SOURCE_BANK,
                    "notes": "Synthetic demo arrears settlement; no external transfer occurred.",
                    "received_at": _aware_at(period_start),
                    "status": Payment.STATUS_ALLOCATED,
                    "allocated_amount": total_outstanding,
                    "credit_amount": Decimal("0.00"),
                },
            )
            if not created and (
                payment.tenant_id != tenants[tenant_key].pk
                or payment.amount != total_outstanding
            ):
                raise CommandError(
                    "An existing demo arrears settlement conflicts with the expected balance."
                )
            for invoice, amount in outstanding_invoices:
                existing_amount = sum(
                    payment.allocations.filter(invoice=invoice).values_list(
                        "amount",
                        flat=True,
                    ),
                    Decimal("0.00"),
                )
                if existing_amount == amount:
                    continue
                if existing_amount:
                    raise CommandError(
                        "An existing demo arrears allocation conflicts with the expected balance."
                    )
                PaymentAllocation.objects.create(
                    payment=payment,
                    invoice=invoice,
                    amount=amount,
                )
            allocated = sum(
                payment.allocations.values_list("amount", flat=True),
                Decimal("0.00"),
            )
            if allocated != total_outstanding:
                raise CommandError(
                    "A demo arrears settlement does not balance to its allocations."
                )
            if payment.allocated_amount != allocated:
                if created:
                    payment.allocated_amount = allocated
                    payment.save(update_fields=["allocated_amount"])
                else:
                    raise CommandError(
                        "An existing demo arrears settlement has an inconsistent allocation total."
                    )
            post_tenant_payment_accounting(payment)
            receipt, created = Receipt.objects.get_or_create(
                payment=payment,
                defaults={
                    "number": f"R-{reference}",
                    "tenant": tenants[tenant_key],
                    "amount": total_outstanding,
                    "balance_after": Decimal("0.00"),
                },
            )
            if not created and (
                receipt.amount != total_outstanding
                or receipt.tenant_id != tenants[tenant_key].pk
            ):
                raise CommandError(
                    "An existing demo arrears receipt conflicts with its payment."
                )

    def _record_invoice_payment(
        self,
        *,
        tenant,
        invoice,
        reference,
        amount,
        source,
        received_at,
        notes,
    ):
        payment, created = Payment.objects.get_or_create(
            reference=reference,
            defaults={
                "tenant": tenant,
                "amount": amount,
                "source": source,
                "notes": notes,
                "received_at": received_at,
                "status": Payment.STATUS_ALLOCATED,
                "allocated_amount": amount,
                "credit_amount": Decimal("0.00"),
            },
        )
        if not created and (
            payment.tenant_id != tenant.pk
            or payment.amount != amount
            or payment.source != source
        ):
            raise CommandError(
                "An existing demo payment conflicts with the expected source data."
            )
        allocated = sum(
            payment.allocations.filter(invoice=invoice).values_list(
                "amount",
                flat=True,
            ),
            Decimal("0.00"),
        )
        if allocated != amount:
            if allocated:
                raise CommandError(
                    "An existing demo payment allocation conflicts with the invoice total."
                )
            PaymentAllocation.objects.create(
                payment=payment,
                invoice=invoice,
                amount=amount,
            )
        allocated_total = sum(
            payment.allocations.values_list("amount", flat=True),
            Decimal("0.00"),
        )
        if allocated_total != payment.amount:
            raise CommandError("A demo payment does not balance to its allocations.")
        if payment.allocated_amount != allocated_total:
            if created:
                payment.allocated_amount = allocated_total
                payment.save(update_fields=["allocated_amount"])
            else:
                raise CommandError(
                    "An existing demo payment has an inconsistent allocated amount."
                )
        post_tenant_payment_accounting(payment)
        return payment

    def _deposit_account(self, tenancy, unit_type, tenant_key, accountant):
        utility_deposits = sum(
            (
                item.deposit_amount or Decimal("0.00")
                for item in unit_type.utilities.all()
            ),
            Decimal("0.00"),
        )
        target = unit_type.security_deposit + utility_deposits
        account, created = DepositAccount.objects.get_or_create(
            tenancy=tenancy,
            defaults={"target_amount": target, "balance": Decimal("0.00")},
        )
        actual_balance = sum(
            account.entries.values_list("amount", flat=True),
            Decimal("0.00"),
        ) - sum(
            account.entries.filter(
                entry_type__in=(
                    DepositEntry.TYPE_REFUND,
                    DepositEntry.TYPE_DEDUCTION,
                )
            ).values_list("amount", flat=True),
            Decimal("0.00"),
        )
        if not created and account.balance != actual_balance:
            raise CommandError(
                "An existing demo deposit account has an inconsistent ledger balance."
            )
        if account.target_amount != target:
            account.target_amount = target
            account.save(update_fields=["target_amount", "updated_at"])

        difference = target - actual_balance
        if difference:
            entry_type = (
                DepositEntry.TYPE_TOP_UP
                if difference > 0
                else DepositEntry.TYPE_REFUND
            )
            amount = abs(difference)
            reference = f"DEMO-DEP-{tenant_key}-reconcile-{target:.2f}"
            entry, entry_created = DepositEntry.objects.get_or_create(
                reference=reference,
                defaults={
                    "account": account,
                    "entry_type": entry_type,
                    "amount": amount,
                    "description": "Synthetic demo deposit reconciliation.",
                    "created_by": accountant,
                },
            )
            if not entry_created and (
                entry.account_id != account.pk
                or entry.amount != amount
                or entry.entry_type != entry_type
            ):
                raise CommandError(
                    "An existing demo deposit reconciliation conflicts with its target."
                )
        actual_balance = sum(
            account.entries.values_list("amount", flat=True),
            Decimal("0.00"),
        ) - sum(
            account.entries.filter(
                entry_type__in=(
                    DepositEntry.TYPE_REFUND,
                    DepositEntry.TYPE_DEDUCTION,
                )
            ).values_list("amount", flat=True),
            Decimal("0.00"),
        )
        account.balance = actual_balance
        account.save(update_fields=["balance", "updated_at"])
        if account.balance != target:
            raise CommandError("A demo deposit balance does not match its target.")

    def _moveout_notice(self, tenancy, agent, period_end):
        if tenancy is None:
            return
        notice = MoveOutNotice.objects.filter(
            tenancy=tenancy,
            status__in=(MoveOutNotice.STATUS_SUBMITTED, MoveOutNotice.STATUS_ACCEPTED),
        ).first()
        if notice is None:
            MoveOutNotice.objects.create(
                tenancy=tenancy,
                requested_by=agent,
                proposed_move_out_date=period_end + timedelta(days=30),
                reason="Staging demo: planned relocation.",
            )

    def _booked_unit(self, unit, unit_type, reserved_phones, as_of):
        existing = MoveInSettlement.objects.filter(
            unit=unit,
            status__in=MoveInSettlement.OPEN_STATUSES,
        ).first()
        if existing:
            return
        property_spec = next(
            spec for spec in PROPERTIES.values()
            if spec["name"] == unit.property.name
        )
        utility_deposits = sum(
            (
                item.deposit_amount or Decimal("0.00")
                for item in unit_type.utilities.all()
            ),
            Decimal("0.00"),
        )
        rent = unit_type.monthly_rent
        security = unit_type.security_deposit
        garbage = property_spec["default_garbage_charge"]
        service_charge = property_spec["service_charge"]
        water_deposit = next(
            (
                item.deposit_amount or Decimal("0.00")
                for item in unit_type.utilities.all()
                if item.utility_type == PropertyUnitTypeUtility.UTILITY_WATER
            ),
            Decimal("0.00"),
        )
        other_utility_deposits = utility_deposits - water_deposit
        required = rent + security + utility_deposits + garbage + service_charge
        reservation = MoveInSettlement(
            unit=unit,
            tenant_name="Future Demo Applicant",
            tenant_email="future-applicant@legacyhomes.live",
            tenant_phone=self._synthetic_phone(
                "reservation:flats-f105",
                reserved_phones,
            ),
            tenant_type=Tenant.INDIVIDUAL,
            national_id_or_passport="DEMO-RESERVATION-F105",
            tenancy_type=Tenancy.TYPE_MONTH_TO_MONTH,
            tenancy_due_day=unit.property.rent_due_day,
            deposit_amount=security,
            rent_amount=rent,
            garbage_amount=garbage,
            water_deposit_amount=water_deposit,
            utility_deposit_amount=other_utility_deposits,
            utility_deposits=[
                {"name": "Water deposit", "amount": str(water_deposit)},
                {"name": "Electricity deposit", "amount": str(other_utility_deposits)},
            ],
            utility_charges=[
                {"name": "Service charge", "amount": str(service_charge)},
            ],
            total_required=required,
            outstanding_balance=required,
            expected_move_in_date=as_of + timedelta(days=14),
            status=MoveInSettlement.STATUS_RESERVED,
            booked_at=timezone.now(),
        )
        reservation.full_clean()
        reservation.save()

    def _maintenance_tickets(
        self,
        properties,
        units,
        tenancies,
        actors,
        period_start,
    ):
        previous_month_end = period_start - timedelta(days=1)
        previous_month_start = previous_month_end.replace(day=1)
        expense_specs = (
            (
                "court",
                "C102",
                "02",
                "Demo: leaking kitchen sink",
                "A leaking kitchen sink was repaired and tested.",
                MaintenanceTicket.CATEGORY_PLUMBING,
                Decimal("4800.00"),
                period_start + timedelta(days=6),
            ),
            (
                "villas",
                "V102",
                "06",
                "Demo: faulty gate light",
                "The gate light fitting was replaced and checked.",
                MaintenanceTicket.CATEGORY_ELECTRICAL,
                Decimal("3200.00"),
                period_start + timedelta(days=14),
            ),
            (
                "flats",
                "F101",
                "08",
                "Demo: water tank float valve",
                "The float valve was replaced and the tank was tested.",
                MaintenanceTicket.CATEGORY_PLUMBING,
                Decimal("5600.00"),
                period_start + timedelta(days=20),
            ),
        )
        for property_key, unit_code, tenant_key, title, resolution, category, cost, expense_date in expense_specs:
            caretaker = (
                actors["caretaker_1"]
                if property_key in {"court", "flats"}
                else actors["caretaker_2"]
            )
            tenancy = tenancies[tenant_key]
            ticket, created = MaintenanceTicket.objects.get_or_create(
                property=properties[property_key],
                unit=units[unit_code],
                title=title,
                defaults={
                    "reported_by": tenancy.tenant.portal_user,
                    "description": resolution,
                    "category": category,
                    "priority": MaintenanceTicket.PRIORITY_NORMAL,
                },
            )
            if not created and (
                ticket.property_id != properties[property_key].pk
                or ticket.unit_id != units[unit_code].pk
            ):
                raise CommandError(
                    "An existing demo maintenance request conflicts with its property or unit."
                )
            self._close_maintenance_ticket(
                ticket,
                caretaker,
                cost,
                resolution,
            )
            self._create_paid_expense(
                property_obj=properties[property_key],
                description=f"Maintenance: {title.removeprefix('Demo: ')}",
                category="Maintenance",
                amount=cost,
                effective_date=expense_date,
                paid_by=actors["director"],
                approved_by=actors["accountant"],
                submitted_by=caretaker,
                payment_reference=f"DEMO-EXP-{period_start:%Y%m}-{unit_code}",
            )

        october_expenses = (
            (
                "court",
                "Generator servicing and water pump inspection",
                Decimal("18500.00"),
                previous_month_start + timedelta(days=7),
            ),
            (
                "villas",
                "Common-area landscaping",
                Decimal("12500.00"),
                previous_month_start + timedelta(days=15),
            ),
            (
                "flats",
                "Stairwell repainting",
                Decimal("26000.00"),
                previous_month_start + timedelta(days=23),
            ),
        )
        for property_key, description, amount, expense_date in october_expenses:
            self._create_paid_expense(
                property_obj=properties[property_key],
                description=description,
                category="Repairs and maintenance",
                amount=amount,
                effective_date=expense_date,
                paid_by=actors["director"],
                approved_by=actors["accountant"],
                submitted_by=actors["agent"],
                payment_reference=f"DEMO-EXP-{previous_month_start:%Y%m}-{property_key}",
                paid_date=period_start + timedelta(days=1),
            )

    def _close_maintenance_ticket(self, ticket, caretaker, cost, resolution):
        if ticket.status != MaintenanceTicket.STATUS_CLOSED:
            ticket.assigned_to = caretaker
            if ticket.status == MaintenanceTicket.STATUS_OPEN:
                ticket.transition_to(MaintenanceTicket.STATUS_ASSIGNED)
                ticket.save()
            if ticket.status in {
                MaintenanceTicket.STATUS_ASSIGNED,
                MaintenanceTicket.STATUS_QUOTATION,
                MaintenanceTicket.STATUS_AWAITING_LANDLORD_APPROVAL,
            }:
                ticket.transition_to(MaintenanceTicket.STATUS_IN_PROGRESS)
                ticket.save()
            if ticket.status == MaintenanceTicket.STATUS_IN_PROGRESS:
                ticket.repair_cost = cost
                ticket.resolution_fundi_name = "Demo maintenance contractor"
                ticket.resolution_notes = resolution
                ticket.transition_to(MaintenanceTicket.STATUS_COMPLETED)
                ticket.save()
            if ticket.status == MaintenanceTicket.STATUS_COMPLETED:
                ticket.transition_to(MaintenanceTicket.STATUS_CLOSED)
                ticket.save()
        if (
            ticket.status != MaintenanceTicket.STATUS_CLOSED
            or ticket.repair_cost != cost
            or ticket.resolution_notes != resolution
        ):
            raise CommandError(
                "A demo maintenance request conflicts with its completed resolution."
            )

    def _create_paid_expense(
        self,
        *,
        property_obj,
        description,
        category,
        amount,
        effective_date,
        paid_by,
        approved_by,
        submitted_by,
        payment_reference,
        paid_date=None,
    ):
        paid_date = paid_date or effective_date
        expense = PropertyExpense.objects.filter(
            property=property_obj,
            description=description,
            effective_from=effective_date,
        ).first()
        if expense is None:
            expense = PropertyExpense(
                property=property_obj,
                category=category,
                description=description,
                amount=amount,
                recurrence=PropertyExpense.RECURRENCE_ONE_OFF,
                effective_from=effective_date,
                expense_period=paid_date.replace(day=1),
                submitted_by=submitted_by,
                approved_by=approved_by,
                approved_at=_aware_at(paid_date),
                status=PropertyExpense.STATUS_APPROVED,
            )
            expense.full_clean()
            expense.save()
        elif (
            expense.category != category
            or expense.amount != amount
            or expense.submitted_by_id != submitted_by.pk
        ):
            raise CommandError(
                "An existing demo expense conflicts with the expected source data."
            )

        if expense.status == PropertyExpense.STATUS_SUBMITTED:
            expense.status = PropertyExpense.STATUS_APPROVED
            expense.approved_by = approved_by
            expense.approved_at = _aware_at(paid_date)
            expense.full_clean()
            expense.save(
                update_fields=["status", "approved_by", "approved_at", "updated_at"]
            )
        if expense.status == PropertyExpense.STATUS_PAID:
            if (
                expense.payment_reference != payment_reference
                or expense.expense_period != paid_date.replace(day=1)
            ):
                raise CommandError(
                    "An existing demo expense payment conflicts with its period or reference."
                )
            return
        if expense.status != PropertyExpense.STATUS_APPROVED:
            raise CommandError("A demo expense is not in an approvable state.")
        if expense.approved_by_id == paid_by.pk:
            raise CommandError("The demo expense approver and payer must be different.")
        record_property_expense_payment(
            expense=expense,
            paid_by=paid_by,
            payment_reference=payment_reference,
            paid_at=_aware_at(paid_date),
        )

    def _draft_next_period_invoices(self, properties, tenancies, period_start):
        from users.tasks import draft_property_invoices

        for property_obj in properties.values():
            result = draft_property_invoices.run(property_obj.pk, period_start)
            if result["held"]:
                raise CommandError(
                    "A future-period demo invoice was held by the billing workflow."
                )
        invoices = Invoice.objects.filter(
            tenancy__in=tenancies.values(),
            period_start=period_start,
            invoice_type=Invoice.TYPE_STANDARD,
        )
        if invoices.count() != 12 or invoices.exclude(status=Invoice.STATUS_DRAFT).exists():
            raise CommandError(
                "The future-period demo invoices are not all in draft status."
            )

    def _tax_and_remittances(
        self,
        agency,
        properties,
        landlords,
        actors,
        period_start,
        period_end,
    ):
        tax_configuration = TaxConfiguration.objects.filter(
            agency=agency,
            effective_from=period_start,
            verification_notice=VERIFICATION_NOTICE,
        ).first()
        if tax_configuration is None:
            version = (
                TaxConfiguration.objects.filter(
                    agency=agency,
                    effective_from=period_start,
                ).order_by("-version").values_list("version", flat=True).first()
                or 0
            ) + 1
            tax_configuration = TaxConfiguration(
                agency=agency,
                version=version,
                effective_from=period_start,
                status=TaxConfiguration.STATUS_APPROVED,
                vat_registered=True,
                vat_rate=Decimal("16.00"),
                vat_on_commission_mode="exclusive",
                mri_rate=Decimal("7.50"),
                mri_annual_min_kes=Decimal("288000.00"),
                mri_annual_max_kes=Decimal("15000000.00"),
                mri_annual_threshold=Decimal("288000.00"),
                mri_filing_mode="withheld",
                default_commission_rate=Decimal("8.00"),
                default_letting_fee_rate=Decimal("0.00"),
                configured_by=actors["director"],
                approved_by=actors["accountant"],
                approved_at=timezone.now(),
                verification_notice=VERIFICATION_NOTICE,
            )
            tax_configuration.full_clean()
            tax_configuration.save()
        if (
            tax_configuration.status != TaxConfiguration.STATUS_APPROVED
            or tax_configuration.approved_by_id != actors["accountant"].pk
            or not tax_configuration.vat_registered
        ):
            raise CommandError(
                "The staging demo tax configuration is not in its expected approved state."
            )

        commission_rates = {"court": Decimal("8.00"), "villas": Decimal("8.00"), "flats": Decimal("9.00")}
        for property_key, property_obj in properties.items():
            landlord = landlords[PROPERTIES[property_key]["landlord"]]
            agreement = ManagementAgreement.objects.filter(
                landlord=landlord,
                property=property_obj,
                effective_from=period_start,
            ).first()
            if agreement is None:
                agreement = ManagementAgreement(
                    landlord=landlord,
                    property=property_obj,
                    effective_from=period_start,
                    commission_model="percentage",
                    commission_rate=commission_rates[property_key],
                    payout_day=10,
                    mri_enabled=True,
                    terms={
                        "property_classification": "residential",
                        "mri_mode": "agency_withholds",
                        "commissionable_fixed_utilities": False,
                    },
                )
                agreement.full_clean()
                agreement.save()
            elif (
                agreement.commission_model != "percentage"
                or agreement.commission_rate != commission_rates[property_key]
                or agreement.landlord_id != property_obj.landlord_id
            ):
                raise CommandError(
                    "An existing staging demo management agreement conflicts with the source data."
                )

        lock, created = AccountingPeriodLock.objects.get_or_create(
            agency=agency,
            period_start=period_start,
            defaults={
                "period_end": period_end,
                "locked_at": timezone.now(),
                "is_locked": True,
            },
        )
        if lock.period_end != period_end or not lock.is_locked:
            raise CommandError(
                "The staging demo accounting period is not locked as expected."
            )

        ensure_default_chart_of_accounts(agency)
        batch = generate_monthly_remittances(
            agency=agency,
            period_start=period_start,
        )
        if batch.status != RemittanceBatch.STATUS_COMPLETE:
            raise CommandError("The staging demo remittance batch did not complete.")

    def _reconcile_whatsapp_contacts(self, phones, actors, tenants):
        for slot, phone in phones.items():
            contact = WhatsAppContact.objects.filter(wa_id=phone).first()
            if contact is None:
                continue
            expected_user = (
                tenants["01"].portal_user
                if slot == "tenant_1"
                else tenants["08"].portal_user
                if slot == "tenant_2"
                else actors.get(slot)
            )
            expected_tenant = (
                tenants.get("01") if slot == "tenant_1"
                else tenants.get("08") if slot == "tenant_2"
                else None
            )
            valid_link = (
                contact.user_id == getattr(expected_user, "pk", None)
                and contact.tenant_id == getattr(expected_tenant, "pk", None)
                and contact.verified_at is not None
            )
            if not valid_link:
                linked_usernames = set()
                if contact.user_id:
                    linked_usernames.add(contact.user.username)
                if contact.tenant_id and contact.tenant.portal_user_id:
                    linked_usernames.add(contact.tenant.portal_user.username)
                if linked_usernames - LEGACY_DEMO_USERNAMES:
                    raise CommandError(
                        "A configured WhatsApp contact is linked to a non-demo account."
                    )
                contact.user = None
                contact.tenant = None
                contact.id_number_hash = ""
                contact.verified_at = None
                contact.failed_verifications = 0
                contact.locked_until = None
                contact.save(
                    update_fields=[
                        "user",
                        "tenant",
                        "id_number_hash",
                        "verified_at",
                        "failed_verifications",
                        "locked_until",
                        "updated_at",
                    ]
                )
                state = ConversationState.objects.filter(contact=contact).first()
                if state:
                    state.active_role = ""
                    state.active_property = None
                    state.state = {}
                    state.expires_at = None
                    state.save(
                        update_fields=[
                            "active_role",
                            "active_property",
                            "state",
                            "expires_at",
                            "updated_at",
                        ]
                    )
            else:
                contact.failed_verifications = 0
                contact.locked_until = None
                contact.save(update_fields=["failed_verifications", "locked_until", "updated_at"])
