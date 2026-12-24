from unittest.mock import patch

from allauth.core import context
from allauth.socialaccount.adapter import get_adapter
from allauth.socialaccount.helpers import complete_social_login
from allauth.socialaccount.models import SocialAccount, SocialLogin, SocialToken
from django.contrib.auth.models import AnonymousUser, User
from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory, TestCase


def userinfo(sub="login-abc", contact_id=7893, email="member@example.com"):
    """My ChurchSuite's OpenID Connect userinfo (scopes incl. resource_id)."""
    return {
        "sub": sub,
        "contact_id": contact_id,
        "email": email,
        "email_verified": False,
        "name": "A Member",
        "given_name": "A",
        "family_name": "Member",
    }


class LoginTestMixin:
    def _request(self):
        request = RequestFactory().get("/auth/oidc/churchsuite/login/callback/")
        SessionMiddleware(lambda r: None).process_request(request)
        request.session.save()
        request._messages = FallbackStorage(request)
        request.user = AnonymousUser()
        return request

    def _login(self, data):
        request = self._request()
        with context.request_context(request):
            provider = get_adapter().get_provider(request, "churchsuite")
            sociallogin = provider.sociallogin_from_response(request, data)
            sociallogin.token = SocialToken(token="member-token")
            sociallogin.state = SocialLogin.state_from_request(request)
            with self.captureOnCommitCallbacks(execute=True):
                complete_social_login(request, sociallogin)
        return request


class MyChurchsuiteLoginTests(LoginTestMixin, TestCase):
    @patch("small_groups.tasks.sync_churchsuite_groups_for_user.delay")
    def test_returning_person_is_matched_by_contact_id(self, mock_delay):
        # Linked before the switch to My ChurchSuite sign-in: same contact,
        # different uid.
        user = User.objects.create_user(username="existing", email="existing@example.com")
        SocialAccount.objects.create(
            user=user,
            provider="churchsuite",
            uid="7893",
            extra_data={"id": 3, "contact_id": 7893, "user_type": "user"},
        )

        request = self._login(userinfo(email="existing@example.com"))

        account = SocialAccount.objects.get(provider="churchsuite")
        self.assertEqual(account.user, user)
        self.assertEqual(account.uid, "login-abc")
        self.assertEqual(account.extra_data["contact_id"], 7893)
        self.assertEqual(request.user, user)
        mock_delay.assert_called_once_with(user.pk)

    @patch("small_groups.tasks.sync_churchsuite_groups_for_user.delay")
    def test_repeat_login_finds_the_account_by_uid(self, mock_delay):
        user = User.objects.create_user(username="repeat", email="repeat@example.com")
        SocialAccount.objects.create(
            user=user, provider="churchsuite", uid="login-abc", extra_data=userinfo()
        )

        request = self._login(userinfo())

        self.assertEqual(SocialAccount.objects.count(), 1)
        self.assertEqual(request.user, user)
        mock_delay.assert_called_once_with(user.pk)

    @patch("small_groups.tasks.sync_churchsuite_groups_for_user.delay")
    def test_new_member_gets_an_account(self, mock_delay):
        self._login(userinfo(email="brand-new@example.com"))

        account = SocialAccount.objects.get(provider="churchsuite")
        self.assertEqual(account.user.email, "brand-new@example.com")
        mock_delay.assert_called_once_with(account.user.pk)

    @patch("small_groups.tasks.sync_churchsuite_groups_for_user.delay")
    def test_unverified_email_does_not_log_into_someone_elses_account(self, mock_delay):
        # ChurchSuite reports email_verified: false, so a matching email alone
        # must never hand over an existing user.
        victim = User.objects.create_user(username="admin", email="admin@example.com")

        request = self._login(userinfo(contact_id=1, email="admin@example.com"))

        self.assertFalse(SocialAccount.objects.filter(user=victim).exists())
        self.assertNotEqual(request.user, victim)
        mock_delay.assert_not_called()

    @patch("small_groups.tasks.sync_churchsuite_groups_for_user.delay")
    def test_member_tokens_are_not_stored(self, mock_delay):
        self._login(userinfo(email="brand-new@example.com"))

        self.assertFalse(SocialToken.objects.exists())


@patch("small_groups.tasks.sync_churchsuite_groups_for_user.delay")
@patch("churchsuite_api.moderators.fetch_contact_ids_with_tag", return_value=set())
@patch("churchsuite_api.linking.fetch_contact_email")
@patch("churchsuite_api.moderators.get_access_token", return_value="api-token")
@patch("churchsuite_api.linking.get_access_token", return_value="api-token")
class LoginWithChurchsuiteApiTests(LoginTestMixin, TestCase):
    """Login behaviour that reads ChurchSuite through the API connection."""

    def test_existing_user_is_linked_by_their_churchsuite_contact_email(
        self, _token, _mod_token, mock_email, _tagged, mock_delay
    ):
        # e.g. made with createsuperuser, never signed in with ChurchSuite.
        user = User.objects.create_user(username="existing", email="Existing@Example.com")
        mock_email.return_value = "existing@example.com"

        request = self._login(userinfo(contact_id=55, email="whatever@example.com"))

        account = SocialAccount.objects.get(provider="churchsuite")
        self.assertEqual(account.user, user)
        self.assertEqual(request.user, user)
        mock_email.assert_called_once_with("api-token", 55)
        mock_delay.assert_called_once_with(user.pk)

    def test_no_link_when_the_contact_email_matches_several_users(
        self, _token, _mod_token, mock_email, _tagged, mock_delay
    ):
        first = User.objects.create_user(username="one", email="shared@example.com")
        second = User.objects.create_user(username="two", email="shared@example.com")
        mock_email.return_value = "shared@example.com"

        self._login(userinfo(contact_id=55, email="new-person@example.com"))

        self.assertFalse(SocialAccount.objects.filter(user__in=[first, second]).exists())

    def test_moderator_tag_grants_staff_at_login(
        self, _token, _mod_token, mock_email, mock_tagged, mock_delay
    ):
        mock_email.return_value = None
        mock_tagged.return_value = {7893}

        request = self._login(userinfo(email="mod@example.com"))

        request.user.refresh_from_db()
        self.assertTrue(request.user.is_staff)
        self.assertTrue(request.user.groups.filter(name="Staff").exists())

    def test_returning_moderator_without_tag_loses_staff_at_login(
        self, _token, _mod_token, mock_email, mock_tagged, mock_delay
    ):
        user = User.objects.create_user(
            username="former", email="former@example.com", is_staff=True
        )
        SocialAccount.objects.create(
            user=user, provider="churchsuite", uid="login-abc", extra_data=userinfo()
        )

        self._login(userinfo())

        user.refresh_from_db()
        self.assertFalse(user.is_staff)
