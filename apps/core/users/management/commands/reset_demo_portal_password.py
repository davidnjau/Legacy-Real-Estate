"""Reset the shared password for the seeded demo portal accounts."""

import sys

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from users.demo_accounts import SEEDED_PORTAL_USERNAMES


class Command(BaseCommand):
    help = "Set a new shared password for all seeded demo portal accounts."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password-stdin",
            action="store_true",
            help="Read the new shared password from standard input.",
        )

    def handle(self, *args, **options):
        if not options["password_stdin"]:
            raise CommandError("Use --password-stdin to provide the password safely.")

        password = sys.stdin.read()
        if not password:
            raise CommandError("The password input cannot be empty.")

        user_model = get_user_model()
        with transaction.atomic():
            users = list(
                user_model.objects.select_for_update().filter(
                    username__in=SEEDED_PORTAL_USERNAMES,
                )
            )
            found_usernames = {user.username for user in users}
            missing_usernames = sorted(set(SEEDED_PORTAL_USERNAMES) - found_usernames)
            if missing_usernames:
                raise CommandError(
                    "Cannot reset demo passwords; expected seeded accounts are missing: "
                    + ", ".join(missing_usernames)
                )

            for user in users:
                user.set_password(password)
                user.save(update_fields=["password"])

        self.stdout.write(
            self.style.SUCCESS(
                f"Updated passwords for {len(users)} seeded demo portal accounts."
            )
        )
