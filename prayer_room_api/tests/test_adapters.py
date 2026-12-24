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

