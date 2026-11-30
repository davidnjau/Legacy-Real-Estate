import json
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from users.financial_ledger import ensure_default_chart_of_accounts, post_journal_entry
from users.models import (
    Agency,
    AgencyMembership,
    AuditLog,
    Branch,
    DepositAccount,
    DepositEntry,
    InterPotTransfer,
    Invoice,
    JournalLine,
    Property,
    Tenant,
    Tenancy,
    Unit,
    UserProfile,
)


class AccountantWorkflowTests(TestCase):
    def setUp(self):
        self.agency = Agency.objects.create(name="Treasury Agency", slug="treasury-agency")
        self.branch = Branch.objects.create(agency=self.agency, name="Nakuru", town="Nakuru")
        self.accountant = get_user_model().objects.create_user(
            username="treasury-accountant",
            password="test-password",
        )
        profile = UserProfile.objects.create(user=self.accountant, name="Treasury Accountant")
        membership = AgencyMembership.objects.create(profile=profile, agency=self.agency)
        role, _ = Group.objects.get_or_create(name="Accountant")
        membership.roles.add(role)
        self.client.force_login(self.accountant)
        self.accounts = ensure_default_chart_of_accounts(self.agency)

    def post_json(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")

    def test_interpot_transfer_posts_balanced_journal_and_is_idempotent(self):
        payload = {
            "from_account_id": self.accounts["1000"].pk,
            "to_account_id": self.accounts["1050"].pk,
            "amount": "1250.00",
            "reference": "SWEEP-TEST-1",
            "transferred_at": date.today().isoformat(),
        }
        response = self.post_json(reverse("accountant-interpot-transfer"), payload)
        self.assertEqual(response.status_code, 201, response.content)
        transfer = InterPotTransfer.objects.get(reference="SWEEP-TEST-1")
        lines = JournalLine.objects.filter(entry=transfer.journal_entry)
        self.assertEqual(sum(line.debit for line in lines), Decimal("1250.00"))
        self.assertEqual(sum(line.credit for line in lines), Decimal("1250.00"))

        repeated = self.post_json(reverse("accountant-interpot-transfer"), payload)
        self.assertEqual(repeated.status_code, 201, repeated.content)
        self.assertEqual(InterPotTransfer.objects.filter(reference="SWEEP-TEST-1").count(), 1)

    def test_cash_close_is_audited_and_cannot_be_recorded_twice(self):
        payload = {
            "date": date.today().isoformat(),
            "counted_cash": "0.00",
            "counted_cheques": "0.00",
            "banked_cash": "0.00",
            "banked_cheques": "0.00",
        }
        response = self.post_json(reverse("accountant-cash-close"), payload)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(AuditLog.objects.filter(action="accountant.cash_close_recorded").exists())
        duplicate = self.post_json(reverse("accountant-cash-close"), payload)
        self.assertEqual(duplicate.status_code, 409, duplicate.content)

    def test_treasury_load_succeeds_when_refund_and_shortfall_ledgers_are_empty(self):
        response = self.client.get(reverse("accountant-treasury"))

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["deposit_refunds"], [])
        self.assertEqual(response.json()["shortfalls"], [])

    def test_financial_reports_and_journal_export_are_available(self):
        report = self.client.get(reverse("accountant-financial-reports"))
        self.assertEqual(report.status_code, 200, report.content)
        self.assertIn("trust_balance_sheet", report.json())
        self.assertIn("arrears_ageing", report.json())

        exported = self.client.get(
            reverse("accountant-financial-reports"),
            {"format": "sage_csv", "from": date.today().isoformat(), "to": date.today().isoformat()},
        )
        self.assertEqual(exported.status_code, 200)
        self.assertIn(b"Date,Reference,Account,Description,Debit,Credit", exported.content)

    def _create_tenancy(self, *, branch, property_name, tenant_name, unit_code):
        property_obj = Property.objects.create(
            branch=branch,
            name=property_name,
            property_type="Apartment",
            location=branch.town,
        )
        unit = Unit.objects.create(
            property=property_obj,
            code=unit_code,
            unit_type="Apartment",
        )
        tenant = Tenant.objects.create(
            branch=branch,
            tenant_type=Tenant.INDIVIDUAL,
            name=tenant_name,
            phone=f"2547{len(tenant_name):08d}",
        )
        tenancy = Tenancy.objects.create(
            unit=unit,
            tenant=tenant,
            tenancy_type=Tenancy.TYPE_MONTH_TO_MONTH,
            start_date=date.today() - timedelta(days=365),
        )
        return property_obj, unit, tenant, tenancy

    def _create_arrears_invoice(self, *, branch, tenancy, number, days_overdue):
        due_date = date.today() - timedelta(days=days_overdue)
        return Invoice.objects.create(
            branch=branch,
            tenancy=tenancy,
            number=number,
            period_start=due_date,
            period_end=due_date,
            due_date=due_date,
            total=Decimal("100.00"),
        )

    def _post_deposit_balance(self, *, property_obj, tenancy, reference):
        post_journal_entry(
            agency=self.agency,
            reference=reference,
            event_type="move_in_payment",
            description="Tenant deposit receipt",
            effective_at=timezone.now(),
            created_by=self.accountant,
            lines=[
                {
                    "account": self.accounts["1050"],
                    "debit": Decimal("100.00"),
                    "property": property_obj,
                    "tenancy": tenancy,
                },
                {
                    "account": self.accounts["2100"],
                    "credit": Decimal("75.00"),
                    "property": property_obj,
                    "tenancy": tenancy,
                    "charge_category": "security_deposit",
                },
                {
                    "account": self.accounts["2110"],
                    "credit": Decimal("25.00"),
                    "property": property_obj,
                    "tenancy": tenancy,
                    "charge_category": "utility_deposit",
                },
            ],
        )

    def test_ledgers_filter_by_branch_property_and_age_paginate_and_export_filtered_rows(self):
        today = date.today()
        other_branch = Branch.objects.create(
            agency=self.agency,
            name="Nairobi",
            town="Nairobi",
        )
        property_one, _, tenant_one, tenancy_one = self._create_tenancy(
            branch=self.branch,
            property_name="Nakuru Court",
            tenant_name="Nakuru Tenant One",
            unit_code="N1",
        )
        property_two, _, tenant_two, tenancy_two = self._create_tenancy(
            branch=self.branch,
            property_name="Nakuru Heights",
            tenant_name="Nakuru Tenant Two",
            unit_code="N2",
        )
        property_three, _, _, tenancy_three = self._create_tenancy(
            branch=other_branch,
            property_name="Nairobi Court",
            tenant_name="Nairobi Tenant",
            unit_code="N3",
        )
        self._create_arrears_invoice(
            branch=self.branch,
            tenancy=tenancy_one,
            number="NKR-001",
            days_overdue=5,
        )
        self._create_arrears_invoice(
            branch=self.branch,
            tenancy=tenancy_two,
            number="NKR-002",
            days_overdue=20,
        )
        self._create_arrears_invoice(
            branch=other_branch,
            tenancy=tenancy_three,
            number="NBO-001",
            days_overdue=70,
        )
        self._post_deposit_balance(
            property_obj=property_one,
            tenancy=tenancy_one,
            reference="DEPOSIT-NKR-1",
        )
        self._post_deposit_balance(
            property_obj=property_two,
            tenancy=tenancy_two,
            reference="DEPOSIT-NKR-2",
        )
        self._post_deposit_balance(
            property_obj=property_three,
            tenancy=tenancy_three,
            reference="DEPOSIT-NBO-1",
        )

        params = {
            "from": today.isoformat(),
            "to": today.isoformat(),
            "branch_id": self.branch.pk,
            "age_bucket": "1-30",
            "page_size": 1,
        }
        first_page = self.client.get(reverse("accountant-financial-reports"), params)
        self.assertEqual(first_page.status_code, 200, first_page.content)
        data = first_page.json()
        self.assertEqual(data["arrears_pagination"]["total"], 2)
        self.assertEqual(data["rent_roll"][0]["invoice_number"], "NKR-002")
        self.assertEqual(data["deposits_pagination"]["total"], 2)
        self.assertEqual(data["deposits_held"][0]["tenant"], tenant_one.name)
        self.assertEqual(data["deposits_held"][0]["security_deposit"], "75.00")
        self.assertEqual(data["deposits_held"][0]["utility_deposit"], "25.00")

        second_page = self.client.get(
            reverse("accountant-financial-reports"),
            {**params, "arrears_page": 2, "deposits_page": 2},
        )
        self.assertEqual(second_page.status_code, 200, second_page.content)
        self.assertEqual(second_page.json()["rent_roll"][0]["invoice_number"], "NKR-001")
        self.assertEqual(second_page.json()["deposits_held"][0]["tenant"], tenant_two.name)

        property_filter = self.client.get(
            reverse("accountant-financial-reports"),
            {**params, "property_id": property_two.pk},
        )
        self.assertEqual(property_filter.status_code, 200, property_filter.content)
        self.assertEqual(
            [row["invoice_number"] for row in property_filter.json()["rent_roll"]],
            ["NKR-002"],
        )

        export = self.client.get(
            reverse("accountant-financial-reports"),
            {
                **params,
                "format": "csv",
                "report": "deposits",
                "property_id": property_two.pk,
            },
        )
        self.assertEqual(export.status_code, 200, export.content)
        self.assertIn(
            b"Tenant,Branch,Property,Unit,Security deposit,Utility deposit,Unclassified deposit,Total deposits held",
            export.content,
        )
        self.assertIn(tenant_two.name.encode(), export.content)
        self.assertNotIn(tenant_one.name.encode(), export.content)

    def test_aggregate_legacy_deposit_balance_is_included_as_unclassified(self):
        property_obj, _, tenant, tenancy = self._create_tenancy(
            branch=self.branch,
            property_name="Legacy Deposit Court",
            tenant_name="Legacy Deposit Tenant",
            unit_code="LD1",
        )
        account = DepositAccount.objects.create(
            tenancy=tenancy,
            target_amount=Decimal("100.00"),
            balance=Decimal("100.00"),
        )
        DepositEntry.objects.create(
            account=account,
            entry_type=DepositEntry.TYPE_RECEIPT,
            amount=Decimal("100.00"),
            reference="LEGACY-DEPOSIT-1",
            description="Legacy aggregate deposit receipt",
            created_by=self.accountant,
        )

        response = self.client.get(
            reverse("accountant-financial-reports"),
            {"from": date.today().isoformat(), "to": date.today().isoformat()},
        )
        self.assertEqual(response.status_code, 200, response.content)
        row = response.json()["deposits_held"][0]
        self.assertEqual(row["tenant"], tenant.name)
        self.assertEqual(row["property"], property_obj.name)
        self.assertEqual(row["security_deposit"], "0.00")
        self.assertEqual(row["utility_deposit"], "0.00")
        self.assertEqual(row["unclassified_deposit"], "100.00")
