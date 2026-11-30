from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from users.financial_policies import (
    approve_agreement_terms,
    approve_tax_configuration,
    agreement_terms_for,
    commissionable_fixed_utility,
    next_month_start,
    propose_agreement_terms,
    propose_tax_configuration,
    reject_agreement_terms,
    reject_tax_configuration,
    tax_configuration_for,
)
from users.models import (
    Agency,
    AgencyMembership,
    AuditLog,
    Branch,
    Landlord,
    ManagementAgreement,
    Property,
    TaxConfiguration,
    UserProfile,
)
from users.roles import BRANCH_MANAGER_ROLE, SUPER_ADMIN_ROLE


class FinancialPolicyTests(TestCase):
    def setUp(self):
        self.agency = Agency.objects.create(name="Policy Test", slug="policy-test")
        self.branch = Branch.objects.create(agency=self.agency, name="Nakuru", town="Nakuru")
        self.landlord = Landlord.objects.create(
            branch=self.branch,
            name="Policy Landlord",
            id_or_registration_number="POL-1",
            phone="254712345678",
        )
        self.property = Property.objects.create(
            branch=self.branch,
            landlord=self.landlord,
            name="Policy House",
            property_type="Apartment",
            location="Nakuru",
        )
        self.maker = get_user_model().objects.create_user(
            username="policy-maker",
            password="test-password",
        )
        self.checker = get_user_model().objects.create_user(
            username="policy-checker",
            password="test-password",
        )
        self.agreement = ManagementAgreement.objects.create(
            landlord=self.landlord,
            effective_from=next_month_start().replace(year=2020),
            commission_model="percentage",
            commission_rate="8.00",
        )

    def test_agreement_terms_require_maker_checker_and_are_effective_dated(self):
        effective_from = next_month_start()
        proposal = propose_agreement_terms(
            agreement=self.agreement,
            effective_from=effective_from,
            terms={
                "commission_model": "percentage",
                "commission_rate": "10",
                "commissionable_fixed_utilities": ["Garbage"],
            },
            requested_by=self.maker,
        )
        with self.assertRaises(ValidationError):
            approve_agreement_terms(version=proposal, approved_by=self.maker)

        approved = approve_agreement_terms(version=proposal, approved_by=self.checker)
        resolved_agreement, terms = agreement_terms_for(
            landlord=self.landlord,
            property_obj=self.property,
            period_start=effective_from,
        )

        self.assertEqual(resolved_agreement.pk, self.agreement.pk)
        self.assertEqual(approved.status, "approved")
        self.assertEqual(terms["commission_rate"], "10")
        self.assertTrue(commissionable_fixed_utility(terms, "garbage"))
        with self.assertRaises(ValidationError):
            propose_agreement_terms(
                agreement=self.agreement,
                effective_from=effective_from,
                terms=terms,
                requested_by=self.maker,
            )

    def test_mixed_agreement_terms_are_versioned_and_rejections_are_auditable(self):
        proposal = propose_agreement_terms(
            agreement=self.agreement,
            effective_from=next_month_start(),
            terms={
                "commission_model": "mixed",
                "commission_rate": "5",
                "fixed_fee": "1200",
            },
            requested_by=self.maker,
        )
        self.assertEqual(proposal.terms["commission_model"], "mixed")

        rejected = reject_agreement_terms(
            version=proposal,
            rejected_by=self.checker,
            reason="Please attach the signed agreement.",
        )
        self.assertEqual(rejected.status, "rejected")
        self.assertEqual(rejected.rejection_reason, "Please attach the signed agreement.")

        replacement = propose_agreement_terms(
            agreement=self.agreement,
            effective_from=next_month_start(),
            terms={
                "commission_model": "mixed",
                "commission_rate": "5",
                "fixed_fee": "1200",
            },
            requested_by=self.maker,
        )
        self.assertEqual(replacement.version, proposal.version + 1)

    def _add_membership(self, user, role_name):
        profile, _ = UserProfile.objects.get_or_create(
            user=user,
            defaults={"name": user.get_username()},
        )
        membership, _ = AgencyMembership.objects.get_or_create(
            profile=profile,
            agency=self.agency,
        )
        role, _ = Group.objects.get_or_create(name=role_name)
        membership.roles.add(role)
        membership.branches.add(self.branch)
        return membership

    def test_director_tax_policy_api_saves_directly_and_records_audit(self):
        self._add_membership(self.maker, SUPER_ADMIN_ROLE)
        self._add_membership(self.checker, SUPER_ADMIN_ROLE)
        self.client.force_login(self.maker)
        initial = self.client.get(
            f"/api/v1/director/tax-configurations?agency_id={self.agency.pk}"
        )
        self.assertEqual(initial.status_code, 200, initial.content)
        self.assertEqual(
            initial.json()["form_defaults"]["effective_from"],
            next_month_start().isoformat(),
        )
        self.assertIn("mri_rate", initial.json()["form_defaults"])
        self.assertIn("vat_registered", initial.json()["form_defaults"])
        self.assertIn("vat_on_commission_mode", initial.json()["form_defaults"])
        self.assertIn("default_commission_rate", initial.json()["form_defaults"])
        self.assertIn("default_letting_fee_rate", initial.json()["form_defaults"])
        save_response = self.client.post(
            "/api/v1/director/tax-configurations",
            data={
                "agency_id": self.agency.pk,
                "effective_from": next_month_start().isoformat(),
                "vat_registered": True,
                "vat_rate": "16",
                "vat_on_commission_mode": "inclusive",
                "mri_rate": "7.5",
                "default_commission_rate": "8",
                "default_letting_fee_rate": "50",
                "monthly_remittance_day": 10,
                "grace_period_days": 5,
            },
            content_type="application/json",
        )
        self.assertEqual(save_response.status_code, 201, save_response.content)
        configuration = TaxConfiguration.objects.get(
            pk=save_response.json()["configuration"]["id"]
        )
        self.assertEqual(configuration.status, TaxConfiguration.STATUS_APPROVED)
        self.assertEqual(configuration.configured_by, self.maker)
        self.assertEqual(configuration.approved_by, self.maker)
        self.assertEqual(configuration.vat_on_commission_mode, "inclusive")
        self.assertEqual(configuration.default_commission_rate, Decimal("8.00"))

        removed_decision_route = self.client.post(
            f"/api/v1/director/tax-configurations/{configuration.pk}/decision",
            data={"agency_id": self.agency.pk, "action": "approve"},
            content_type="application/json",
        )
        self.assertEqual(removed_decision_route.status_code, 404)
        audit_event = AuditLog.objects.get(
            agency=self.agency,
            action="tax_policy.configured",
            entity="TaxConfiguration",
        )
        self.assertEqual(audit_event.user, self.maker)
        self.assertEqual(
            Decimal(audit_event.new_values["default_commission_rate"]),
            Decimal("8.00"),
        )

        forbidden_legacy_update = self.client.patch(
            "/api/v1/director/settings",
            data={"agency_id": self.agency.pk, "mri_tax_rate": "9"},
            content_type="application/json",
        )
        self.assertEqual(forbidden_legacy_update.status_code, 400)

    def test_agreement_terms_use_manager_checker_queue_and_agency_scope(self):
        self._add_membership(self.maker, SUPER_ADMIN_ROLE)
        self._add_membership(self.checker, BRANCH_MANAGER_ROLE)
        self.client.force_login(self.maker)
        proposal_response = self.client.post(
            f"/api/v1/landlords/{self.landlord.pk}/agreements/{self.agreement.pk}/versions",
            data={
                "effective_from": next_month_start().isoformat(),
                "terms": {
                    "commission_model": "mixed",
                    "commission_rate": "5",
                    "fixed_fee": "1200",
                },
            },
            content_type="application/json",
        )
        self.assertEqual(proposal_response.status_code, 201, proposal_response.content)
        version_id = proposal_response.json()["version"]["id"]

        self.client.force_login(self.checker)
        queue = self.client.get(
            f"/api/v1/manager/agreement-term-approvals?agency_id={self.agency.pk}"
        )
        self.assertEqual(queue.status_code, 200, queue.content)
        self.assertEqual([item["id"] for item in queue.json()["versions"]], [version_id])

        decision = self.client.post(
            f"/api/v1/manager/agreement-term-versions/{version_id}/decision",
            data={
                "action": "approve",
                "reason": "Verified the proposed agreement terms.",
            },
            content_type="application/json",
        )
        self.assertEqual(decision.status_code, 200, decision.content)
        self.assertEqual(decision.json()["version"]["status"], "approved")

    def test_tax_configuration_uses_approved_versions_not_hard_coded_rates(self):
        effective_from = next_month_start()
        configuration = propose_tax_configuration(
            agency=self.agency,
            configured_by=self.maker,
            values={
                "effective_from": effective_from.isoformat(),
                "vat_registered": True,
                "vat_rate": "16",
                "mri_rate": "7.5",
                "mri_annual_threshold": "2400000",
            },
        )
        with self.assertRaises(ValidationError):
            tax_configuration_for(agency=self.agency, period_start=effective_from)
        with self.assertRaises(ValidationError):
            approve_tax_configuration(configuration=configuration, approved_by=self.maker)

        approved = approve_tax_configuration(
            configuration=configuration,
            approved_by=self.checker,
        )

        self.assertEqual(
            tax_configuration_for(agency=self.agency, period_start=effective_from).pk,
            approved.pk,
        )
        self.assertEqual(approved.mri_rate, Decimal("7.50"))

    def test_tax_policy_approval_closes_prior_version_and_requires_checker(self):
        previous = TaxConfiguration.objects.create(
            agency=self.agency,
            effective_from=date(2026, 1, 1),
            vat_registered=False,
            vat_rate="16.00",
            mri_rate="7.50",
            mri_annual_min_kes="288000",
            mri_annual_max_kes="15000000",
            mri_annual_threshold="288000",
            mri_filing_mode="withheld",
            verification_notice="Verify with a CPA-K.",
            configured_by=self.maker,
            approved_by=self.checker,
            approved_at=timezone.now(),
            status=TaxConfiguration.STATUS_APPROVED,
        )
        proposal = propose_tax_configuration(
            agency=self.agency,
            configured_by=self.maker,
            values={
                "effective_from": next_month_start().isoformat(),
                "vat_registered": True,
                "vat_on_commission_mode": "inclusive",
                "vat_rate": "16",
                "mri_rate": "7.5",
                "mri_annual_min_kes": "288000",
                "mri_annual_max_kes": "15000000",
                "mri_filing_mode": "withheld",
            },
        )
        with self.assertRaises(ValidationError):
            approve_tax_configuration(configuration=proposal, approved_by=self.maker)
        approved = approve_tax_configuration(
            configuration=proposal,
            approved_by=self.checker,
        )

        previous.refresh_from_db()
        self.assertEqual(previous.effective_to, next_month_start() - timedelta(days=1))
        self.assertEqual(approved.vat_on_commission_mode, "inclusive")
        self.assertEqual(approved.mri_annual_min_kes, Decimal("288000.00"))

    def test_rejected_tax_policy_can_be_replaced_without_mutating_history(self):
        values = {
            "effective_from": next_month_start().isoformat(),
            "vat_registered": False,
            "verification_notice": "Verify all assumptions with a CPA-K.",
        }
        proposal = propose_tax_configuration(
            agency=self.agency,
            configured_by=self.maker,
            values=values,
        )
        rejected = reject_tax_configuration(
            configuration=proposal,
            rejected_by=self.checker,
            reason="Confirm the filing period.",
        )
        replacement = propose_tax_configuration(
            agency=self.agency,
            configured_by=self.maker,
            values=values,
        )

        self.assertEqual(rejected.status, TaxConfiguration.STATUS_REJECTED)
        self.assertEqual(rejected.rejection_reason, "Confirm the filing period.")
        self.assertEqual(replacement.version, proposal.version + 1)

