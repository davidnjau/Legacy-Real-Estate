# Generated for manual KRA return and payment tracking.

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0093_tenant_portal_access_ended"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="taxfiling",
            name="payment_status",
            field=models.CharField(
                choices=[("unpaid", "Unpaid"), ("paid", "Paid")],
                default="unpaid",
                max_length=12,
            ),
        ),
        migrations.AddField(
            model_name="taxfiling",
            name="payment_prn",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="taxfiling",
            name="payment_amount",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True),
        ),
        migrations.AddField(
            model_name="taxfiling",
            name="payment_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="taxfiling",
            name="payment_source_account",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="tax_filing_payments",
                to="users.chartofaccount",
            ),
        ),
        migrations.AddField(
            model_name="taxfiling",
            name="payment_evidence_storage_key",
            field=models.CharField(blank=True, max_length=500),
        ),
        migrations.AddField(
            model_name="taxfiling",
            name="payment_recorded_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="recorded_tax_filing_payments",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="taxfiling",
            name="payment_recorded_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="taxfiling",
            name="payment_journal",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="tax_filing_payment",
                to="users.journalentry",
            ),
        ),
        migrations.AddConstraint(
            model_name="taxfiling",
            constraint=models.UniqueConstraint(
                condition=models.Q(("payment_prn__gt", ""), ("payment_status", "paid")),
                fields=("agency", "payment_prn"),
                name="users_paid_tax_payment_prn_unique",
            ),
        ),
    ]
