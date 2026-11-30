from django.db import migrations, models
from django.conf import settings
import django.db.models.deletion


def backfill_move_out_refund_invoices(apps, schema_editor):
    MoveOutSettlement = apps.get_model("users", "MoveOutSettlement")
    MoveOutRefundInvoice = apps.get_model("users", "MoveOutRefundInvoice")
    database = schema_editor.connection.alias
    for settlement in (
        MoveOutSettlement.objects.using(database)
        .select_related("tenancy__unit__property")
        .filter(status__in=("approved", "paid"), refund_amount__gt=0)
        .iterator()
    ):
        issued_at = settlement.reviewed_at or settlement.created_at
        branch_id = settlement.tenancy.unit.property.branch_id
        MoveOutRefundInvoice.objects.using(database).create(
            settlement_id=settlement.pk,
            number=f"MO-{branch_id}-{issued_at.year}-{settlement.pk:06d}",
            revision=1,
            refund_amount=settlement.refund_amount,
            status="paid" if settlement.status == "paid" else "issued",
            issued_at=issued_at,
            issued_by_id=settlement.reviewed_by_id or settlement.prepared_by_id,
            payout_reference=settlement.payout_reference or "",
            payout_date=settlement.payout_date,
            paid_by_id=settlement.payout_recorded_by_id,
        )


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0075_moveinsettlement_tenant_link_sms"),
    ]

    operations = [
        migrations.CreateModel(
            name="MoveOutRefundInvoice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("number", models.CharField(max_length=50, unique=True)),
                ("revision", models.PositiveSmallIntegerField(default=1)),
                ("refund_amount", models.DecimalField(decimal_places=2, max_digits=12)),
                ("status", models.CharField(choices=[("issued", "Issued"), ("paid", "Paid"), ("void", "Void")], default="issued", max_length=10)),
                ("issued_at", models.DateTimeField()),
                ("payout_reference", models.CharField(blank=True, max_length=100)),
                ("payout_date", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("issued_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="issued_move_out_refund_invoices", to=settings.AUTH_USER_MODEL)),
                ("paid_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="paid_move_out_refund_invoices", to=settings.AUTH_USER_MODEL)),
                ("settlement", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="refund_invoices", to="users.moveoutsettlement")),
            ],
            options={
                "ordering": ["-issued_at", "-id"],
            },
        ),
        migrations.AddConstraint(
            model_name="moveoutrefundinvoice",
            constraint=models.UniqueConstraint(fields=("settlement", "revision"), name="users_moveoutrefund_settlement_revision_unique"),
        ),
        migrations.AddConstraint(
            model_name="moveoutrefundinvoice",
            constraint=models.CheckConstraint(condition=models.Q(("refund_amount__gt", 0)), name="users_moveoutrefund_amount_positive"),
        ),
        migrations.RunPython(backfill_move_out_refund_invoices, migrations.RunPython.noop),
    ]
