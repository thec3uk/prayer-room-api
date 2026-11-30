from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from small_groups.tasks import (
    sync_all_churchsuite_groups,
    sync_churchsuite_groups_for_user,
)


class Command(BaseCommand):
    help = (
        "Sync ChurchSuite small-group membership now, without a Celery worker. "
        "Use --user for one user (username or id) or --all for everyone."
    )

    def add_arguments(self, parser):
        target = parser.add_mutually_exclusive_group(required=True)
        target.add_argument("--user", help="Username or numeric user id to sync.")
        target.add_argument(
            "--all",
            action="store_true",
            help="Run the nightly sync for every ChurchSuite-linked user.",
        )

    def handle(self, *args, **options):
        # Calling a task directly runs it synchronously, in this process.
        if options["all"]:
            result = sync_all_churchsuite_groups()
        else:
            user = self._find_user(options["user"])
            result = sync_churchsuite_groups_for_user(user.pk)
        self.stdout.write(str(result))

    def _find_user(self, value):
        lookup = {"pk": int(value)} if value.isdigit() else {"username": value}
        try:
            return User.objects.get(**lookup)
        except User.DoesNotExist:
            raise CommandError(f"No user matching {value!r}")
