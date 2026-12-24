from unittest.mock import patch

from allauth.socialaccount.models import SocialAccount
from django.contrib.auth.models import Group, User
from django.test import TestCase

from churchsuite_api.connection import ApiConnectionError, NoApiConnection
from churchsuite_api.moderators import refresh_moderator_status, sync_all_moderators


def link(user, contact_id):
    return SocialAccount.objects.create(
        user=user,
        provider="churchsuite",
        uid=f"login-{contact_id}",
        extra_data={"sub": f"login-{contact_id}", "contact_id": contact_id},
    )


class ModeratorTestMixin:
    def setUp(self):
        super().setUp()
        for target, kwargs in [
            ("churchsuite_api.moderators.get_access_token", {"return_value": "api-token"}),
            ("churchsuite_api.moderators.fetch_contact_ids_with_tag", {"return_value": {10}}),
        ]:
            patcher = patch(target, **kwargs)
            setattr(self, "mock_" + target.rsplit(".", 1)[1], patcher.start())
            self.addCleanup(patcher.stop)

    def assertModerator(self, user, expected):
        user.refresh_from_db()
        self.assertEqual(user.is_staff, expected)
        self.assertEqual(user.groups.filter(name="Staff").exists(), expected)


class RefreshModeratorStatusTests(ModeratorTestMixin, TestCase):
    def test_tagged_contact_becomes_staff(self):
        user = User.objects.create_user(username="mod")
        link(user, 10)

        refresh_moderator_status(user)

        self.assertModerator(user, True)
        self.mock_fetch_contact_ids_with_tag.assert_called_once_with("api-token", 1482)

    def test_losing_the_tag_removes_staff(self):
        user = User.objects.create_user(username="former", is_staff=True)
        user.groups.add(Group.objects.create(name="Staff"))
        link(user, 20)

        refresh_moderator_status(user)

        self.assertModerator(user, False)

    def test_untagged_member_stays_a_member(self):
        user = User.objects.create_user(username="member")
        link(user, 20)

        refresh_moderator_status(user)

        self.assertModerator(user, False)

    def test_superusers_are_never_changed(self):
        user = User.objects.create_superuser(username="root", is_staff=True)
        link(user, 20)

        refresh_moderator_status(user)

        user.refresh_from_db()
        self.assertTrue(user.is_staff)
        self.mock_fetch_contact_ids_with_tag.assert_not_called()

    def test_user_without_contact_id_is_left_alone(self):
        user = User.objects.create_user(username="nolink", is_staff=True)

        refresh_moderator_status(user)

        user.refresh_from_db()
        self.assertTrue(user.is_staff)

    def test_status_is_unchanged_when_churchsuite_cannot_be_reached(self):
        user = User.objects.create_user(username="mod", is_staff=True)
        link(user, 20)
        for error in (NoApiConnection(), ApiConnectionError("x"), RuntimeError("down")):
            with self.subTest(error=type(error).__name__):
                self.mock_get_access_token.side_effect = error

                refresh_moderator_status(user)

                user.refresh_from_db()
                self.assertTrue(user.is_staff)


class SyncAllModeratorsTests(ModeratorTestMixin, TestCase):
    def test_updates_every_linked_user_with_one_lookup(self):
        mod = User.objects.create_user(username="mod")
        link(mod, 10)
        former = User.objects.create_user(username="former", is_staff=True)
        link(former, 20)
        root = User.objects.create_superuser(username="root")
        link(root, 30)

        result = sync_all_moderators()

        self.assertModerator(mod, True)
        self.assertModerator(former, False)
        root.refresh_from_db()
        self.assertTrue(root.is_staff)
        self.mock_fetch_contact_ids_with_tag.assert_called_once()
        self.assertIn("1 moderator", result)

    def test_reports_when_the_api_is_not_connected(self):
        self.mock_get_access_token.side_effect = NoApiConnection()

        self.assertEqual(sync_all_moderators(), "ChurchSuite API is not connected")
