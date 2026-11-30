from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import TestCase


class SyncChurchsuiteGroupsCommandTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="jenny", email="j@example.com")

    def run_command(self, *args):
        out = StringIO()
        call_command("sync_churchsuite_groups", *args, stdout=out)
        return out.getvalue()

    @patch("small_groups.management.commands.sync_churchsuite_groups.sync_churchsuite_groups_for_user")
    def test_user_by_username_runs_task_synchronously_and_prints_result(self, task):
        task.return_value = "Synced 1 group(s) for user 1"

        output = self.run_command("--user", "jenny")

        task.assert_called_once_with(self.user.pk)
        task.delay.assert_not_called()
        self.assertIn("Synced 1 group(s) for user 1", output)

    @patch("small_groups.management.commands.sync_churchsuite_groups.sync_churchsuite_groups_for_user")
    def test_user_by_id(self, task):
        task.return_value = "ok"

        self.run_command("--user", str(self.user.pk))

        task.assert_called_once_with(self.user.pk)

    def test_unknown_user_is_an_error(self):
        with self.assertRaises(CommandError):
            self.run_command("--user", "nobody")

    @patch("small_groups.management.commands.sync_churchsuite_groups.sync_all_churchsuite_groups")
    def test_all_runs_bulk_task_synchronously_and_prints_result(self, task):
        task.return_value = "Synced 3 user(s), skipped 0"

        output = self.run_command("--all")

        task.assert_called_once_with()
        task.delay.assert_not_called()
        self.assertIn("Synced 3 user(s), skipped 0", output)

    def test_requires_user_or_all(self):
        with self.assertRaises(CommandError):
            self.run_command()
