from django.core.management.base import BaseCommand

from users.models import MoveInPackage, Tenancy, Unit
from users.move_in import sync_move_in_occupancy


class Command(BaseCommand):
    help = "Mark move-in units occupied after the caretaker handover is submitted."

    def handle(self, *args, **options):
        tenancy_ids = Tenancy.objects.filter(
            status=Tenancy.STATUS_ACTIVE,
            unit__status=Unit.STATUS_BOOKED,
            move_in_package__handover_status__in=(
                MoveInPackage.HANDOVER_STATUS_SUBMITTED,
                MoveInPackage.HANDOVER_STATUS_CONFIRMED,
            ),
        ).order_by("pk").values_list("pk", flat=True)
        transitioned = sum(
            sync_move_in_occupancy(tenancy_id) for tenancy_id in tenancy_ids
        )
        self.stdout.write(
            self.style.SUCCESS(f"Marked {transitioned} inspected move-in unit(s) occupied.")
        )
