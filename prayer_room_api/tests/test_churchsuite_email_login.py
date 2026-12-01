from unittest.mock import patch

from allauth.account.models import EmailAddress
from allauth.core import context
from allauth.socialaccount.helpers import complete_social_login
from allauth.socialaccount.models import SocialAccount, SocialLogin, SocialToken
from django.contrib.auth.models import AnonymousUser, User
from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory, TestCase

CURRENT_USER = {"id": 3, "contact_id": 7893, "username": "someone"}


class ExistingUserChurchsuiteLoginTests(TestCase):
    """
    A Django user that existed before their first ChurchSuite login (e.g.
    made with createsuperuser) is matched by email. That login must link the
    ChurchSuite account to them -- with its token -- and sync their groups.
    """

    def setUp(self):
        self.user = User.objects.create_user(
            username="existing", email="existing@example.com"
        )

    def _request(self):
        request = RequestFactory().get("/auth/churchsuite/login/callback/")
        SessionMiddleware(lambda r: None).process_request(request)
        request.session.save()
        request._messages = FallbackStorage(request)
        request.user = AnonymousUser()
        return request

    def _sociallogin(self):
        account = SocialAccount(
            provider="churchsuite", uid="7893", extra_data=CURRENT_USER
        )
        sociallogin = SocialLogin(
            user=User(email="existing@example.com"),
            account=account,
            email_addresses=[
                EmailAddress(email="existing@example.com", verified=True, primary=True)
            ],
        )
        # As allauth's OAuth2 callback does: the token is attached afterwards.
        sociallogin.token = SocialToken(token="fresh-access-token")
        sociallogin.state = SocialLogin.state_from_request(self._request())
        return sociallogin

    def _login(self):
        request = self._request()
        with context.request_context(request):
            with self.captureOnCommitCallbacks(execute=True):
                complete_social_login(request, self._sociallogin())

    @patch("small_groups.tasks.sync_churchsuite_groups_for_user.delay")
    def test_login_links_the_churchsuite_account_with_its_token(self, mock_delay):
        self._login()

        account = SocialAccount.objects.get(provider="churchsuite", uid="7893")
        self.assertEqual(account.user, self.user)
        self.assertEqual(account.extra_data["contact_id"], 7893)
        self.assertEqual(
            SocialToken.objects.get(account=account).token, "fresh-access-token"
        )

    @patch("small_groups.tasks.sync_churchsuite_groups_for_user.delay")
    def test_login_queues_a_group_sync(self, mock_delay):
        self._login()

        mock_delay.assert_called_once_with(self.user.pk)
