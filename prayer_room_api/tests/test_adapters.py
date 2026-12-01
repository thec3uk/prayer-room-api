from unittest.mock import patch

from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.contrib.auth.models import User
from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory, TestCase

from prayer_room_api.adapters import SocialAccountAdapter


class SaveUserGroupSyncTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.adapter = SocialAccountAdapter()

    def _build_request(self):
        request = self.factory.get("/")
        SessionMiddleware(lambda r: None).process_request(request)
        request.session.save()
        request._messages = FallbackStorage(request)
        return request

    def _build_sociallogin(self, provider, username, extra_data):
        user = User(username=username, email=f"{username}@example.com")
        account = SocialAccount(provider=provider, uid=username, extra_data=extra_data)
        return SocialLogin(user=user, account=account)

    @patch("prayer_room_api.adapters.sync_churchsuite_groups_for_user.delay")
    def test_queues_group_sync_for_churchsuite_signup(self, mock_delay):
        sociallogin = self._build_sociallogin(
            "churchsuite", "newuser", {"tags": [], "contact_id": 6}
        )
        request = self._build_request()

        with self.captureOnCommitCallbacks(execute=True):
            user = self.adapter.save_user(request, sociallogin)

        mock_delay.assert_called_once_with(user.pk)

    @patch("prayer_room_api.adapters.sync_churchsuite_groups_for_user.delay")
    def test_does_not_queue_sync_for_non_churchsuite_signup(self, mock_delay):
        sociallogin = self._build_sociallogin("google", "googleuser", {})
        request = self._build_request()

        with self.captureOnCommitCallbacks(execute=True):
            self.adapter.save_user(request, sociallogin)

        mock_delay.assert_not_called()


class SaveUserModeratorTagTests(TestCase):
    """
    Covers adapters.MODERATOR_TAG_IDS handling. Was previously untested and
    had two bugs: `all(moderator_tags)` is True for an empty list (so every
    ChurchSuite user became staff, not just ones with a moderator tag), and
    `group.users.add(user)` doesn't exist on Django's built-in Group model.
    """

    def setUp(self):
        self.factory = RequestFactory()
        self.adapter = SocialAccountAdapter()

    def _build_request(self):
        request = self.factory.get("/")
        SessionMiddleware(lambda r: None).process_request(request)
        request.session.save()
        request._messages = FallbackStorage(request)
        return request

    def _build_sociallogin(self, username, tags):
        user = User(username=username, email=f"{username}@example.com")
        account = SocialAccount(
            provider="churchsuite", uid=username, extra_data={"tags": tags}
        )
        return SocialLogin(user=user, account=account)

    @patch("prayer_room_api.adapters.sync_churchsuite_groups_for_user.delay")
    def test_user_with_moderator_tag_becomes_staff(self, mock_delay):
        sociallogin = self._build_sociallogin("moduser", tags=[{"id": 1482}])
        request = self._build_request()

        user = self.adapter.save_user(request, sociallogin)

        user.refresh_from_db()
        self.assertTrue(user.is_staff)
        self.assertTrue(user.groups.filter(name="Staff").exists())

    @patch("prayer_room_api.adapters.sync_churchsuite_groups_for_user.delay")
    def test_user_without_moderator_tag_is_not_staff(self, mock_delay):
        sociallogin = self._build_sociallogin("regularuser", tags=[{"id": 999}])
        request = self._build_request()

        user = self.adapter.save_user(request, sociallogin)

        user.refresh_from_db()
        self.assertFalse(user.is_staff)
        self.assertFalse(user.groups.filter(name="Staff").exists())

    @patch("prayer_room_api.adapters.sync_churchsuite_groups_for_user.delay")
    def test_user_with_no_tags_at_all_is_not_staff(self, mock_delay):
        sociallogin = self._build_sociallogin("notagsuser", tags=[])
        request = self._build_request()

        user = self.adapter.save_user(request, sociallogin)

        user.refresh_from_db()
        self.assertFalse(user.is_staff)

    @patch("prayer_room_api.adapters.sync_churchsuite_groups_for_user.delay")
    def test_signup_without_tags_key_succeeds(self, mock_delay):
        # ChurchSuite's current-user response has no "tags" key at all.
        user = User(username="currentshape", email="currentshape@example.com")
        account = SocialAccount(
            provider="churchsuite",
            uid="7893",
            extra_data={"id": 3, "contact_id": 7893, "username": "someone"},
        )
        sociallogin = SocialLogin(user=user, account=account)

        with self.captureOnCommitCallbacks(execute=True):
            user = self.adapter.save_user(self._build_request(), sociallogin)

        user.refresh_from_db()
        self.assertFalse(user.is_staff)
        mock_delay.assert_called_once_with(user.pk)
