from unittest.mock import patch

from allauth.socialaccount.models import SocialAccount, SocialApp, SocialToken
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from small_groups.models import C3Group, C3GroupMembership
from small_groups.tasks import sync_all_churchsuite_groups, sync_churchsuite_groups_for_user


def churchsuite_extra_data(contact_id):
    """
    The shape the ChurchSuite provider stores: ChurchSuite's current-user
    response (resp.json()["data"]), which is the *user account*. Its "id" is
    the user-account number; the contact is "contact_id".
    """
    return {
        "id": 3,
        "contact_id": contact_id,
        "username": "someone",
        "user_type": "user",
    }


class SyncChurchsuiteGroupsForUserTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="jenny", email="jenny@example.com"
        )
        self.social_app = SocialApp.objects.create(
            provider="churchsuite", name="ChurchSuite", client_id="cid", secret="sec"
        )
        self.social_account = SocialAccount.objects.create(
            user=self.user,
            provider="churchsuite",
            uid="1001",
            extra_data=churchsuite_extra_data(6),
        )
        self.social_token = SocialToken.objects.create(
            app=self.social_app, account=self.social_account, token="tok-abc"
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
        mock_fetch_ids.assert_called_once_with("tok-abc", 6)

    @patch("small_groups.tasks.churchsuite.fetch_group_details")
    @patch("small_groups.tasks.churchsuite.fetch_group_ids_for_contact")
    def test_reuses_existing_group_without_refetching_details(
        self, mock_fetch_ids, mock_fetch_details
    ):
        existing_group = C3Group.objects.create(
            name="Wednesday Women", churchsuite_id=46
        )
        mock_fetch_ids.return_value = [46]

        sync_churchsuite_groups_for_user(self.user.pk)

        mock_fetch_details.assert_not_called()
        self.assertTrue(
            C3GroupMembership.objects.filter(
                user=self.user, group=existing_group
            ).exists()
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

    def test_returns_message_when_no_churchsuite_account(self):
        other_user = User.objects.create_user(
            username="nolink", email="nolink@example.com"
        )
        result = sync_churchsuite_groups_for_user(other_user.pk)
        self.assertEqual(result, "User has no ChurchSuite account")

    def test_returns_message_when_no_contact_id(self):
        self.social_account.extra_data = {}
        self.social_account.save()

        result = sync_churchsuite_groups_for_user(self.user.pk)

        self.assertEqual(result, "ChurchSuite account has no linked contact_id")

    def test_user_account_id_is_not_used_as_contact_id(self):
        self.social_account.extra_data = {"id": 6, "user_type": "user"}
        self.social_account.save()

        result = sync_churchsuite_groups_for_user(self.user.pk)

        self.assertEqual(result, "ChurchSuite account has no linked contact_id")

    def test_returns_message_when_no_token(self):
        self.social_token.delete()

        result = sync_churchsuite_groups_for_user(self.user.pk)

        self.assertEqual(result, "No ChurchSuite access token stored for user")

    @patch("small_groups.tasks.churchsuite.fetch_group_ids_for_contact")
    def test_returns_message_on_api_error(self, mock_fetch_ids):
        mock_fetch_ids.side_effect = Exception("boom")

        result = sync_churchsuite_groups_for_user(self.user.pk)

        self.assertIn("ChurchSuite API error", result)


class SyncAllChurchsuiteGroupsTests(TestCase):
    def setUp(self):
        self.social_app = SocialApp.objects.create(
            provider="churchsuite", name="ChurchSuite", client_id="cid", secret="sec"
        )

        self.staff_user = User.objects.create_user(
            username="staffer", email="staffer@example.com", is_staff=True
        )
        self.staff_account = SocialAccount.objects.create(
            user=self.staff_user,
            provider="churchsuite",
            uid="1",
            extra_data=churchsuite_extra_data(1),
        )
        self.staff_token = SocialToken.objects.create(
            app=self.social_app, account=self.staff_account, token="staff-tok"
        )

        self.member_user = User.objects.create_user(
            username="member", email="member@example.com"
        )
        self.member_account = SocialAccount.objects.create(
            user=self.member_user,
            provider="churchsuite",
            uid="2",
            extra_data=churchsuite_extra_data(2),
        )
        self.member_token = SocialToken.objects.create(
            app=self.social_app, account=self.member_account, token="member-tok"
        )

    @patch("small_groups.tasks.churchsuite.fetch_group_details")
    @patch("small_groups.tasks.churchsuite.fetch_all_active_members")
    def test_syncs_all_users_from_bulk_map_using_staff_token(
        self, mock_fetch_all, mock_fetch_details
    ):
        mock_fetch_all.return_value = {1: [46], 2: [52]}
        group_details = {
            46: {"id": 46, "name": "Staff Group", "ends_at": None},
            52: {"id": 52, "name": "Member Group", "ends_at": None},
        }
        mock_fetch_details.side_effect = lambda token, group_id: group_details[
            group_id
        ]

        result = sync_all_churchsuite_groups()

        self.assertTrue(
            C3GroupMembership.objects.filter(
                user=self.staff_user, group__churchsuite_id=46
            ).exists()
        )
        self.assertTrue(
            C3GroupMembership.objects.filter(
                user=self.member_user, group__churchsuite_id=52
            ).exists()
        )
        self.assertIn("Synced 2", result)
        # The staff user's token is preferred for the bulk account-wide fetch,
        # since ordinary members may not have permission to read it.
        mock_fetch_all.assert_called_once_with("staff-tok")

    @patch("small_groups.tasks.churchsuite.fetch_all_active_members")
    def test_skips_user_with_no_contact_id(self, mock_fetch_all):
        self.member_account.extra_data = {}
        self.member_account.save()
        mock_fetch_all.return_value = {1: []}

        result = sync_all_churchsuite_groups()

        self.assertIn("skipped 1", result)

    @patch("small_groups.tasks.churchsuite.fetch_group_details")
    @patch("small_groups.tasks.churchsuite.fetch_all_active_members")
    def test_reconciles_user_with_no_personal_token_using_seed_token(
        self, mock_fetch_all, mock_fetch_details
    ):
        # A revoked/missing personal token must not leave stale membership
        # rows in place -- reconcile using the seed (bulk-fetch) token
        # instead of skipping the user entirely.
        self.member_token.delete()
        mock_fetch_all.return_value = {1: [], 2: [52]}
        mock_fetch_details.return_value = {
            "id": 52,
            "name": "Member Group",
            "ends_at": None,
        }

        result = sync_all_churchsuite_groups()

        self.assertTrue(
            C3GroupMembership.objects.filter(
                user=self.member_user, group__churchsuite_id=52
            ).exists()
        )
        self.assertIn("Synced 2", result)
        self.assertIn("skipped 0", result)
        mock_fetch_details.assert_called_once_with("staff-tok", 52)

    @patch("small_groups.tasks.churchsuite.fetch_all_active_members")
    def test_removes_stale_membership_for_user_with_no_personal_token(
        self, mock_fetch_all
    ):
        # The core regression: a user who left a group, and whose own
        # token is gone, must still have the stale membership removed --
        # not retained because they were "skipped".
        stale_group = C3Group.objects.create(name="Old Group", churchsuite_id=99)
        C3GroupMembership.objects.create(
            user=self.member_user, group=stale_group, last_synced_at=timezone.now()
        )
        self.member_token.delete()
        mock_fetch_all.return_value = {1: [], 2: []}

        sync_all_churchsuite_groups()

        self.assertFalse(
            C3GroupMembership.objects.filter(
                user=self.member_user, group=stale_group
            ).exists()
        )

    @patch("small_groups.tasks.churchsuite.fetch_group_details")
    @patch("small_groups.tasks.churchsuite.fetch_all_active_members")
    def test_continues_after_one_user_reconciliation_fails(
        self, mock_fetch_all, mock_fetch_details
    ):
        mock_fetch_all.return_value = {1: [46], 2: [52]}

        def details_side_effect(token, group_id):
            if group_id == 52:
                raise Exception("boom")
            return {"id": 46, "name": "Staff Group", "ends_at": None}

        mock_fetch_details.side_effect = details_side_effect

        result = sync_all_churchsuite_groups()

        self.assertTrue(
            C3GroupMembership.objects.filter(
                user=self.staff_user, group__churchsuite_id=46
            ).exists()
        )
        self.assertIn("Synced 1", result)
        self.assertIn("skipped 1", result)

    def test_returns_message_when_no_churchsuite_users(self):
        SocialAccount.objects.all().delete()

        result = sync_all_churchsuite_groups()

        self.assertEqual(result, "No ChurchSuite-linked users")
