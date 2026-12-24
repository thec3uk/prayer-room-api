from unittest.mock import patch

from allauth.socialaccount.models import SocialAccount
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from churchsuite_api.connection import ApiConnectionError, NoApiConnection
from small_groups.models import C3Group, C3GroupMembership
from small_groups.tasks import sync_all_churchsuite_groups, sync_churchsuite_groups_for_user


def churchsuite_extra_data(contact_id):
    """
    What the My ChurchSuite sign-in stores: its OpenID Connect userinfo,
    which includes the person's contact_id (via the resource_id scope).
    """
    return {"sub": f"login-{contact_id}", "contact_id": contact_id, "email_verified": False}


class ApiTokenMixin:
    """All ChurchSuite API calls use the admin-authorised API connection."""

    def setUp(self):
        super().setUp()
        patcher = patch("small_groups.tasks.get_access_token", return_value="api-token")
        self.mock_get_access_token = patcher.start()
        self.addCleanup(patcher.stop)


class SyncChurchsuiteGroupsForUserTests(ApiTokenMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user(username="jenny", email="jenny@example.com")
        self.social_account = SocialAccount.objects.create(
            user=self.user,
            provider="churchsuite",
            uid="login-6",
            extra_data=churchsuite_extra_data(6),
        )

    @patch("small_groups.tasks.churchsuite.fetch_group_details")
    @patch("small_groups.tasks.churchsuite.fetch_group_ids_for_contact")
    def test_creates_group_and_membership_for_new_group(
        self, mock_fetch_ids, mock_fetch_details
    ):
        mock_fetch_ids.return_value = [46]
        mock_fetch_details.return_value = {
            "id": 46,
            "name": "Wednesday Women",
            "ends_at": None,
        }

        sync_churchsuite_groups_for_user(self.user.pk)

        group = C3Group.objects.get(churchsuite_id=46)
        self.assertEqual(group.name, "Wednesday Women")
        self.assertTrue(group.is_active)
        self.assertTrue(
            C3GroupMembership.objects.filter(user=self.user, group=group).exists()
        )
        mock_fetch_ids.assert_called_once_with("api-token", 6)
        mock_fetch_details.assert_called_once_with("api-token", 46)

    @patch("small_groups.tasks.churchsuite.fetch_group_details")
    @patch("small_groups.tasks.churchsuite.fetch_group_ids_for_contact")
    def test_reuses_existing_group_without_refetching_details(
        self, mock_fetch_ids, mock_fetch_details
    ):
        existing_group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=46)
        mock_fetch_ids.return_value = [46]

        sync_churchsuite_groups_for_user(self.user.pk)

        mock_fetch_details.assert_not_called()
        self.assertTrue(
            C3GroupMembership.objects.filter(user=self.user, group=existing_group).exists()
        )

    @patch("small_groups.tasks.churchsuite.fetch_group_ids_for_contact")
    def test_removes_membership_no_longer_present(self, mock_fetch_ids):
        group = C3Group.objects.create(name="Old Group", churchsuite_id=99)
        C3GroupMembership.objects.create(
            user=self.user, group=group, last_synced_at=timezone.now()
        )
        mock_fetch_ids.return_value = []

        sync_churchsuite_groups_for_user(self.user.pk)

        self.assertFalse(
            C3GroupMembership.objects.filter(user=self.user, group=group).exists()
        )

    @patch("small_groups.tasks.churchsuite.fetch_group_ids_for_contact", return_value=[])
    def test_uses_the_most_recently_used_churchsuite_account(self, mock_fetch_ids):
        # A record from the old admin-app login has no contact_id; the
        # person's newer My ChurchSuite record must win.
        self.social_account.delete()
        old = SocialAccount.objects.create(
            user=self.user, provider="churchsuite", uid="7", extra_data={"id": 3}
        )
        SocialAccount.objects.filter(pk=old.pk).update(
            last_login=timezone.now() - timezone.timedelta(days=365)
        )
        SocialAccount.objects.create(
            user=self.user,
            provider="churchsuite",
            uid="login-6",
            extra_data=churchsuite_extra_data(6),
        )

        sync_churchsuite_groups_for_user(self.user.pk)

        mock_fetch_ids.assert_called_once_with("api-token", 6)

    def test_returns_message_when_no_churchsuite_account(self):
        other_user = User.objects.create_user(username="nolink", email="nolink@example.com")

        result = sync_churchsuite_groups_for_user(other_user.pk)

        self.assertEqual(result, "User has no ChurchSuite account")

    def test_returns_message_when_no_contact_id(self):
        self.social_account.extra_data = {"sub": "login-6"}
        self.social_account.save()

        result = sync_churchsuite_groups_for_user(self.user.pk)

        self.assertEqual(result, "ChurchSuite account has no linked contact_id")

    def test_returns_message_when_api_not_connected(self):
        self.mock_get_access_token.side_effect = NoApiConnection()

        result = sync_churchsuite_groups_for_user(self.user.pk)

        self.assertEqual(result, "ChurchSuite API is not connected")

    def test_returns_message_when_api_connection_fails(self):
        self.mock_get_access_token.side_effect = ApiConnectionError("invalid_grant")

        result = sync_churchsuite_groups_for_user(self.user.pk)

        self.assertIn("ChurchSuite API connection failed", result)

    @patch("small_groups.tasks.churchsuite.fetch_group_ids_for_contact")
    def test_returns_message_on_api_error(self, mock_fetch_ids):
        mock_fetch_ids.side_effect = Exception("boom")

        result = sync_churchsuite_groups_for_user(self.user.pk)

        self.assertIn("ChurchSuite API error", result)


class SyncAllChurchsuiteGroupsTests(ApiTokenMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.first_user = User.objects.create_user(username="first", email="first@example.com")
        SocialAccount.objects.create(
            user=self.first_user,
            provider="churchsuite",
            uid="login-1",
            extra_data=churchsuite_extra_data(1),
        )
        self.second_user = User.objects.create_user(
            username="second", email="second@example.com"
        )
        self.second_account = SocialAccount.objects.create(
            user=self.second_user,
            provider="churchsuite",
            uid="login-2",
            extra_data=churchsuite_extra_data(2),
        )

    @patch("small_groups.tasks.churchsuite.fetch_group_details")
    @patch("small_groups.tasks.churchsuite.fetch_all_active_members")
    def test_syncs_all_users_from_bulk_map_using_api_token(
        self, mock_fetch_all, mock_fetch_details
    ):
        mock_fetch_all.return_value = {1: [46], 2: [52]}
        group_details = {
            46: {"id": 46, "name": "First Group", "ends_at": None},
            52: {"id": 52, "name": "Second Group", "ends_at": None},
        }
        mock_fetch_details.side_effect = lambda token, group_id: group_details[group_id]

        result = sync_all_churchsuite_groups()

        self.assertTrue(
            C3GroupMembership.objects.filter(
                user=self.first_user, group__churchsuite_id=46
            ).exists()
        )
        self.assertTrue(
            C3GroupMembership.objects.filter(
                user=self.second_user, group__churchsuite_id=52
            ).exists()
        )
        self.assertIn("Synced 2", result)
        mock_fetch_all.assert_called_once_with("api-token")

    @patch("small_groups.tasks.churchsuite.fetch_all_active_members")
    def test_removes_stale_membership(self, mock_fetch_all):
        stale_group = C3Group.objects.create(name="Old Group", churchsuite_id=99)
        C3GroupMembership.objects.create(
            user=self.second_user, group=stale_group, last_synced_at=timezone.now()
        )
        mock_fetch_all.return_value = {1: [], 2: []}

        sync_all_churchsuite_groups()

        self.assertFalse(
            C3GroupMembership.objects.filter(user=self.second_user, group=stale_group).exists()
        )

    @patch("small_groups.tasks.churchsuite.fetch_all_active_members")
    def test_skips_user_with_no_contact_id(self, mock_fetch_all):
        self.second_account.extra_data = {"sub": "login-2"}
        self.second_account.save()
        mock_fetch_all.return_value = {1: []}

        result = sync_all_churchsuite_groups()

        self.assertIn("skipped 1", result)

    @patch("small_groups.tasks.churchsuite.fetch_group_details")
    @patch("small_groups.tasks.churchsuite.fetch_all_active_members")
    def test_continues_after_one_user_reconciliation_fails(
        self, mock_fetch_all, mock_fetch_details
    ):
        mock_fetch_all.return_value = {1: [46], 2: [52]}

        def details_side_effect(token, group_id):
            if group_id == 52:
                raise Exception("boom")
            return {"id": 46, "name": "First Group", "ends_at": None}

        mock_fetch_details.side_effect = details_side_effect

        result = sync_all_churchsuite_groups()

        self.assertTrue(
            C3GroupMembership.objects.filter(
                user=self.first_user, group__churchsuite_id=46
            ).exists()
        )
        self.assertIn("Synced 1", result)
        self.assertIn("skipped 1", result)

    def test_returns_message_when_no_churchsuite_users(self):
        SocialAccount.objects.all().delete()

        result = sync_all_churchsuite_groups()

        self.assertEqual(result, "No ChurchSuite-linked users")

    def test_returns_message_when_api_not_connected(self):
        self.mock_get_access_token.side_effect = NoApiConnection()

        result = sync_all_churchsuite_groups()

        self.assertEqual(result, "ChurchSuite API is not connected")

    def test_returns_message_when_api_connection_fails(self):
        self.mock_get_access_token.side_effect = ApiConnectionError("invalid_grant")

        result = sync_all_churchsuite_groups()

        self.assertIn("ChurchSuite API connection failed", result)
